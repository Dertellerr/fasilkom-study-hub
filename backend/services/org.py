"""Lookup kode organisasi (kd_org) UI.

Data diambil dari referensi `docs/sso-reference/src/kd_org/codes.ts` dan
diubah menjadi JSON agar backend Python tidak bergantung pada Node.js.
"""

import json
from functools import lru_cache
from pathlib import Path

_CODES_PATH = Path(__file__).with_name("org_codes.json")


@lru_cache
def _codes() -> dict[str, dict[str, str]]:
    with _CODES_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)


def _faculty_name(value: str) -> str:
    value = value.strip()
    if value.startswith(("Fakultas", "Sekolah", "Program")):
        return value
    return f"Fakultas {value}"


def lookup_org(code: str | None) -> tuple[str | None, str | None]:
    """Kembalikan (fakultas, program studi) untuk sebuah kd_org."""
    if not code:
        return None, None

    entry = _codes().get(code.strip())
    if not entry:
        return None, None

    faculty = _faculty_name(entry.get("faculty", "")) or None
    major = entry.get("major", "").split(" (", 1)[0].strip() or None
    return faculty, major
