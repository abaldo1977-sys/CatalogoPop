from html import escape


def html_escape(value) -> str:
    """Escapa texto para insertarlo en HTML sin interpretar tags ni atributos."""
    return escape("" if value is None else str(value), quote=True)


def html_escape_br(value) -> str:
    """Escapa texto y conserva saltos de linea como <br> para mails/paginas."""
    return html_escape(value).replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br>")


def _slug(s: str, maxlen: int = 40) -> str:
    out = "".join(c if c.isalnum() else "_" for c in s.strip())
    return (out[:maxlen] or "sin_cliente").strip("_") or "sin_cliente"


def _to_int(v) -> int:
    try:
        return int(float(v)) if v not in (None, "") else 0
    except (ValueError, TypeError):
        return 0


def _item_raw_a_slim(it: dict) -> dict:
    """Convierte un item del JSON raw (campos completos) al shape slim que usa el JSX."""
    return {
        "c": (it.get("codigo") or "").strip(),
        "d": (it.get("descripcion") or "").strip(),
        "m": (it.get("marca") or "").strip() or "Sin marca",
        "t": (it.get("tipo") or "").strip() or "Sin tipo",
        "a": _to_int(it.get("disponible")),
        "s": _to_int(it.get("stock")),
    }
