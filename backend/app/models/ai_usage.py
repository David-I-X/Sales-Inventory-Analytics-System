"""
ai_usage.py — Registro de uso y caché SHA-256 de IA Operativa por tenant.
Evita llamadas duplicadas a Gemini y aplica cuotas mensuales por empresa.
"""
from datetime import datetime, timezone
from typing import Optional
from sqlmodel import SQLModel, Field


def get_utc_now() -> datetime:
    """Retorna la hora actual en UTC con timezone-aware."""
    return datetime.now(timezone.utc)


class AiUsageLog(SQLModel, table=True):
    __tablename__ = "ai_usage_logs"

    id: Optional[int] = Field(default=None, primary_key=True)
    operation: str = Field(index=True)  # audio_transcribe | receipt_vision
    media_hash: str = Field(index=True)  # SHA-256 hex del audio/imagen
    provider: str = Field(default="tesseract_local")  # gemini-2.5-flash-lite | tesseract_local | cache
    cached_text: Optional[str] = Field(default=None)
    estimated_cost_usd: float = Field(default=0.0)
    created_at: datetime = Field(default_factory=get_utc_now, index=True)
