"""
tax_retention_service.py — Cálculo real de retenciones (ReteFuente / ReteICA)
y generación del Paquete Contador Universal (PUC Colombia + CSV UTF-8 BOM).
"""
import csv
import io
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Iterable, List, Optional


def _round2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_invoice_retentions(
    subtotal: Decimal,
    total: Decimal,
    item_type: str = "service",
    accounting_settings: Optional[Dict[str, Any]] = None,
    apply_retefuente: bool = False,
    apply_reteica: bool = False,
) -> Dict[str, Decimal]:
    """
    Calcula ReteFuente y ReteICA usando los porcentajes configurados en
    module_settings.accounting (sin valores quemados ocultos).
    """
    cfg = accounting_settings or {}
    base = Decimal(str(subtotal or 0))
    total_d = Decimal(str(total or 0))

    rf_pct = Decimal(
        str(
            cfg.get("retefuente_services_pct", 4.0)
            if item_type == "service"
            else cfg.get("retefuente_products_pct", 2.5)
        )
    )
    ica_pct = Decimal(str(cfg.get("reteica_pct", 0.966)))

    retefuente_amount = _round2(base * (rf_pct / Decimal("100"))) if apply_retefuente else Decimal("0.00")
    reteica_amount = _round2(base * (ica_pct / Decimal("100"))) if apply_reteica else Decimal("0.00")
    total_retentions = _round2(retefuente_amount + reteica_amount)
    net_to_collect = max(Decimal("0.00"), _round2(total_d - total_retentions))

    return {
        "retefuente_amount": retefuente_amount,
        "reteica_amount": reteica_amount,
        "total_retentions": total_retentions,
        "net_to_collect": net_to_collect,
    }


def _date_str(dt: Any) -> str:
    if dt is None:
        return ""
    if hasattr(dt, "strftime"):
        return dt.strftime("%Y-%m-%d")
    return str(dt)[:10]


def build_accountant_pack_rows(
    invoices: Iterable[Any],
    payments: Iterable[Any],
    expenses: Iterable[Any],
    contacts_map: Optional[Dict[int, Dict[str, str]]] = None,
) -> List[Dict[str, Any]]:
    """
    Construye asientos contables simplificados con cuentas PUC colombianas
    listos para revisión o importación en Siigo / World Office / Excel.
    """
    cmap = contacts_map or {}
    rows: List[Dict[str, Any]] = []

    for inv in invoices:
        contact = cmap.get(getattr(inv, "contact_id", None), {})
        t_name = contact.get("name", "Cliente General")
        t_nit = contact.get("nit", "")
        dt = _date_str(getattr(inv, "issued_at", None))
        num = getattr(inv, "invoice_number", "")
        subtotal = _round2(Decimal(str(getattr(inv, "subtotal", 0) or 0)))
        tax = _round2(Decimal(str(getattr(inv, "tax", 0) or 0)))
        total = _round2(Decimal(str(getattr(inv, "total", 0) or 0)))
        rf = _round2(Decimal(str(getattr(inv, "retefuente_amount", 0) or 0)))
        ica = _round2(Decimal(str(getattr(inv, "reteica_amount", 0) or 0)))
        net = _round2(Decimal(str(getattr(inv, "net_receivable", None) or (total - rf - ica))))

        rows.append({
            "fecha": dt,
            "tipo_comprobante": "FV",
            "numero_documento": num,
            "tercero_nombre": t_name,
            "tercero_nit": t_nit,
            "cuenta_puc": "130505",
            "descripcion": f"Factura de venta {num} - {t_name}",
            "debito": float(net),
            "credito": 0.0,
            "base_iva": float(subtotal),
            "retefuente": float(rf),
            "reteica": float(ica),
            "neto": float(net),
        })
        if rf > 0:
            rows.append({
                "fecha": dt,
                "tipo_comprobante": "FV",
                "numero_documento": num,
                "tercero_nombre": t_name,
                "tercero_nit": t_nit,
                "cuenta_puc": "135515",
                "descripcion": f"Anticipo ReteFuente {num}",
                "debito": float(rf),
                "credito": 0.0,
                "base_iva": float(subtotal),
                "retefuente": float(rf),
                "reteica": 0.0,
                "neto": float(rf),
            })
        if ica > 0:
            rows.append({
                "fecha": dt,
                "tipo_comprobante": "FV",
                "numero_documento": num,
                "tercero_nombre": t_name,
                "tercero_nit": t_nit,
                "cuenta_puc": "135518",
                "descripcion": f"Anticipo ReteICA {num}",
                "debito": float(ica),
                "credito": 0.0,
                "base_iva": float(subtotal),
                "retefuente": 0.0,
                "reteica": float(ica),
                "neto": float(ica),
            })
        if subtotal > 0:
            rows.append({
                "fecha": dt,
                "tipo_comprobante": "FV",
                "numero_documento": num,
                "tercero_nombre": t_name,
                "tercero_nit": t_nit,
                "cuenta_puc": "413505",
                "descripcion": f"Ingresos operacionales {num}",
                "debito": 0.0,
                "credito": float(subtotal),
                "base_iva": float(subtotal),
                "retefuente": 0.0,
                "reteica": 0.0,
                "neto": float(subtotal),
            })
        if tax > 0:
            rows.append({
                "fecha": dt,
                "tipo_comprobante": "FV",
                "numero_documento": num,
                "tercero_nombre": t_name,
                "tercero_nit": t_nit,
                "cuenta_puc": "240805",
                "descripcion": f"IVA generado {num}",
                "debito": 0.0,
                "credito": float(tax),
                "base_iva": float(subtotal),
                "retefuente": 0.0,
                "reteica": 0.0,
                "neto": float(tax),
            })

    for pay in payments:
        contact = cmap.get(getattr(pay, "contact_id", None), {})
        t_name = contact.get("name", "Cliente General")
        t_nit = contact.get("nit", "")
        dt = _date_str(getattr(pay, "payment_date", None))
        num = getattr(pay, "payment_number", "")
        amt = _round2(Decimal(str(getattr(pay, "amount", 0) or 0)))
        method = getattr(pay, "payment_method", "factus_pay")

        rows.append({
            "fecha": dt,
            "tipo_comprobante": "RC",
            "numero_documento": num,
            "tercero_nombre": t_name,
            "tercero_nit": t_nit,
            "cuenta_puc": "111005",
            "descripcion": f"Recaudo {num} ({method})",
            "debito": float(amt),
            "credito": 0.0,
            "base_iva": 0.0,
            "retefuente": 0.0,
            "reteica": 0.0,
            "neto": float(amt),
        })
        rows.append({
            "fecha": dt,
            "tipo_comprobante": "RC",
            "numero_documento": num,
            "tercero_nombre": t_name,
            "tercero_nit": t_nit,
            "cuenta_puc": "130505",
            "descripcion": f"Abono cartera {num}",
            "debito": 0.0,
            "credito": float(amt),
            "base_iva": 0.0,
            "retefuente": 0.0,
            "reteica": 0.0,
            "neto": float(amt),
        })

    for exp in expenses:
        dt = _date_str(getattr(exp, "entry_date", None))
        sup_name = getattr(exp, "supplier_name", None) or "Proveedor General"
        sup_nit = getattr(exp, "supplier_nit", None) or ""
        amt = _round2(Decimal(str(getattr(exp, "amount", 0) or 0)))
        ret = _round2(Decimal(str(getattr(exp, "retention_amount", 0) or 0)))
        desc = getattr(exp, "description", "")
        ref_num = getattr(exp, "reference_number", None) or f"EG-{getattr(exp, 'id', '')}"

        rows.append({
            "fecha": dt,
            "tipo_comprobante": "EG",
            "numero_documento": str(ref_num),
            "tercero_nombre": sup_name,
            "tercero_nit": sup_nit,
            "cuenta_puc": "519595",
            "descripcion": desc,
            "debito": float(amt),
            "credito": 0.0,
            "base_iva": 0.0,
            "retefuente": float(ret),
            "reteica": 0.0,
            "neto": float(amt - ret),
        })
        rows.append({
            "fecha": dt,
            "tipo_comprobante": "EG",
            "numero_documento": str(ref_num),
            "tercero_nombre": sup_name,
            "tercero_nit": sup_nit,
            "cuenta_puc": "111005",
            "descripcion": f"Pago egreso {desc}",
            "debito": 0.0,
            "credito": float(amt - ret),
            "base_iva": 0.0,
            "retefuente": float(ret),
            "reteica": 0.0,
            "neto": float(amt - ret),
        })

    rows.sort(key=lambda r: (r["fecha"], r["tipo_comprobante"], r["numero_documento"]))
    return rows


CSV_COLUMNS = [
    "fecha",
    "tipo_comprobante",
    "numero_documento",
    "tercero_nombre",
    "tercero_nit",
    "cuenta_puc",
    "descripcion",
    "debito",
    "credito",
    "base_iva",
    "retefuente",
    "reteica",
    "neto",
]


def render_accountant_pack_csv(rows: List[Dict[str, Any]]) -> str:
    """Serializa las filas PUC a CSV con separador ';' y BOM UTF-8 para Excel/Siigo/WO."""
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=CSV_COLUMNS, delimiter=";")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: row.get(k, "") for k in CSV_COLUMNS})
    return "\ufeff" + output.getvalue()
