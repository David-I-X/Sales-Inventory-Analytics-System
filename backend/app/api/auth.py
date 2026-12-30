"""
Endpoints de autenticación y gestión de usuarios.
"""
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlmodel import Session, select
from sqlalchemy import func

from app.core.database import get_session, engine
from app.core.config import settings
from app.core.auth import (
    hash_password, verify_password, authenticate_user, create_access_token,
    create_refresh_token, rotate_refresh_token, get_current_user,
    get_current_admin, _hash_token
)
from app.core.token_blacklist import token_blacklist
from app.models.user import User, RefreshToken, PasswordResetToken
from app.models.tenant import Tenant
from app.schemas.tenant import TenantCreate
from app.api.tenants import register_tenant
from app.schemas.user import (
    UserLogin, UserRegister, UserCreate, UserResponse,
    TokenPair, RefreshRequest, MessageResponse,
    CompanySignupRequest, CompanySignupResponse,
    ChangePasswordRequest, ForgotPasswordRequest,
    ForgotPasswordResponse, ResetPasswordRequest,
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/login", response_model=TokenPair)
def login(credentials: UserLogin, session: Session = Depends(get_session)):
    """
    Autenticar con email + password.
    Retorna access_token (15 min) + refresh_token (7 días).
    """
    user = authenticate_user(credentials.email, credentials.password, session)
    
    access_token, jti, expires_at = create_access_token(user)
    refresh_token = create_refresh_token(user, session)
    
    session.commit()
    
    return TokenPair(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    )


@router.post("/refresh", response_model=TokenPair)
def refresh_tokens(body: RefreshRequest, session: Session = Depends(get_session)):
    """
    Rota el refresh token y genera un nuevo par de tokens.
    El refresh token anterior se invalida inmediatamente.
    """
    user, new_refresh_token = rotate_refresh_token(body.refresh_token, session)
    
    access_token, jti, expires_at = create_access_token(user)
    
    session.commit()
    
    return TokenPair(
        access_token=access_token,
        refresh_token=new_refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    )


@router.post("/logout", response_model=MessageResponse)
def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session)
):
    """
    Cierra la sesión blacklisteando el access token actual
    e invalidando todos los refresh tokens del usuario.
    """
    from jose import jwt as jose_jwt
    
    # 1. Extraer el JWT del header Authorization y blacklistear su JTI
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        raw_token = auth_header[7:]
        try:
            payload = jose_jwt.decode(
                raw_token, settings.JWT_SECRET_KEY,
                algorithms=[settings.JWT_ALGORITHM]
            )
            jti = payload.get("jti")
            exp = payload.get("exp")
            if jti and exp:
                expires_at = datetime.fromtimestamp(exp, tz=timezone.utc)
                token_blacklist.blacklist_token(jti, expires_at, session)
        except Exception:
            pass  # Token ya fue validado por get_current_user
    
    # 2. Invalidar todos los refresh tokens del usuario
    refresh_tokens = session.exec(
        select(RefreshToken).where(
            RefreshToken.user_id == current_user.id,
            RefreshToken.is_revoked == False
        )
    ).all()
    for rt in refresh_tokens:
        rt.is_revoked = True
        session.add(rt)
    
    session.commit()
    
    logger.info(f"[Auth] Logout completo para {current_user.email}")
    return MessageResponse(message="Sesión cerrada exitosamente")


@router.post("/register", response_model=UserResponse)
def register_first_admin(user_in: UserRegister, session: Session = Depends(get_session)):
    """
    Registra el primer usuario admin de un tenant.
    Solo funciona si el tenant no tiene usuarios registrados aún.
    """
    # Verificar que el tenant existe
    tenant = session.get(Tenant, user_in.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant no encontrado")
    
    # Verificar que no hay admin existente para este tenant
    existing = session.exec(
        select(User).where(User.tenant_id == user_in.tenant_id)
    ).first()
    if existing:
        raise HTTPException(
            status_code=400,
            detail="Este tenant ya tiene usuarios registrados. Use el endpoint de admin para crear más."
        )
    
    # Verificar email único
    if session.exec(select(User).where(User.email == user_in.email)).first():
        raise HTTPException(status_code=400, detail="Email ya registrado")
    
    user = User(
        email=user_in.email,
        hashed_password=hash_password(user_in.password),
        full_name=user_in.full_name,
        role="admin",  # El primer usuario siempre es admin
        tenant_id=user_in.tenant_id
    )
    session.add(user)
    session.commit()
    
    logger.info(f"[Auth] Primer admin registrado: {user.email} para tenant_id={user_in.tenant_id}")
    return user


@router.post("/signup-company", response_model=CompanySignupResponse)
def signup_company(payload: CompanySignupRequest, session: Session = Depends(get_session)):
    """
    Registro autoservicio de empresa + usuario administrador inicial.
    Crea el Tenant con su schema aislado, configura los módulos iniciales según perfil
    y retorna el par de tokens JWT para ingresar sin fricción.
    """
    company_name = payload.company_name.strip()
    full_name = payload.full_name.strip()
    clean_email = payload.email.strip().lower()

    if not company_name or not full_name or "@" not in clean_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nombre de empresa, nombre completo y correo válido son obligatorios."
        )
    if len(payload.password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La contraseña debe tener al menos 6 caracteres."
        )

    existing_user = session.exec(
        select(User).where(func.lower(User.email) == clean_email)
    ).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este correo electrónico ya está registrado en la plataforma."
        )

    raw_slug = re.sub(r"[^a-z0-9]+", "_", company_name.lower()).strip("_")[:20] or "empresa"
    schema_name = f"emp_{raw_slug}_{secrets.token_hex(2)}"

    if payload.business_profile == "complete":
        enabled_modules = [
            "dian_invoicing",
            "accounting",
            "quotes",
            "crm_whatsapp",
            "inventory",
            "purchases",
        ]
    else:
        enabled_modules = ["dian_invoicing", "accounting", "quotes", "crm_whatsapp"]

    tenant = register_tenant(
        TenantCreate(
            name=company_name,
            schema_name=schema_name,
            plan="growth",
            enabled_modules=enabled_modules,
        ),
        session=session,
    )

    user = User(
        email=clean_email,
        hashed_password=hash_password(payload.password),
        full_name=full_name,
        role="admin",
        tenant_id=tenant.id,
    )
    session.add(user)
    session.flush()

    access_token, _, _ = create_access_token(user)
    refresh_token = create_refresh_token(user, session)
    session.commit()

    logger.info(f"[Auth] Empresa '{tenant.name}' (schema={tenant.schema_name}) registrada por {clean_email}")
    return CompanySignupResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        tenant_id=tenant.id,
        tenant_name=tenant.name,
        user_email=user.email,
    )


@router.get("/me", response_model=UserResponse)
def get_me(
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session)
):
    """Retorna la información del usuario autenticado junto con el nombre y módulos activos de su tenant."""
    tenant = session.get(Tenant, current_user.tenant_id)
    modules = tenant.enabled_modules if tenant and tenant.enabled_modules else ["dian_invoicing", "accounting", "ml_leads"]
    
    resp = UserResponse.model_validate(current_user)
    resp.enabled_modules = modules
    resp.tenant_name = tenant.name if tenant else None
    return resp


ALLOWED_ROLES = {"admin", "operator", "viewer", "accountant"}


def _revoke_user_refresh_tokens(user_id: int, session: Session) -> None:
    refresh_tokens = session.exec(
        select(RefreshToken).where(
            RefreshToken.user_id == user_id,
            RefreshToken.is_revoked == False
        )
    ).all()
    for rt in refresh_tokens:
        rt.is_revoked = True
        session.add(rt)


@router.post("/change-password", response_model=MessageResponse)
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Cambia la contraseña del usuario autenticado y revoca sus sesiones refresh."""
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La contraseña actual es incorrecta.",
        )
    if len(payload.new_password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La nueva contraseña debe tener al menos 8 caracteres.",
        )
    if payload.new_password == payload.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La nueva contraseña debe ser diferente a la actual.",
        )

    current_user.hashed_password = hash_password(payload.new_password)
    session.add(current_user)
    _revoke_user_refresh_tokens(current_user.id, session)
    session.commit()
    logger.info(f"[Auth] Contraseña actualizada para {current_user.email}")
    return MessageResponse(message="Contraseña actualizada exitosamente. Tus demás sesiones fueron cerradas.")


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
def forgot_password(
    payload: ForgotPasswordRequest,
    session: Session = Depends(get_session),
):
    """Genera un token de recuperación de un solo uso válido por 30 minutos."""
    clean_email = payload.email.strip().lower()
    user = session.exec(
        select(User).where(func.lower(User.email) == clean_email)
    ).first()

    raw_token = None
    if user and user.is_active:
        raw_token = secrets.token_urlsafe(32)
        reset_entry = PasswordResetToken(
            user_id=user.id,
            token_hash=_hash_token(raw_token),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
        )
        session.add(reset_entry)
        session.commit()
        logger.info(f"[Auth] Token de recuperación generado para {user.email}")

    # No revelar si el email existe en entornos productivos con correo configurado
    return ForgotPasswordResponse(
        message="Si el correo está registrado, se generó un código temporal de recuperación válido por 30 minutos.",
        reset_token=raw_token if settings.FACTUS_ENVIRONMENT != "production" else None,
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(
    payload: ResetPasswordRequest,
    session: Session = Depends(get_session),
):
    """Restablece la contraseña usando un token temporal de un solo uso."""
    if len(payload.new_password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La nueva contraseña debe tener al menos 8 caracteres.",
        )

    token_hash = _hash_token(payload.token.strip())
    entry = session.exec(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    ).first()
    now = datetime.now(timezone.utc)
    if not entry or entry.used_at is not None:
        raise HTTPException(status_code=400, detail="Token de recuperación inválido o ya utilizado.")

    expires_at = entry.expires_at if entry.expires_at.tzinfo else entry.expires_at.replace(tzinfo=timezone.utc)
    if expires_at < now:
        raise HTTPException(status_code=400, detail="El token de recuperación ha expirado.")

    user = session.get(User, entry.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=400, detail="Usuario inválido o inactivo.")

    user.hashed_password = hash_password(payload.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    entry.used_at = now
    session.add(user)
    session.add(entry)
    _revoke_user_refresh_tokens(user.id, session)
    session.commit()
    logger.info(f"[Auth] Contraseña restablecida para {user.email}")
    return MessageResponse(message="Contraseña restablecida exitosamente. Ya puedes iniciar sesión.")


@router.post("/admin/users", response_model=UserResponse)
def create_user(
    user_in: UserCreate,
    admin: User = Depends(get_current_admin),
    session: Session = Depends(get_session)
):
    """
    Admin crea un usuario adicional para su tenant.
    """
    if user_in.role not in ALLOWED_ROLES:
        raise HTTPException(
            status_code=400,
            detail=f"Rol inválido. Roles permitidos: {', '.join(sorted(ALLOWED_ROLES))}",
        )
    # Verificar email único
    if session.exec(select(User).where(User.email == user_in.email)).first():
        raise HTTPException(status_code=400, detail="Email ya registrado")
    
    user = User(
        email=user_in.email,
        hashed_password=hash_password(user_in.password),
        full_name=user_in.full_name,
        role=user_in.role,
        tenant_id=admin.tenant_id  # Mismo tenant que el admin
    )
    session.add(user)
    session.commit()
    
    logger.info(f"[Auth] Usuario creado: {user.email} (rol={user.role}) por admin={admin.email}")
    return user


@router.get("/admin/users", response_model=list[UserResponse])
def list_users(
    admin: User = Depends(get_current_admin),
    session: Session = Depends(get_session)
):
    """
    Lista todos los usuarios del tenant del admin.
    """
    users = session.exec(
        select(User).where(User.tenant_id == admin.tenant_id)
    ).all()
    return users
