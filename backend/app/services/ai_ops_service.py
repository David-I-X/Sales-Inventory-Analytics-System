"""
ai_ops_service.py — IA Operativa Local-First / Zero-Burn para PyMEs colombianas:
1. Matching difuso local (rapidfuzz + tokens) de WhatsApp/texto a cotización contra catálogo real ($0).
2. OCR local en español con Tesseract + Pillow ($0) para fotos de comprobantes.
3. Único proveedor externo opcional: Google Gemini (GEMINI_MODEL, por defecto gemini-2.5-flash-lite),
   usado solo para notas de voz o fotos borrosas que superan el nivel local, con hash SHA-256 y cuotas.
"""
import base64
import hashlib
import io
import re
import subprocess
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.core.config import settings

try:
    from rapidfuzz import fuzz as rf_fuzz  # type: ignore
except ImportError:
    rf_fuzz = None

try:
    from PIL import Image, ImageOps  # type: ignore
except ImportError:
    Image = None
    ImageOps = None

SPANISH_NUMBERS: Dict[str, int] = {
    "un": 1,
    "una": 1,
    "uno": 1,
    "dos": 2,
    "tres": 3,
    "cuatro": 4,
    "cinco": 5,
    "seis": 6,
    "siete": 7,
    "ocho": 8,
    "nueve": 9,
    "diez": 10,
    "once": 11,
    "doce": 12,
    "trece": 13,
    "catorce": 14,
    "quince": 15,
    "dieciseis": 16,
    "diecisiete": 17,
    "dieciocho": 18,
    "diecinueve": 19,
    "veinte": 20,
}

STOPWORDS = {
    "de", "del", "la", "las", "el", "los", "un", "una", "unos", "unas",
    "por", "para", "con", "sin", "que", "me", "te", "favor", "hola",
    "necesito", "quiero", "cotizar", "cotizacion", "cotizame", "precio",
    "valor", "enviame", "enviar", "mandame", "busco", "requiero",
    "buenos", "buenas", "dias", "tardes", "noches", "gracias",
    "unidad", "unidades", "und", "metro", "metros", "caja", "cajas",
    "hora", "horas", "servicio", "servicios", "mas", "y", "e", "o",
}

INTRO_PATTERN = re.compile(
    r"^(?:hola[\s,!.:-]*|buen(?:os|as)\s+(?:dias|tardes|noches)[\s,!.:-]*|"
    r"por\s+favor[\s,:-]*|necesito|quiero|requiero|busco|cotizame|cotizar|"
    r"mandame|enviame|me\s+(?:interesa|cotizas|envias))\s+",
    re.IGNORECASE,
)


def compute_media_hash(data: bytes) -> str:
    """Calcula el hash SHA-256 determinístico de un audio o imagen para caché y deduplicación."""
    return hashlib.sha256(data or b"").hexdigest()


def evaluate_monthly_quota(used_calls: int, monthly_limit: int) -> Dict[str, Any]:
    """Evalúa si el tenant aún tiene llamadas externas Gemini disponibles este mes."""
    limit = max(0, int(monthly_limit or 0))
    used = max(0, int(used_calls or 0))
    remaining = max(0, limit - used)
    return {
        "allowed": used < limit,
        "used": used,
        "limit": limit,
        "remaining": remaining,
    }


def should_escalate_receipt_to_gemini(
    extracted: Dict[str, Any],
    raw_text: str,
) -> bool:
    """
    Decide si un comprobante debe escalarse a Gemini Vision o resolverse localmente a $0.
    Solo escala si el texto OCR está vacío, no se encontró monto COP o la confianza es baja.
    """
    if not (raw_text or "").strip():
        return True
    if float(extracted.get("amount") or 0.0) <= 0.0:
        return True
    if float(extracted.get("confidence") or 0.0) < 0.55:
        return True
    return False


def _strip_accents(value: str) -> str:
    nfkd = unicodedata.normalize("NFKD", value or "")
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _normalize_token(token: str) -> str:
    tok = _strip_accents(token.lower())
    tok = re.sub(r"[^a-z0-9]", "", tok)
    if len(tok) > 4 and tok.endswith("es"):
        return tok[:-2]
    if len(tok) > 3 and tok.endswith("s"):
        return tok[:-1]
    return tok


def _tokenize_significant(text: str) -> set[str]:
    clean = _strip_accents(text.lower())
    raw_tokens = re.findall(r"[a-z0-9]+", clean)
    result: set[str] = set()
    for raw in raw_tokens:
        if raw in STOPWORDS or raw.isdigit():
            continue
        norm = _normalize_token(raw)
        if len(norm) >= 2 and norm not in STOPWORDS:
            result.add(norm)
    return result


def _split_quote_clauses(text: str) -> List[str]:
    normalized = _strip_accents(text or "")
    parts = re.split(
        r"(?:\s*,\s*|\s*;\s*|\n+|\s+\b(?:y|e|mas|ademas|tambien)\b\s+)",
        normalized,
        flags=re.IGNORECASE,
    )
    clauses: List[str] = []
    for part in parts:
        cleaned = part.strip(" .:-")
        for _ in range(3):
            updated = INTRO_PATTERN.sub("", cleaned).strip(" .:-")
            if updated == cleaned:
                break
            cleaned = updated
        if cleaned and len(cleaned) >= 2:
            clauses.append(cleaned)
    return clauses


def _extract_quantity_and_desc(clause: str) -> Tuple[float, str]:
    m_x_prefix = re.match(r"^x\s*(\d+(?:[.,]\d+)?)\s+(.+)$", clause, flags=re.IGNORECASE)
    if m_x_prefix:
        qty = float(m_x_prefix.group(1).replace(",", "."))
        return max(qty, 1.0), m_x_prefix.group(2).strip()

    m_num = re.match(
        r"^(\d+(?:[.,]\d+)?)\s*(?:x\b|unidades?|unds?|und\.?|pcs?|metros?|mts?|m\b|cajas?|horas?|hrs?)?\s+(.+)$",
        clause,
        flags=re.IGNORECASE,
    )
    if m_num:
        qty = float(m_num.group(1).replace(",", "."))
        return max(qty, 1.0), m_num.group(2).strip()

    m_word = re.match(
        r"^([a-z]+)\s+(?:unidades?\s+de\s+|metros?\s+de\s+|cajas?\s+de\s+)?(.+)$",
        clause.lower(),
    )
    if m_word and m_word.group(1) in SPANISH_NUMBERS:
        qty = float(SPANISH_NUMBERS[m_word.group(1)])
        return qty, m_word.group(2).strip()

    m_tail = re.match(r"^(.+?)\s+x\s*(\d+(?:[.,]\d+)?)$", clause, flags=re.IGNORECASE)
    if m_tail:
        qty = float(m_tail.group(2).replace(",", "."))
        return max(qty, 1.0), m_tail.group(1).strip()

    return 1.0, clause.strip()


def _match_catalog_item(
    desc: str,
    catalog_items: List[Dict[str, Any]],
) -> Tuple[Optional[Dict[str, Any]], float]:
    """Empareja una descripción con el catálogo combinando tokens + fuzzy rapidfuzz ($0)."""
    desc_clean = _strip_accents(desc.lower()).strip()
    desc_tokens = _tokenize_significant(desc)
    best_item: Optional[Dict[str, Any]] = None
    best_score = 0.0

    for item in catalog_items:
        sku = str(item.get("sku") or "").strip()
        name = str(item.get("name") or "").strip()
        if sku and sku.lower() in desc_clean:
            return item, 1.0

        name_clean = _strip_accents(name.lower()).strip()
        name_tokens = _tokenize_significant(name)
        if not name_tokens or not desc_tokens:
            continue

        overlap = desc_tokens & name_tokens
        if not overlap:
            for dt in desc_tokens:
                for nt in name_tokens:
                    if len(dt) >= 5 and len(nt) >= 5 and (dt in nt or nt in dt):
                        overlap.add(nt)

        token_score = 0.0
        if overlap:
            coverage_desc = len(overlap) / len(desc_tokens)
            coverage_name = len(overlap) / len(name_tokens)
            token_score = 0.65 * coverage_desc + 0.35 * coverage_name

        fuzzy_score = 0.0
        if rf_fuzz is not None and desc_clean and name_clean:
            set_ratio = rf_fuzz.token_set_ratio(desc_clean, name_clean) / 100.0
            sort_ratio = rf_fuzz.token_sort_ratio(desc_clean, name_clean) / 100.0
            # Requerir similitud por token individual para evitar falsos positivos en "soporte especial"
            per_token_best = []
            for dt in desc_tokens:
                t_best = max(rf_fuzz.ratio(dt, nt) / 100.0 for nt in name_tokens)
                per_token_best.append(t_best)
            avg_tok = sum(per_token_best) / len(per_token_best) if per_token_best else 0.0
            if avg_tok >= 0.65:
                fuzzy_score = 0.55 * set_ratio + 0.25 * sort_ratio + 0.20 * avg_tok

        score = round(max(token_score, fuzzy_score), 3)
        if score > best_score:
            best_score = score
            best_item = item

    if best_item and best_score >= 0.45:
        return best_item, best_score
    return None, 0.0


def parse_quote_request_to_items(
    text: str,
    catalog_items: List[Dict[str, Any]],
    tax_rate: float = 0.19,
) -> Dict[str, Any]:
    """
    Convierte una solicitud en español (WhatsApp, dictado web o audio transcrito) en líneas
    de cotización emparejadas contra el catálogo real del tenant. 100% local a costo $0.
    """
    clauses = _split_quote_clauses(text)
    if not clauses and (text or "").strip():
        clauses = [text.strip()]

    items: List[Dict[str, Any]] = []
    subtotal = 0.0
    matched_count = 0
    unmatched_count = 0

    for clause in clauses:
        qty, desc = _extract_quantity_and_desc(clause)
        if not desc:
            continue
        match, confidence = _match_catalog_item(desc, catalog_items or [])

        if match:
            unit_price = float(match.get("sale_price") or 0.0)
            line_total = round(qty * unit_price, 2)
            subtotal += line_total
            matched_count += 1
            items.append(
                {
                    "product_id": match.get("id"),
                    "sku": match.get("sku"),
                    "description": match.get("name") or desc,
                    "quantity": int(qty) if qty.is_integer() else qty,
                    "unit_measure": match.get("unit_measure") or "unidad",
                    "item_type": match.get("item_type") or "product",
                    "unit_price": unit_price,
                    "total": line_total,
                    "matched_from_catalog": True,
                    "needs_price_review": unit_price <= 0,
                    "match_confidence": confidence,
                }
            )
        else:
            unmatched_count += 1
            items.append(
                {
                    "product_id": None,
                    "sku": None,
                    "description": desc[0].upper() + desc[1:] if len(desc) > 1 else desc.upper(),
                    "quantity": int(qty) if qty.is_integer() else qty,
                    "unit_measure": "unidad",
                    "item_type": "service",
                    "unit_price": 0.0,
                    "total": 0.0,
                    "matched_from_catalog": False,
                    "needs_price_review": True,
                    "match_confidence": 0.0,
                }
            )

    subtotal = round(subtotal, 2)
    tax = round(subtotal * float(tax_rate), 2)
    total = round(subtotal + tax, 2)

    return {
        "items": items,
        "subtotal": subtotal,
        "tax_rate": float(tax_rate),
        "tax": tax,
        "total": total,
        "matched_count": matched_count,
        "unmatched_count": unmatched_count,
    }


def _preprocess_image_for_ocr(image_bytes: bytes) -> bytes:
    """Convierte a escala de grises y mejora contraste usando Pillow para Tesseract."""
    if Image is None:
        return image_bytes
    with Image.open(io.BytesIO(image_bytes)) as img:
        gray = img.convert("L")
        if ImageOps is not None:
            gray = ImageOps.autocontrast(gray)
        # Escalar ligeramente imágenes muy pequeñas para mejorar reconocimiento de cifras
        w, h = gray.size
        if w < 1000 and w > 0:
            scale = min(2.0, 1200.0 / float(w))
            gray = gray.resize((int(w * scale), int(h * scale)))
        out = io.BytesIO()
        gray.save(out, format="PNG")
        return out.getvalue()


def run_local_tesseract_ocr(image_bytes: bytes) -> Optional[str]:
    """Ejecuta OCR local gratuito con Tesseract en español. Retorna None si no está disponible."""
    if not image_bytes:
        return None
    try:
        png_bytes = _preprocess_image_for_ocr(image_bytes)
        proc = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "spa", "--psm", "6"],
            input=png_bytes,
            capture_output=True,
            timeout=12,
            check=False,
        )
        if proc.returncode != 0:
            return None
        text_out = proc.stdout.decode("utf-8", errors="ignore").strip()
        return text_out or None
    except Exception:
        return None


async def _call_gemini_inline_media(
    media_bytes: bytes,
    mime_type: str,
    prompt: str,
) -> str:
    """Llamada única unificada al proveedor externo configurado (Gemini Flash-Lite)."""
    gemini_key = (settings.GEMINI_API_KEY or "").strip()
    if not gemini_key:
        raise ValueError(
            "GEMINI_API_KEY no está configurada. Usa dictado web gratis o pega el texto del mensaje."
        )

    model_name = (settings.GEMINI_MODEL or "gemini-2.5-flash-lite").strip()
    b64 = base64.b64encode(media_bytes).decode("ascii")
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model_name}:generateContent?key={gemini_key}"
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": mime_type, "data": b64}},
                ]
            }
        ]
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, json=payload)
    if resp.status_code >= 400:
        raise ValueError(f"Error consultando Gemini ({resp.status_code}).")
    data = resp.json()
    candidates = data.get("candidates") or []
    parts = (((candidates[0] if candidates else {}).get("content") or {}).get("parts") or [])
    result_text = " ".join(str(p.get("text") or "") for p in parts).strip()
    if not result_text:
        raise ValueError("Gemini no devolvió texto para el archivo enviado.")
    return result_text


async def transcribe_audio_bytes(
    audio_bytes: bytes,
    mime_type: str = "audio/ogg",
) -> Dict[str, Any]:
    """
    Transcribe una nota de voz de WhatsApp usando únicamente Gemini (GEMINI_MODEL).
    """
    if not audio_bytes:
        raise ValueError("El archivo de audio está vacío.")
    model_name = (settings.GEMINI_MODEL or "gemini-2.5-flash-lite").strip()
    transcript = await _call_gemini_inline_media(
        media_bytes=audio_bytes,
        mime_type=mime_type,
        prompt=(
            "Transcribe literalmente en español colombiano este audio comercial de WhatsApp. "
            "Devuelve únicamente el texto transcrito."
        ),
    )
    return {
        "text": transcript,
        "provider": model_name,
        "estimated_cost_usd": 0.00045,
    }


async def extract_receipt_text_with_gemini(
    image_bytes: bytes,
    mime_type: str = "image/jpeg",
) -> str:
    """Extrae texto de una foto difícil/borrosa usando Gemini Flash-Lite."""
    return await _call_gemini_inline_media(
        media_bytes=image_bytes,
        mime_type=mime_type,
        prompt=(
            "Extrae literalmente el texto visible de este comprobante o recibo de pago colombiano "
            "(banco o método, valor/total, referencia o CUS, NIT y nombre del comercio si aparecen). "
            "Devuelve solo texto plano línea por línea."
        ),
    )


async def extract_receipt_from_image_bytes(
    image_bytes: bytes,
    mime_type: str = "image/jpeg",
    allow_gemini: bool = True,
) -> Dict[str, Any]:
    """
    Cascada Local-First para fotos de comprobantes:
    1) Tesseract OCR local en español ($0).
    2) Si confianza/monto insuficientes y allow_gemini + GEMINI_API_KEY -> Gemini Flash-Lite.
    """
    if not image_bytes:
        raise ValueError("La imagen del comprobante está vacía.")

    ocr_text = run_local_tesseract_ocr(image_bytes) or ""
    local_extracted = parse_receipt_text(ocr_text) if ocr_text else {
        "amount": 0.0,
        "nit": None,
        "reference": None,
        "supplier_name": None,
        "payment_method": "transfer",
        "currency": "COP",
        "confidence": 0.0,
    }

    if not should_escalate_receipt_to_gemini(local_extracted, ocr_text):
        return {
            "raw_text": ocr_text,
            "extracted": local_extracted,
            "provider": "tesseract_local",
            "used_external_api": False,
            "estimated_cost_usd": 0.0,
        }

    gemini_key = (settings.GEMINI_API_KEY or "").strip()
    if allow_gemini and gemini_key:
        model_name = (settings.GEMINI_MODEL or "gemini-2.5-flash-lite").strip()
        gem_text = await extract_receipt_text_with_gemini(image_bytes, mime_type=mime_type)
        gem_extracted = parse_receipt_text(gem_text)
        return {
            "raw_text": gem_text,
            "extracted": gem_extracted,
            "provider": model_name,
            "used_external_api": True,
            "estimated_cost_usd": 0.00012,
        }

    if ocr_text:
        return {
            "raw_text": ocr_text,
            "extracted": local_extracted,
            "provider": "tesseract_local",
            "used_external_api": False,
            "estimated_cost_usd": 0.0,
        }

    raise ValueError(
        "No se pudo leer el texto de la imagen localmente. "
        "Pega el texto del comprobante o configura GEMINI_API_KEY para respaldo visual."
    )


def _parse_cop_amount(raw_text: str) -> float:
    """Extrae montos COP en formatos colombianos ($1.250.000, 850 mil, 1,2 millones)."""
    low = _strip_accents((raw_text or "").lower())

    m_mill = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:millon(?:es)?|m\b)", low)
    if m_mill:
        val = float(m_mill.group(1).replace(",", "."))
        return round(val * 1_000_000, 2)

    m_mil = re.search(r"(\d+(?:[.,]\d+)?)\s*mil\b", low)
    if m_mil:
        val = float(m_mil.group(1).replace(",", "."))
        return round(val * 1_000, 2)

    labeled = re.findall(
        r"(?:valor|total|monto|pagado|recibido|\$)\s*[:\-]?\s*\$?\s*(\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d{4,9})",
        low,
    )
    candidates = labeled or re.findall(r"\b(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?)\b", low)
    if not candidates:
        return 0.0

    best = 0.0
    for cand in candidates:
        cleaned = cand.strip()
        if "." in cleaned and "," in cleaned:
            if cleaned.rfind(",") > cleaned.rfind("."):
                cleaned = cleaned.replace(".", "").replace(",", ".")
            else:
                cleaned = cleaned.replace(",", "")
        elif cleaned.count(".") >= 1 and len(cleaned.split(".")[-1]) == 3:
            cleaned = cleaned.replace(".", "")
        elif cleaned.count(",") >= 1 and len(cleaned.split(",")[-1]) == 3:
            cleaned = cleaned.replace(",", "")
        else:
            cleaned = cleaned.replace(",", ".")
        try:
            num = float(cleaned)
            if num > best:
                best = num
        except ValueError:
            continue
    return round(best, 2)


def parse_receipt_text(text: str) -> Dict[str, Any]:
    """
    Extrae datos estructurados de texto OCR o mensaje de comprobante/recibo colombiano.
    """
    raw = text or ""
    low = _strip_accents(raw.lower())

    amount = _parse_cop_amount(raw)

    nit: Optional[str] = None
    m_nit = re.search(r"nit\s*[:#]?\s*(\d{1,3}(?:\.?\d{3}){2})\s*[- ]?\s*(\d)?", low)
    if m_nit:
        base = m_nit.group(1).replace(".", "")
        dv = m_nit.group(2)
        nit = f"{base}-{dv}" if dv is not None else base

    reference: Optional[str] = None
    stripped_raw = _strip_accents(raw)
    m_ref = re.search(
        r"(?:referencia|ref\.?|cus|aprobacion|transaccion)\s*[:#]?\s*([A-Z0-9\-]{4,32})",
        stripped_raw,
        flags=re.IGNORECASE,
    )
    if not m_ref:
        m_ref = re.search(
            r"comprobante\s*[:#]\s*([A-Z0-9\-]{4,32})|comprobante\s+([A-Z0-9\-]*\d[A-Z0-9\-]{3,31})",
            stripped_raw,
            flags=re.IGNORECASE,
        )
    if m_ref:
        reference = next((g for g in m_ref.groups() if g), None)
        if reference:
            reference = reference.strip()

    supplier_name: Optional[str] = None
    m_sup = re.search(
        r"(?:comercio|proveedor|beneficiario|empresa)\s*[:\-]\s*([^\n\r]+)",
        raw,
        flags=re.IGNORECASE,
    )
    if m_sup:
        supplier_name = m_sup.group(1).strip()

    payment_method = "transfer"
    if "bre-b" in low or "breb" in low or "llave" in low:
        payment_method = "breb"
    elif "nequi" in low:
        payment_method = "nequi"
    elif "daviplata" in low:
        payment_method = "daviplata"
    elif "bancolombia" in low:
        payment_method = "bancolombia"
    elif "pse" in low:
        payment_method = "pse"
    elif "efectivo" in low or "caja" in low:
        payment_method = "cash"
    elif "factus pay" in low or "factuspay" in low:
        payment_method = "factus_pay"

    signals = sum(1 for val in [amount > 0, nit, reference, supplier_name] if val)
    confidence = round(min(0.95, 0.25 + signals * 0.18), 2) if raw.strip() else 0.0

    return {
        "amount": amount,
        "nit": nit,
        "reference": reference,
        "supplier_name": supplier_name,
        "payment_method": payment_method,
        "currency": "COP",
        "confidence": confidence,
    }
