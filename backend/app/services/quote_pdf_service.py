"""
quote_pdf_service.py — Generación ligera de PDF corporativo para cotizaciones (fpdf2).
Sin navegadores headless ni dependencias pesadas.
"""
from typing import Any, Dict
from fpdf import FPDF


def _safe_text(value: Any) -> str:
    """Sanitiza texto a Latin-1 seguro para fuentes estándar de FPDF."""
    if value is None:
        return ""
    text = str(value)
    replacements = {
        "\u2014": "-",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
        "\u2026": "...",
        "\u00a0": " ",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return text.encode("latin-1", errors="replace").decode("latin-1")


def _fmt_cop(amount: Any) -> str:
    try:
        val = float(amount or 0)
    except (TypeError, ValueError):
        val = 0.0
    formatted = f"{val:,.0f}".replace(",", ".")
    return f"${formatted} COP"


def render_quote_pdf(quote_data: Dict[str, Any], company_data: Dict[str, Any]) -> bytes:
    """Genera un PDF corporativo binario para una cotización."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()

    company_name = _safe_text(company_data.get("name") or "Vertical ERP")
    company_nit = _safe_text(company_data.get("company_nit") or "")
    company_phone = _safe_text(company_data.get("company_phone") or "")
    bank_info = _safe_text(company_data.get("bank_account_info") or "Pagos en línea vía Factus Pay (Bre-B / PSE)")

    quote_number = _safe_text(quote_data.get("quote_number") or "COT-0001")
    version = int(quote_data.get("version") or 1)
    title = _safe_text(quote_data.get("title") or "Cotización de Servicios / Productos")
    contact_name = _safe_text(quote_data.get("contact_name") or "Cliente")
    status_label = _safe_text(str(quote_data.get("status") or "draft").upper())
    issued_at = _safe_text(str(quote_data.get("issued_at") or "")[:10])
    valid_until = _safe_text(str(quote_data.get("valid_until") or "")[:10])

    # Header bar
    pdf.set_fill_color(15, 23, 42)
    pdf.rect(0, 0, 210, 32, style="F")

    pdf.set_xy(14, 8)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(120, 8, company_name)

    pdf.set_xy(135, 8)
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(61, 7, f"{quote_number} - v{version}", align="R")

    pdf.set_xy(14, 18)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(203, 213, 225)
    meta_parts = []
    if company_nit:
        meta_parts.append(f"NIT: {company_nit}")
    if company_phone:
        meta_parts.append(f"Tel: {company_phone}")
    pdf.cell(120, 6, "  |  ".join(meta_parts) if meta_parts else "Propuesta Comercial Formal")

    pdf.set_xy(135, 18)
    pdf.cell(61, 6, f"Estado: {status_label}", align="R")

    # Quote title & customer details
    pdf.set_xy(14, 40)
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "B", 13)
    pdf.multi_cell(182, 7, title)

    y_info = pdf.get_y() + 3
    pdf.set_fill_color(248, 250, 252)
    pdf.set_draw_color(226, 232, 240)
    pdf.rect(14, y_info, 182, 18, style="DF")

    pdf.set_xy(18, y_info + 3)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_text_color(71, 85, 105)
    pdf.cell(90, 5, "PARA / CLIENTE:")
    pdf.cell(42, 5, "EMISIÓN:")
    pdf.cell(42, 5, "VÁLIDA HASTA:")

    pdf.set_xy(18, y_info + 9)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(90, 6, contact_name[:46])
    pdf.cell(42, 6, issued_at or "-")
    pdf.cell(42, 6, valid_until or "-")

    # Items table header
    y_tbl = y_info + 26
    pdf.set_xy(14, y_tbl)
    pdf.set_fill_color(226, 232, 240)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_text_color(30, 41, 59)
    pdf.cell(86, 8, "  Descripción", border=0, fill=True)
    pdf.cell(18, 8, "Cant.", border=0, align="R", fill=True)
    pdf.cell(28, 8, "V. Unit.", border=0, align="R", fill=True)
    pdf.cell(22, 8, "Desc.", border=0, align="R", fill=True)
    pdf.cell(28, 8, "Subtotal  ", border=0, align="R", fill=True)
    pdf.ln()

    # Items rows
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(30, 41, 59)
    for idx, item in enumerate(quote_data.get("items") or []):
        desc = _safe_text(item.get("description") or "")[:52]
        qty = float(item.get("quantity") or 1)
        unit_price = float(item.get("unit_price") or 0)
        disc = float(item.get("discount") or 0)
        subtotal = float(item.get("subtotal") if item.get("subtotal") is not None else (qty * unit_price - disc))

        fill = idx % 2 == 1
        pdf.set_fill_color(248, 250, 252)
        pdf.set_x(14)
        pdf.cell(86, 7.5, f"  {desc}", border="B", fill=fill)
        pdf.cell(18, 7.5, f"{qty:g}", border="B", align="R", fill=fill)
        pdf.cell(28, 7.5, _fmt_cop(unit_price).replace(" COP", ""), border="B", align="R", fill=fill)
        pdf.cell(22, 7.5, _fmt_cop(disc).replace(" COP", ""), border="B", align="R", fill=fill)
        pdf.cell(28, 7.5, _fmt_cop(subtotal).replace(" COP", "") + "  ", border="B", align="R", fill=fill)
        pdf.ln()

    # Totals block
    pdf.ln(5)
    y_tot = pdf.get_y()
    if y_tot > 235:
        pdf.add_page()
        y_tot = pdf.get_y()

    def _total_line(label: str, value: str, bold: bool = False) -> None:
        pdf.set_x(122)
        pdf.set_font("Helvetica", "B" if bold else "", 10 if bold else 9.5)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(38, 7, label, align="R")
        pdf.cell(36, 7, value, align="R")
        pdf.ln()

    _total_line("Subtotal:", _fmt_cop(quote_data.get("subtotal")))
    if float(quote_data.get("discount") or 0) > 0:
        _total_line("Descuento:", f"-{_fmt_cop(quote_data.get('discount'))}")
    _total_line("IVA:", _fmt_cop(quote_data.get("tax")))

    pdf.set_draw_color(15, 23, 42)
    pdf.line(126, pdf.get_y() + 1, 196, pdf.get_y() + 1)
    pdf.ln(2)
    _total_line("TOTAL:", _fmt_cop(quote_data.get("total")), bold=True)

    # Terms & notes
    terms = _safe_text(quote_data.get("terms") or "")
    notes = _safe_text(quote_data.get("notes") or "")
    pdf.ln(6)
    if terms:
        pdf.set_x(14)
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(182, 6, "Condiciones Comerciales", ln=1)
        pdf.set_x(14)
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(71, 85, 105)
        pdf.multi_cell(182, 5, terms)
        pdf.ln(3)

    if notes:
        pdf.set_x(14)
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(182, 6, "Observaciones", ln=1)
        pdf.set_x(14)
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(71, 85, 105)
        pdf.multi_cell(182, 5, notes)
        pdf.ln(3)

    pdf.set_x(14)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(182, 6, "Información de Pago", ln=1)
    pdf.set_x(14)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(71, 85, 105)
    pdf.multi_cell(182, 5, bank_info)

    raw = pdf.output()
    return bytes(raw) if isinstance(raw, (bytes, bytearray)) else raw.encode("latin-1")
