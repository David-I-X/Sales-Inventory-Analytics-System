from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    PROJECT_NAME: str = "SaaS Vertical"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    
    # DB configuration
    DATABASE_URL: str = "postgresql://sasadmin:saspassword@127.0.0.1:5433/sas_vertical"
    
    # Connection Pool Settings (Punto 3 - Parametrización del Estanque de Conexiones)
    DB_POOL_SIZE: int = 10         # Conexiones persistentes mantenidas en el pool
    DB_MAX_OVERFLOW: int = 20      # Conexiones adicionales permitidas durante picos de tráfico
    DB_POOL_TIMEOUT: int = 30      # Segundos de espera para obtener una conexión antes de lanzar error
    DB_POOL_RECYCLE: int = 1800    # Reciclar conexiones cada 30 minutos (evita sockets muertos)
    DB_POOL_PRE_PING: bool = True  # Valida vida de conexión antes de checkout (evita stale connections)

    # ML configuration
    MODELS_DIR: str = "ml_models"

    # JWT Authentication
    JWT_SECRET_KEY: str = "CHANGE-ME-IN-PRODUCTION-use-openssl-rand-hex-32"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    
    # Brute-force protection
    MAX_LOGIN_ATTEMPTS: int = 5
    LOCKOUT_MINUTES: int = 15
    
    # Token Blacklist
    BLACKLIST_CACHE_MAXSIZE: int = 10000

    # Factus API V2 Configuration (Facturación Electrónica DIAN)
    FACTUS_API_URL: str = "https://api-sandbox.factus.com.co"
    FACTUS_CLIENT_ID: str = "a27ef8e6-42a6-4142-b4d0-517cef89549b"
    FACTUS_CLIENT_SECRET: str = "X2VPoqNvKr4RahYgo8oslkMaVpofWVu6CbShEi8n"
    FACTUS_USERNAME: str = "sandboxv2@factus.com.co"
    FACTUS_PASSWORD: str = "sandbox2026%"
    FACTUS_NUMBERING_RANGE_ID: int = 389
    FACTUS_ENVIRONMENT: str = "sandbox"  # "sandbox", "production", or "simulation"

    # Meta WhatsApp Cloud API
    META_VERIFY_TOKEN: str = ""
    META_APP_SECRET: str = ""
    META_GRAPH_API_VERSION: str = "v21.0"

    # AI Provider (single optional fallback — local-first engine works offline at $0)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash-lite"

    # Domain, HTTPS & CORS
    APP_DOMAIN: str = ""
    ALLOWED_ORIGINS: str = "*"

    # Native FastAPI MCP Server
    MCP_ENABLED: bool = True

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    def get_public_base_url(self) -> str:
        """Retorna la URL pública base del servicio si APP_DOMAIN está definido."""
        domain = self.APP_DOMAIN.strip()
        if domain and not domain.startswith(":"):
            return f"https://{domain}"
        return ""

    def get_allowed_origins(self) -> list[str]:
        """Resuelve orígenes CORS permitidos según ALLOWED_ORIGINS o APP_DOMAIN."""
        raw_origins = self.ALLOWED_ORIGINS.strip()
        if raw_origins and raw_origins != "*":
            parsed = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
            if parsed:
                return parsed

        domain = self.APP_DOMAIN.strip()
        if domain and not domain.startswith(":"):
            return [f"https://{domain}"]

        return ["*"]

settings = Settings()
