"""
Schemas Pydantic para autenticación y gestión de usuarios.
"""
from pydantic import BaseModel, EmailStr, ConfigDict
from typing import Optional, List
from datetime import datetime


class UserLogin(BaseModel):
    """Credenciales de login."""
    email: str
    password: str


class UserRegister(BaseModel):
    """Registro del primer admin de un tenant."""
    email: str
    password: str
    full_name: str
    tenant_id: int


class UserCreate(BaseModel):
    """Admin crea un usuario para su tenant."""
    email: str
    password: str
    full_name: str
    role: str = "viewer"  # 'admin' | 'operator' | 'viewer' | 'accountant'


class UserResponse(BaseModel):
    """Respuesta pública de usuario (sin password)."""
    id: int
    email: str
    full_name: str
    role: str
    tenant_id: int
    tenant_name: Optional[str] = None
    enabled_modules: List[str] = []
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TokenPair(BaseModel):
    """Par de tokens retornado en login y refresh."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # Segundos hasta expiración del access token


class CompanySignupRequest(BaseModel):
    """Registro autoservicio de nueva empresa + primer usuario administrador."""
    company_name: str
    business_profile: str = "services"  # "services" | "complete"
    full_name: str
    email: str
    password: str


class CompanySignupResponse(TokenPair):
    """Respuesta de registro de empresa con sesión autenticada inmediata."""
    tenant_id: int
    tenant_name: str
    user_email: str


class RefreshRequest(BaseModel):
    """Request para renovar tokens."""
    refresh_token: str


class MessageResponse(BaseModel):
    """Respuesta simple de mensaje."""
    message: str


class ChangePasswordRequest(BaseModel):
    """Cambio de contraseña para usuario autenticado."""
    current_password: str
    new_password: str


class ForgotPasswordRequest(BaseModel):
    """Solicitud de recuperación de contraseña."""
    email: str


class ForgotPasswordResponse(BaseModel):
    """Respuesta segura de solicitud de recuperación."""
    message: str
    reset_token: Optional[str] = None


class ResetPasswordRequest(BaseModel):
    """Restablecimiento de contraseña mediante token temporal."""
    token: str
    new_password: str
