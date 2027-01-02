import os
from urllib.parse import urlparse, urlsplit

DEFAULT_DEV_SECRET_KEY = "super-secret-key-for-dev-only-12345"  # noqa: S105 - dev only, rejected at startup
DEFAULT_DEV_REFRESH_SECRET_KEY = "refresh-secret-key-for-dev-only-67890"  # noqa: S105 - dev only, rejected at startup
DEV_SECRET_KEY = DEFAULT_DEV_SECRET_KEY
# Postgres cancels any single statement that runs longer than this.
DEFAULT_DB_STATEMENT_TIMEOUT_MS = 15_000
# Local database used outside prod when DATABASE_URL is not set.
DEFAULT_DEV_DATABASE_URL = (
    "postgresql+asyncpg://postgres:password@localhost:5432/toscana_db"
)
# Shortest JWT signing secret accepted in prod (HS256 wants >= 256 bits).
MIN_SECRET_BYTES = 32
# Product image storage: local disk (US-IMG-01) or S3 compatible, Garage in prod (US-IMG-04).
IMAGE_STORAGE_LOCAL = "local"
IMAGE_STORAGE_S3 = "s3"
SUPPORTED_IMAGE_STORAGES = (IMAGE_STORAGE_LOCAL, IMAGE_STORAGE_S3)
# US-IMG-04: Garage always answers path-style; virtual-hosted needs DNS per bucket.
S3_ADDRESSING_STYLES = ("path", "virtual")
DEFAULT_S3_ADDRESSING_STYLE = "path"
S3_REQUIRED_SETTINGS = (
    "S3_ENDPOINT_URL",
    "S3_REGION",
    "S3_BUCKET",
    "S3_ACCESS_KEY_ID",
    "S3_SECRET_ACCESS_KEY",
)
DEFAULT_MEDIA_PUBLIC_BASE_URL = "http://localhost:8000/media"
# arca-processor (ARCA documents): standalone container on the host loopback.
DEFAULT_ARCA_PROCESSOR_URL = "http://127.0.0.1:8200/api"
# OCR over several files can take a while; this caps one proxied request.
DEFAULT_ARCA_PROCESSOR_TIMEOUT_SECONDS = 120.0

_GOOGLE_AUTO_CREATE_TRUE = {"1", "true", "yes", "on"}
_GOOGLE_AUTO_CREATE_FALSE = {"0", "false", "no", "off"}
# uvicorn trusts X-Forwarded-* from every peer with this value.
_FORWARDED_ALLOW_ANY = "*"
# A CORS origin that would let any site send credentialed requests.
CORS_WILDCARD = "*"
# Only browsers on TLS may call the API with the session in prod (security.md §19).
CORS_PROD_SCHEME = "https"
# What the frontend sends: the verbs of its services and the headers that
# lib/api.ts and ordersService.ts set. Anything else fails the preflight.
CORS_ALLOWED_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
CORS_ALLOWED_HEADERS = ["Content-Type", "Idempotency-Key"]
# lib/download.ts reads the file name of exports from this header.
CORS_EXPOSED_HEADERS = ["Content-Disposition"]
# Browsers cache a successful preflight for this long.
CORS_MAX_AGE_SECONDS = 600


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


def _parse_flag(value: "str | None") -> bool:
    """Read an on/off environment flag; anything unrecognised is off."""
    return _parse_google_auto_create(value) is True


def _is_short_secret(secret: str) -> bool:
    return len(secret.encode("utf-8")) < MIN_SECRET_BYTES


def _is_exact_https_origin(origin: str) -> bool:
    """True for ``https://host[:port]`` written exactly as a browser sends it."""
    try:
        parts = urlsplit(origin)
        port = parts.port
    except ValueError:
        return False
    if parts.scheme != CORS_PROD_SCHEME or not parts.hostname:
        return False
    expected = f"{CORS_PROD_SCHEME}://{parts.hostname}"
    if port is not None:
        expected += f":{port}"
    return origin == expected


def _cors_origin_problems(origins: "list[str]", environment: str) -> "list[str]":
    if CORS_WILDCARD in origins:
        return ["CORS_ORIGINS must not contain '*'"]
    if environment != "prod":
        return []
    if not origins:
        return ["CORS_ORIGINS is missing"]
    bad = [origin for origin in origins if not _is_exact_https_origin(origin)]
    if bad:
        return [
            "CORS_ORIGINS must be exact https://host[:port] origins "
            f"without path (got {', '.join(bad)})"
        ]
    return []


class Settings:
    PROJECT_NAME: str = "Toscana Pastry"
    # Fail-closed: without an explicit ENVIRONMENT=dev the API runs as prod.
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "prod").strip().lower()
    # False when ENVIRONMENT was not set and prod is only the default.
    ENVIRONMENT_IS_EXPLICIT: bool = "ENVIRONMENT" in os.environ
    # Raw value; outside prod an empty one falls back to the local database.
    DATABASE_URL: str = os.getenv("DATABASE_URL", "").strip()
    DB_ECHO: bool = _parse_flag(os.getenv("DB_ECHO"))
    FORWARDED_ALLOW_IPS: str = os.getenv("FORWARDED_ALLOW_IPS", "")
    SECRET_KEY: str = os.getenv("SECRET_KEY", DEFAULT_DEV_SECRET_KEY)
    REFRESH_SECRET_KEY: str = os.getenv(
        "REFRESH_SECRET_KEY", DEFAULT_DEV_REFRESH_SECRET_KEY
    )
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
        os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "15")
    )
    REFRESH_TOKEN_EXPIRE_DAYS: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))
    REFRESH_REUSE_GRACE_SECONDS: int = int(
        os.getenv("REFRESH_REUSE_GRACE_SECONDS", "30")
    )
    # RF-P1-23 (odd/tasks/login-email-password.md): lockout de cuenta por
    # fuerza bruta en /auth/login — fallos por email antes del bloqueo, y
    # duración del bloqueo en segundos. Env-overridable.
    LOGIN_MAX_FAILURES: int = int(os.getenv("LOGIN_MAX_FAILURES", "10"))
    LOGIN_LOCKOUT_SECONDS: int = int(os.getenv("LOGIN_LOCKOUT_SECONDS", "3600"))
    # Upper bound on lockout entries kept in memory (PR #172 review, point 2).
    LOGIN_LOCKOUT_MAX_ENTRIES: int = int(
        os.getenv("LOGIN_LOCKOUT_MAX_ENTRIES", "10000")
    )
    # Lifetime of the trusted-device cookie that exempts a browser where the
    # user already logged in from the per-email lockout (review, point 3).
    LOGIN_DEVICE_TRUST_DAYS: int = int(os.getenv("LOGIN_DEVICE_TRUST_DAYS", "90"))
    CORS_ORIGINS: "list[str]" = [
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
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "media")),
    )
    IMAGE_STORAGE: str = os.getenv("IMAGE_STORAGE", IMAGE_STORAGE_LOCAL).strip().lower()
    MEDIA_PUBLIC_BASE_URL: str = os.getenv(
        "MEDIA_PUBLIC_BASE_URL", DEFAULT_MEDIA_PUBLIC_BASE_URL
    ).strip()
    # S3 compatible image storage (IMAGE_STORAGE=s3; Garage in production).
    # The region has no default: it must match Garage's s3_region.
    S3_ENDPOINT_URL: str = os.getenv("S3_ENDPOINT_URL", "").strip()
    S3_REGION: str = os.getenv("S3_REGION", "").strip()
    S3_BUCKET: str = os.getenv("S3_BUCKET", "").strip()
    S3_ACCESS_KEY_ID: str = os.getenv("S3_ACCESS_KEY_ID", "").strip()
    S3_SECRET_ACCESS_KEY: str = os.getenv("S3_SECRET_ACCESS_KEY", "").strip()
    S3_ADDRESSING_STYLE: str = (
        os.getenv("S3_ADDRESSING_STYLE", DEFAULT_S3_ADDRESSING_STYLE).strip().lower()
    )
    # Server only: the browser reaches arca-processor through /api/v1/admin/arca.
    ARCA_PROCESSOR_URL: str = os.getenv(
        "ARCA_PROCESSOR_URL", DEFAULT_ARCA_PROCESSOR_URL
    ).strip()
    ARCA_API_TOKEN: str = os.getenv("ARCA_API_TOKEN", "").strip()
    ARCA_PROCESSOR_TIMEOUT_SECONDS: float = float(
        os.getenv(
            "ARCA_PROCESSOR_TIMEOUT_SECONDS",
            str(DEFAULT_ARCA_PROCESSOR_TIMEOUT_SECONDS),
        )
    )
    ARCA_SERVICE_URL: "str | None" = os.getenv("ARCA_SERVICE_URL") or None
    ARCA_SERVICE_TOKEN: "str | None" = os.getenv("ARCA_SERVICE_TOKEN") or None
    RESEND_API_KEY: str = os.getenv("RESEND_API_KEY", "").strip()
    RESEND_API_BASE: str = os.getenv(
        "RESEND_API_BASE", "https://api.resend.com"
    ).strip()
    EMAILS_FROM_EMAIL: str = os.getenv("EMAILS_FROM_EMAIL", "").strip()
    DB_STATEMENT_TIMEOUT_MS: int = int(
        os.getenv("DB_STATEMENT_TIMEOUT_MS", str(DEFAULT_DB_STATEMENT_TIMEOUT_MS))
    )
    # payment-expiry-sweep (odd/tasks/payment-expiry-sweep.md): periodic task
    # in the lifespan that expires portal orders with a pending MP payment
    # after 24 h. Off unless the flag is explicitly on (tests run off).
    PAYMENT_EXPIRY_SWEEP_ENABLED: bool = _parse_flag(
        os.getenv("PAYMENT_EXPIRY_SWEEP_ENABLED")
    )
    PAYMENT_EXPIRY_SWEEP_INTERVAL_SECONDS: int = int(
        os.getenv("PAYMENT_EXPIRY_SWEEP_INTERVAL_SECONDS", "300")
    )
    # US-MAIL-01 (ADR 0009): dispatcher of the order status emails, in the
    # lifespan. Off unless the flag is explicitly on (tests run off).
    ORDER_EMAILS_ENABLED: bool = _parse_flag(os.getenv("ORDER_EMAILS_ENABLED"))
    ORDER_EMAILS_INTERVAL_SECONDS: int = int(
        os.getenv("ORDER_EMAILS_INTERVAL_SECONDS", "60")
    )

    @property
    def database_url(self) -> str:
        return self.DATABASE_URL or DEFAULT_DEV_DATABASE_URL

    @property
    def google_auto_create(self) -> bool:
        if self.GOOGLE_AUTO_CREATE is not None:
            return self.GOOGLE_AUTO_CREATE
        return self.ENVIRONMENT != "prod"

    def _validate_s3(self) -> None:
        """Fail closed in any environment: a half-set S3 config loses uploads."""
        problems = [
            f"{name} is missing"
            for name in S3_REQUIRED_SETTINGS
            if not getattr(self, name)
        ]
        endpoint = urlparse(self.S3_ENDPOINT_URL)
        if self.S3_ENDPOINT_URL and (
            endpoint.scheme not in ("http", "https") or not endpoint.netloc
        ):
            problems.append("S3_ENDPOINT_URL must be an http(s) URL")
        if self.S3_ADDRESSING_STYLE not in S3_ADDRESSING_STYLES:
            problems.append(
                f"S3_ADDRESSING_STYLE must be one of {', '.join(S3_ADDRESSING_STYLES)}"
            )
        if problems:
            raise RuntimeError(
                "Invalid S3 image storage configuration: " + "; ".join(problems)
            )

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
        if self.ARCA_PROCESSOR_TIMEOUT_SECONDS <= 0:
            raise RuntimeError(
                "ARCA_PROCESSOR_TIMEOUT_SECONDS must be greater than 0 "
                f"(got {self.ARCA_PROCESSOR_TIMEOUT_SECONDS})"
            )
        arca_url = urlparse(self.ARCA_PROCESSOR_URL)
        if arca_url.scheme not in ("http", "https") or not arca_url.netloc:
            raise RuntimeError("ARCA_PROCESSOR_URL must be an http(s) URL")
        if self.IMAGE_STORAGE not in SUPPORTED_IMAGE_STORAGES:
            raise RuntimeError(
                f"IMAGE_STORAGE inválido: {self.IMAGE_STORAGE!r} "
                f"(usar uno de {', '.join(SUPPORTED_IMAGE_STORAGES)})"
            )
        if self.IMAGE_STORAGE == IMAGE_STORAGE_S3:
            self._validate_s3()
        problems = _cors_origin_problems(self.CORS_ORIGINS, self.ENVIRONMENT)
        if self.ENVIRONMENT != "prod":
            if problems:
                raise RuntimeError("Unsafe configuration: " + "; ".join(problems))
            return
        if self.SECRET_KEY == DEFAULT_DEV_SECRET_KEY:
            problems.append("SECRET_KEY is the dev default")
        elif _is_short_secret(self.SECRET_KEY):
            problems.append(f"SECRET_KEY must be at least {MIN_SECRET_BYTES} bytes")
        if self.REFRESH_SECRET_KEY == DEFAULT_DEV_REFRESH_SECRET_KEY:
            problems.append("REFRESH_SECRET_KEY is the dev default")
        elif self.REFRESH_SECRET_KEY == self.SECRET_KEY:
            problems.append("REFRESH_SECRET_KEY must differ from SECRET_KEY")
        elif _is_short_secret(self.REFRESH_SECRET_KEY):
            problems.append(
                f"REFRESH_SECRET_KEY must be at least {MIN_SECRET_BYTES} bytes"
            )
        if not self.DATABASE_URL:
            problems.append("DATABASE_URL is missing")
        forwarded = [ip.strip() for ip in self.FORWARDED_ALLOW_IPS.split(",")]
        if _FORWARDED_ALLOW_ANY in forwarded:
            problems.append("FORWARDED_ALLOW_IPS must not be '*'")
        if not self.MP_WEBHOOK_SECRET:
            problems.append("MP_WEBHOOK_SECRET is missing")
        if not self.ARCA_SERVICE_URL:
            problems.append("ARCA_SERVICE_URL is missing")
        if not self.ARCA_SERVICE_TOKEN:
            problems.append("ARCA_SERVICE_TOKEN is missing")
        if not self.MEDIA_PUBLIC_BASE_URL.startswith("https://"):
            problems.append("MEDIA_PUBLIC_BASE_URL must be an https URL")
        if problems:
            message = "Unsafe production configuration: " + "; ".join(problems)
            if not self.ENVIRONMENT_IS_EXPLICIT:
                message += (
                    ". ENVIRONMENT is not set, so the API runs as prod; for local"
                    " development set ENVIRONMENT=dev (backend/dev.sh does it)"
                )
            raise RuntimeError(message)


settings = Settings()


def validate_startup(current: Settings = settings) -> None:
    current.validate_for_startup()
