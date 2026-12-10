"""Konfigurasi backend STucil.

Semua nilai dibaca dari environment variable. Untuk pengembangan lokal,
salin `backend/.env.example` menjadi `backend/.env` lalu sesuaikan.
"""

from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DEV_SECRET = "dev-only-change-me-before-deploying-32chars"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    environment: str = "development"

    # Default CAS supaya aplikasi tidak pernah menerima login apa pun tanpa
    # memeriksa akun SSO UI. Mock harus diaktifkan eksplisit dan tidak pernah
    # dipakai saat ENVIRONMENT=production.
    # `NEXT_PUBLIC_AUTH_MODE` sengaja didukung sebagai alias supaya mode
    # frontend dan backend bisa memakai satu nilai yang sama.
    auth_mode: Literal["mock", "cas"] = Field(
        default="cas",
        validation_alias=AliasChoices("AUTH_MODE", "NEXT_PUBLIC_AUTH_MODE"),
    )

    session_secret: str = Field(
        default=DEFAULT_DEV_SECRET,
        validation_alias=AliasChoices("SESSION_SECRET", "AUTH_SECRET"),
    )
    session_ttl_seconds: int = Field(default=60 * 60 * 12, ge=60)
    cookie_name: str = "stucil_session"
    cookie_secure: bool | None = None

    public_app_url: str = "http://localhost:3000"

    cas_url: str = "https://sso.ui.ac.id/cas2"
    cas_version: Literal["1.0", "2.0", "3.0"] = "2.0"
    cas_service_url: str | None = None
    cas_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    # true memaksa SSO UI menampilkan form login ulang (berguna saat menguji
    # bahwa autentikasi benar-benar diperiksa).
    cas_renew: bool = False

    cors_origins: str = "http://localhost:3000"

    # Database milik backend Python. Frontend tidak pernah mengakses database
    # secara langsung; semua data lewat REST API.
    database_url: str = Field(
        default="sqlite:///./data/stucil.db",
        validation_alias=AliasChoices("DATABASE_URL"),
    )
    database_auto_create: bool = Field(
        default=True,
        validation_alias=AliasChoices("DATABASE_AUTO_CREATE"),
    )
    # Zona waktu untuk menghitung "hari ini", batas minggu, streak Gym, dan
    # hitung mundur deadline Tugas.
    gym_timezone: str = Field(
        default="Asia/Jakarta",
        validation_alias=AliasChoices("GYM_TIMEZONE"),
    )

    # Sinkronisasi tugas dari SCELE (Moodle Fasilkom UI). Mode `live` selalu
    # menghubungi SCELE; `mock` memakai data contoh tanpa jaringan; `fallback`
    # mencoba live lalu memakai data contoh bila SCELE tidak dapat dihubungi.
    # Mode selain `live` ditolak saat ENVIRONMENT=production.
    scele_base_url: str = "https://scele.cs.ui.ac.id"
    scele_mode: Literal["live", "mock", "fallback"] = "live"
    scele_timeout_seconds: float = Field(default=20.0, gt=0, le=120)
    scele_sync_days_before: int = Field(default=14, ge=0, le=365)
    scele_sync_days_after: int = Field(default=120, ge=1, le=365)

    # Sinkronisasi jadwal kuliah dari SLCM UI
    # (https://slcm.ui.ac.id/akademik/course-plan/view-schedule). SLCM memakai
    # Keycloak SSO UI (login.ui.ac.id); backend melakukan authorization code +
    # PKCE dengan kredensial yang dikirim pengguna sekali per sync.
    slcm_base_url: str = "https://slcm.ui.ac.id/akademik"
    slcm_api_base_url: str = "https://slcm.ui.ac.id/akademik/api"
    slcm_keycloak_url: str = "https://login.ui.ac.id"
    slcm_keycloak_realm: str = "main"
    slcm_keycloak_client_id: str = "slcm-akademik"
    slcm_redirect_uri: str = "https://slcm.ui.ac.id/akademik/"
    slcm_mode: Literal["live", "mock", "fallback"] = "live"
    slcm_timeout_seconds: float = Field(default=25.0, gt=0, le=120)

    @field_validator(
        "public_app_url",
        "cas_url",
        "scele_base_url",
        "slcm_base_url",
        "slcm_api_base_url",
        "slcm_keycloak_url",
    )
    @classmethod
    def strip_trailing_slash(cls, value: str) -> str:
        return value.strip().rstrip("/")

    @field_validator("database_url")
    @classmethod
    def strip_database_url(cls, value: str) -> str:
        """Toleransi salah tempel: kutip, awalan `DATABASE_URL=`, baris baru."""

        cleaned = value.strip()
        for _ in range(3):
            changed = False
            if cleaned.lower().startswith("database_url="):
                cleaned = cleaned.split("=", 1)[1].strip()
                changed = True
            if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in "\"'":
                cleaned = cleaned[1:-1].strip()
                changed = True
            if not changed:
                break
        return cleaned.replace("\r", "").replace("\n", "").replace("\t", "")

    @field_validator("gym_timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Zona waktu tidak dikenal: {value}") from exc
        return value

    @field_validator("auth_mode", mode="before")
    @classmethod
    def normalize_mode(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("scele_mode", mode="before")
    @classmethod
    def normalize_scele_mode(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("slcm_mode", mode="before")
    @classmethod
    def normalize_slcm_mode(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @property
    def is_production(self) -> bool:
        return self.environment.strip().lower() == "production"

    @property
    def secure_cookie(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.public_app_url.startswith("https://")

    @property
    def effective_cas_service_url(self) -> str:
        return self.cas_service_url or f"{self.public_app_url}/api/auth/cas/callback"

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [item.strip().rstrip("/") for item in self.cors_origins.split(",")]
        origins = [origin for origin in origins if origin]
        public_origin = self.public_app_url.rstrip("/")
        if public_origin and public_origin not in origins:
            origins.append(public_origin)
        return origins

    def validate_runtime(self) -> None:
        """Cegah deployment produksi memakai secret contoh."""
        if not self.is_production:
            return

        if self.session_secret == DEFAULT_DEV_SECRET:
            raise RuntimeError(
                "SESSION_SECRET wajib diganti dengan nilai acak sebelum deploy produksi."
            )

        if len(self.session_secret) < 32:
            raise RuntimeError("SESSION_SECRET minimal 32 karakter untuk produksi.")

        # Kredensial SSO melewati browser -> backend, jadi transport wajib TLS.
        if not self.public_app_url.startswith("https://"):
            raise RuntimeError("PUBLIC_APP_URL wajib memakai HTTPS di produksi.")

        if not self.cas_url.startswith("https://"):
            raise RuntimeError("CAS_URL wajib memakai HTTPS di produksi.")

        # Data contoh SCELE tidak boleh muncul sebagai tugas sungguhan di
        # produksi.
        if self.scele_mode != "live":
            raise RuntimeError(
                "SCELE_MODE wajib `live` di produksi (mock/fallback hanya untuk "
                "pengembangan lokal)."
            )

        # Jadwal contoh SLCM juga tidak boleh muncul sebagai jadwal sungguhan.
        if self.slcm_mode != "live":
            raise RuntimeError(
                "SLCM_MODE wajib `live` di produksi (mock/fallback hanya untuk "
                "pengembangan lokal)."
            )

        # Kredensial SSO untuk SLCM melewati server, jadi semua endpoint wajib
        # TLS.
        for name, value in (
            ("SLCM_BASE_URL", self.slcm_base_url),
            ("SLCM_API_BASE_URL", self.slcm_api_base_url),
            ("SLCM_KEYCLOAK_URL", self.slcm_keycloak_url),
        ):
            if not value.startswith("https://"):
                raise RuntimeError(f"{name} wajib memakai HTTPS di produksi.")

        # SQLite di disk produksi bisa hilang saat redeploy dan tidak cocok
        # untuk beberapa instance. Wajib pakai PostgreSQL/Supabase.
        if self.database_url.startswith("sqlite"):
            raise RuntimeError(
                "DATABASE_URL wajib memakai PostgreSQL/Supabase di produksi."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
