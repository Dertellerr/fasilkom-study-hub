"""Validasi tujuan redirect agar tidak menjadi open redirect."""

_MAX_LENGTH = 2048
_CONTROL_CHARS = set("\r\n\t")


def safe_return_to(value: str | None, default: str = "/") -> str:
    if value is None:
        return default

    value = value.strip()
    if not value or len(value) > _MAX_LENGTH:
        return default
    if not value.startswith("/") or value.startswith("//"):
        return default
    if "\\" in value or any(char in _CONTROL_CHARS for char in value):
        return default
    if value.startswith("/login"):
        return default

    return value
