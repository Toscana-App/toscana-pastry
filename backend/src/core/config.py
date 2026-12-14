import os

DEFAULT_DEV_SECRET_KEY = "super-secret-key-for-dev-only-12345"
DEFAULT_DEV_REFRESH_SECRET_KEY = "refresh-secret-key-for-dev-only-67890"
DEV_SECRET_KEY = DEFAULT_DEV_SECRET_KEY
# Postgres cancels any single statement that runs longer than this.
DEFAULT_DB_STATEMENT_TIMEOUT_MS = 15_000
# Product image storage (US-IMG-01). Only the local disk adapter exists today.
IMAGE_STORAGE_LOCAL = "local"
SUPPORTED_IMAGE_STORAGES = (IMAGE_STORAGE_LOCAL,)
DEFAULT_MEDIA_PUBLIC_BASE_URL = "http://localhost:8000/media"

_GOOGLE_AUTO_CREATE_TRUE = {"1", "true", "yes", "on"}
_GOOGLE_AUTO_CREATE_FALSE = {"0", "false", "no", "off"}


def _parse_google_auto_create(value: "str | None") -> "bool | None":
    if value is None:
        return None
    normalized = value.strip().lower()
    if not normalized:
        return None
    if normalized in _GOOGLE_AUTO_CREATE_TRUE:
        return True
    if normalized in _GOOGLE_AUTO_CREATE_FALSE:
        return False
    return None



class Settings:
    PROJECT_NAME: str = "Toscana Pastry"
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "dev").strip().lower()
    SECRET_KEY: str = os.getenv("SECRET_KEY", DEFAULT_DEV_SECRET_KEY)
    REFRESH_SECRET_KEY: str = os.getenv(
        "REFRESH_SECRET_KEY", DEFAULT_DEV_REFRESH_SECRET_KEY
    )
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "15"))
    REFRESH_TOKEN_EXPIRE_DAYS: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))
    CORS_ORIGINS: list = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
        if origin.strip()
    ]
    GOOGLE_CLIENT_ID: str = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    GOOGLE_AUTO_CREATE: "bool | None" = _parse_google_auto_create(
        os.getenv("GOOGLE_AUTO_CREATE")
    )
    GOOGLE_NONCE_TTL_SECONDS: int = int(os.getenv("GOOGLE_NONCE_TTL_SECONDS", "600"))
    MP_ACCESS_TOKEN: str = os.getenv("MP_ACCESS_TOKEN", "")
    MP_WEBHOOK_SECRET: str = os.getenv("MP_WEBHOOK_SECRET", "")
    MP_NOTIFICATION_URL: str = os.getenv("MP_NOTIFICATION_URL", "")
    MP_BACK_URL: str = os.getenv("MP_BACK_URL", "")
    PUBLIC_BASE_URL: str = os.getenv("PUBLIC_BASE_URL", "http://localhost:8000")
    PUBLIC_APP_URL: str = os.getenv("PUBLIC_APP_URL", "http://localhost:3000")
    PDFGEN_URL: str = os.getenv("PDFGEN_URL", "http://localhost:8100")
    MEDIA_ROOT: str = os.getenv(
        "MEDIA_ROOT",
        os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "media")
        ),
    )
    IMAGE_STORAGE: str = os.getenv("IMAGE_STORAGE", IMAGE_STORAGE_LOCAL).strip().lower()
    MEDIA_PUBLIC_BASE_URL: str = os.getenv(
        "MEDIA_PUBLIC_BASE_URL", DEFAULT_MEDIA_PUBLIC_BASE_URL
    ).strip()
    AFRELAY_URL: "str | None" = os.getenv("AFRELAY_URL") or None
    AFRELAY_JWT_SECRET: "str | None" = os.getenv("AFRELAY_JWT_SECRET") or None
    DB_STATEMENT_TIMEOUT_MS: int = int(
        os.getenv("DB_STATEMENT_TIMEOUT_MS", str(DEFAULT_DB_STATEMENT_TIMEOUT_MS))
    )

    @property
    def google_auto_create(self) -> bool:
        if self.GOOGLE_AUTO_CREATE is not None:
            return self.GOOGLE_AUTO_CREATE
        return self.ENVIRONMENT != "prod"

    def validate_for_startup(self) -> None:
        if self.ENVIRONMENT not in ("dev", "prod"):
            raise RuntimeError(
                f"ENVIRONMENT inválido: {self.ENVIRONMENT!r} (usar 'dev' o 'prod')"
            )
        if self.DB_STATEMENT_TIMEOUT_MS <= 0:
            raise RuntimeError(
                "DB_STATEMENT_TIMEOUT_MS must be greater than 0 "
                f"(got {self.DB_STATEMENT_TIMEOUT_MS})"
            )
        if self.IMAGE_STORAGE not in SUPPORTED_IMAGE_STORAGES:
            raise RuntimeError(
                f"IMAGE_STORAGE inválido: {self.IMAGE_STORAGE!r} "
                f"(usar uno de {', '.join(SUPPORTED_IMAGE_STORAGES)})"
            )
        if self.ENVIRONMENT != "prod":
            return
        problems = []
        if self.SECRET_KEY == DEFAULT_DEV_SECRET_KEY:
            problems.append("SECRET_KEY is the dev default")
        if self.REFRESH_SECRET_KEY == DEFAULT_DEV_REFRESH_SECRET_KEY:
            problems.append("REFRESH_SECRET_KEY is the dev default")
        elif self.REFRESH_SECRET_KEY == self.SECRET_KEY:
            problems.append("REFRESH_SECRET_KEY must differ from SECRET_KEY")
        if not self.MP_WEBHOOK_SECRET:
            problems.append("MP_WEBHOOK_SECRET is missing")
        if not self.AFRELAY_URL:
            problems.append("AFRELAY_URL is missing")
        if not self.AFRELAY_JWT_SECRET:
            problems.append("AFRELAY_JWT_SECRET is missing")
        if not self.MEDIA_PUBLIC_BASE_URL.startswith("https://"):
            problems.append("MEDIA_PUBLIC_BASE_URL must be an https URL")
        if problems:
            raise RuntimeError("Unsafe production configuration: " + "; ".join(problems))



settings = Settings()


def validate_startup(current: Settings = settings) -> None:
    current.validate_for_startup()
