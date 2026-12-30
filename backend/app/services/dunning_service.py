"""
dunning_service.py — Motor puro de Cobranza Automática (Dunning) y Centro de Acciones de Hoy.

Calcula "plata en juego hoy" (cartera vencida + cotizaciones quietas + facturas por vencer)
y genera mensajes humanizados en español colombiano listos para enviar por WhatsApp.
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional

from app.services.whatsapp_service import build_wa_me_url, ensure_utc


def _fmt_cop(amount: float) -> str:
    return f"${int(round(amount)):,}".replace(",", ".")


def build_dunning_whatsapp_message(
    action_type: str,
    contact_name: str,
    document_number: str,
    amount_cop: float,
    days_delta: int,
    payment_url: Optional[str] = None,
    approval_url: Optional[str] = None,
    company_name: str = "nuestro equipo",
) -> str:
    """Construye mensajes cercanos y profesionales para cobranza o seguimiento comercial."""
    client = (contact_name or "cliente").strip()
    total_txt = _fmt_cop(amount_cop)

    if action_type == "overdue_invoice":
        days_txt = f"{days_delta} día" if days_delta == 1 else f"{days_delta} días"
        link_part = f" Puedes pagar en línea de forma rápida aquí: {payment_url}" if payment_url else ""
        return (
            f"Hola {client}, te saludamos de {company_name}. "
            f"Te recordamos amablemente que la factura {document_number} por {total_txt} COP "
            f"presenta {days_txt} de vencimiento.{link_part} "
            "Si ya realizaste el pago, por favor compártenos el comprobante por aquí."
        )

    if action_type == "due_soon_invoice":
        when_txt = "vence hoy" if days_delta == 0 else f"vence en {days_delta} día(s)"
        link_part = f" Aquí tienes el link directo de pago: {payment_url}" if payment_url else ""
        return (
            f"Hola {client}, te saludamos de {company_name}. "
            f"Solo un recordatorio amistoso: la factura {document_number} por {total_txt} COP {when_txt}."
            f"{link_part} Quedamos atentos si necesitas soporte."
        )

    if action_type == "stalled_quote":
        link_part = f" Puedes revisarla y aprobarla en 1 clic aquí: {approval_url}" if approval_url else ""
        return (
            f"Hola {client}, te escribimos de {company_name} para hacer seguimiento a la "
            f"cotización {document_number} por {total_txt} COP.{link_part} "
            "¿Tienes alguna duda o te gustaría ajustar algún ítem para avanzar?"
        )

    return (
        f"Hola {client}, te saludamos de {company_name} respecto al documento {document_number} "
        f"por {total_txt} COP. Quedamos atentos a tus comentarios."
    )


def _invoice_balance(inv: Any) -> float:
    base = inv.net_receivable if getattr(inv, "net_receivable", None) is not None else inv.total
    paid = getattr(inv, "amount_paid", None) or Decimal("0.00")
    return max(0.0, float(Decimal(str(base or 0)) - Decimal(str(paid))))


def evaluate_action_center(
    invoices: Iterable[Any],
    quotes: Iterable[Any],
    contacts_map: Dict[int, Dict[str, Any]],
    now: Optional[datetime] = None,
    app_base_url: str = "",
    company_name: str = "nuestro equipo",
) -> Dict[str, Any]:
    """
    Evalúa facturas y cotizaciones del tenant para construir el Centro de Acciones de Hoy.
    Prioridad: overdue_invoice -> stalled_quote -> due_soon_invoice (luego mayor monto COP).
    """
    ref_now = ensure_utc(now) or datetime.now(timezone.utc)
    base_url = (app_base_url or "").rstrip("/")

    actions: List[Dict[str, Any]] = []
    overdue_cop = 0.0
    stalled_quotes_cop = 0.0
    due_soon_cop = 0.0
    overdue_count = 0
    stalled_count = 0
    due_soon_count = 0

    for inv in invoices or []:
        status = str(getattr(inv, "payment_status", "") or "").lower()
        if status == "paid":
            continue
        balance = round(_invoice_balance(inv), 2)
        if balance <= 0:
            continue

        due_dt = ensure_utc(getattr(inv, "due_date", None))
        if due_dt is None:
            continue

        contact_id = getattr(inv, "contact_id", None)
        contact_info = contacts_map.get(contact_id or -1, {})
        contact_name = contact_info.get("name") or (
            f"Cliente #{contact_id}" if contact_id else "Cliente por asignar"
        )
        contact_phone = contact_info.get("phone")
        delta_days = (due_dt.date() - ref_now.date()).days

        if delta_days < 0:
            overdue_days = abs(delta_days)
            overdue_cop += balance
            overdue_count += 1
            msg = build_dunning_whatsapp_message(
                action_type="overdue_invoice",
                contact_name=contact_name,
                document_number=inv.invoice_number,
                amount_cop=balance,
                days_delta=overdue_days,
                company_name=company_name,
            )
            actions.append(
                {
                    "id": f"inv-{inv.id}",
                    "priority": 1,
                    "action_type": "overdue_invoice",
                    "entity_type": "invoice",
                    "entity_id": inv.id,
                    "document_number": inv.invoice_number,
                    "contact_id": contact_id,
                    "contact_name": contact_name,
                    "contact_phone": contact_phone,
                    "amount_cop": balance,
                    "days_delta": overdue_days,
                    "label": f"Vencida hace {overdue_days}d",
                    "suggested_message": msg,
                    "wa_me_url": build_wa_me_url(contact_phone, msg),
                    "approval_url": None,
                }
            )
        elif 0 <= delta_days <= 3:
            due_soon_cop += balance
            due_soon_count += 1
            msg = build_dunning_whatsapp_message(
                action_type="due_soon_invoice",
                contact_name=contact_name,
                document_number=inv.invoice_number,
                amount_cop=balance,
                days_delta=delta_days,
                company_name=company_name,
            )
            actions.append(
                {
                    "id": f"inv-{inv.id}",
                    "priority": 3,
                    "action_type": "due_soon_invoice",
                    "entity_type": "invoice",
                    "entity_id": inv.id,
                    "document_number": inv.invoice_number,
                    "contact_id": contact_id,
                    "contact_name": contact_name,
                    "contact_phone": contact_phone,
                    "amount_cop": balance,
                    "days_delta": delta_days,
                    "label": "Vence hoy" if delta_days == 0 else f"Vence en {delta_days}d",
                    "suggested_message": msg,
                    "wa_me_url": build_wa_me_url(contact_phone, msg),
                    "approval_url": None,
                }
            )

    for qt in quotes or []:
        q_status = str(getattr(qt, "status", "") or "").lower()
        if q_status not in ("draft", "sent"):
            continue
        amount = round(float(getattr(qt, "total", 0) or 0), 2)
        if amount <= 0:
            continue

        updated_dt = ensure_utc(getattr(qt, "updated_at", None) or getattr(qt, "issued_at", None))
        if updated_dt is None:
            continue

        idle_days = (ref_now.date() - updated_dt.date()).days
        if idle_days < 3:
            continue

        contact_id = getattr(qt, "contact_id", None)
        contact_info = contacts_map.get(contact_id or -1, {})
        contact_name = contact_info.get("name") or (
            f"Cliente #{contact_id}" if contact_id else "Cliente por asignar"
        )
        contact_phone = contact_info.get("phone")
        token = getattr(qt, "approval_token", None)
        approval_url = f"{base_url}/aprobar/{token}" if (token and base_url) else (f"/aprobar/{token}" if token else None)

        stalled_quotes_cop += amount
        stalled_count += 1
        msg = build_dunning_whatsapp_message(
            action_type="stalled_quote",
            contact_name=contact_name,
            document_number=qt.quote_number,
            amount_cop=amount,
            days_delta=idle_days,
            approval_url=approval_url,
            company_name=company_name,
        )
        actions.append(
            {
                "id": f"qt-{qt.id}",
                "priority": 2,
                "action_type": "stalled_quote",
                "entity_type": "quote",
                "entity_id": qt.id,
                "document_number": qt.quote_number,
                "contact_id": contact_id,
                "contact_name": contact_name,
                "contact_phone": contact_phone,
                "amount_cop": amount,
                "days_delta": idle_days,
                "label": f"Sin respuesta {idle_days}d",
                "suggested_message": msg,
                "wa_me_url": build_wa_me_url(contact_phone, msg),
                "approval_url": approval_url,
            }
        )

    actions.sort(key=lambda item: (item["priority"], -item["amount_cop"]))

    overdue_cop = round(overdue_cop, 2)
    stalled_quotes_cop = round(stalled_quotes_cop, 2)
    due_soon_cop = round(due_soon_cop, 2)
    money_at_stake = round(overdue_cop + stalled_quotes_cop + due_soon_cop, 2)

    return {
        "money_at_stake_cop": money_at_stake,
        "overdue_cop": overdue_cop,
        "stalled_quotes_cop": stalled_quotes_cop,
        "due_soon_cop": due_soon_cop,
        "counts": {
            "overdue": overdue_count,
            "stalled_quotes": stalled_count,
            "due_soon": due_soon_count,
            "total": len(actions),
        },
        "actions": actions,
        "generated_at": ref_now.isoformat(),
    }
