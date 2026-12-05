"""Model domain user yang dipakai lintas service dan router."""

from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class UserProfile:
    username: str
    name: str
    role: str = "mahasiswa"
    npm: str | None = None
    nip: str | None = None
    org_code: str | None = None
    faculty: str | None = None
    study_program: str | None = None

    def public_dict(self) -> dict[str, str | None]:
        data = asdict(self)
        # Jangan pernah mengirim atribut mentah CAS ke browser.
        return data
