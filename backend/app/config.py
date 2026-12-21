from typing import Literal

from cryptography.fernet import Fernet
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnv = Literal["local", "production"]

# Placeholder secrets shipped in the .env.example files. Booting production with
# any of these (or a too-short JWT secret) means tokens are trivially forgeable,
# so we fail closed at startup rather than silently run insecure.
_PLACEHOLDER_SECRETS = frozenset(
    {
        "",
        "replace-with-32-byte-random-secret-string-here",
        "replace-with-fernet-key-from-Fernet.generate_key",
        "change-me",
        "changeme",
        "secret",
        "test-secret-key",
    }
)
_MIN_JWT_SECRET_LEN = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_ENV: AppEnv = "local"
    DATABASE_URL: str
    REDIS_URL: str
    ADMIN_EMAIL: str
    ADMIN_PASSWORD: str
    ADMIN_FULL_NAME: str = "Root Admin"
    # Separate "prod" admin for the read-only "Pemantau" role (scope="prod").
    # Optional: if unset, the seed migration adds the scope column but skips
    # creating the prod admin (no insecure default account).
    PROD_ADMIN_EMAIL: str | None = None
    PROD_ADMIN_PASSWORD: str | None = None
    PROD_ADMIN_FULL_NAME: str = "Prod Admin"
    JWT_SECRET: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_TTL_MINUTES: int = 1440
    CRED_ENCRYPTION_KEY: str
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]
    # Number of trusted reverse proxies in front of the app. The client IP for
    # rate-limiting is read as the Nth-from-last X-Forwarded-For entry (each
    # trusted proxy appends exactly one). 0 = ignore XFF and use the socket peer
    # (set this when uvicorn is directly exposed). Default 1 = one nginx hop.
    # Reading from the right makes the value un-spoofable: a client can prepend
    # arbitrary XFF entries but cannot push past the entries the proxies append.
    TRUSTED_PROXY_COUNT: int = 1
    # Backend (API) log level, app/core/logging_config.py. Celery sets its own.
    LOG_LEVEL: str = "INFO"
    LOGIN_RATE_LIMIT_MAX: int = 5
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = 60
    SCRAPERS_ROOT: str | None = None
    SCRAPER_SESSIONS_ROOT: str | None = None

    OPENAI_API_KEY: str | None = None
    LLM_MODEL: str = "gpt-4o"
    LLM_BASE_URL: str = "https://api.openai.com/v1"
    LLM_PROVIDER: str = "openai"
    # Cross-date match window (days). ASIK upsert at date D looks for an
    # EPUS sibling within ±MATCH_WINDOW_DAYS for the same (puskesmas, nik).
    # Set to 0 to disable cross-date matching.
    MATCH_WINDOW_DAYS: int = 7
    # SIMPUS (SIDAK-BE) pull — app/tasks/simpus.py. The daily beat re-pulls the
    # last SIMPUS_PULL_DAYS days (incl. today) so late edits / un-flagged CKG
    # visits are picked up. SIMPUS_CA_BUNDLE: optional CA file for a SIMPUS host
    # with a private CA (e.g. the local valet cert); never disable TLS checks.
    SIMPUS_PULL_DAYS: int = 7
    SIMPUS_CA_BUNDLE: str | None = None
    SIMPUS_TIMEOUT_S: float = 60.0
    # ONE service credential for every puskesmas (SIDAK-BE ckg_pull_users.php):
    # full API base incl. path prefix (e.g. https://sidak.test/api), username,
    # token. The pull is disabled while any of the three is unset. Which
    # puskesmas is pulled = puskesmas.simpus_puskesmas_id (sent as id_puskesmas).
    SIMPUS_API_URL: str | None = None
    SIMPUS_PULL_USERNAME: str | None = None
    SIMPUS_PULL_TOKEN: str | None = None
    # SIMPUS -> CKG Bot SSO (POST /auth/simpus-sso). SIDAK-BE mints an RS256
    # launch token; this is the PEM public key that verifies it. None or an
    # unreadable file disables the endpoint (503) without affecting startup.
    SIMPUS_SSO_PUBLIC_KEY_FILE: str | None = None
    SIMPUS_SSO_ISSUER: str = "simpus"
    SIMPUS_SSO_AUDIENCE: str = "ckg-bot"
    # Session length of a puskesmas user token minted by the SSO endpoint.
    USER_SESSION_TTL_MINUTES: int = 480
    # How many ASIK sync browsers a cron sync batch runs at once, all sharing
    # ONE ASIK login (ASIK invalidates on a second login, not on concurrent
    # requests — verified live). Almost all of a sync is idle waiting, so this
    # scales close to linearly.
    #
    # Ramp it deliberately: prod is 4 vCPU / 7.9 GB with the celery worker
    # already at ~2.6 GB and >100% CPU during a backfill, and each extra
    # Chromium costs roughly 400-600 MB. 2 is the conservative default; go to
    # 3-4 only while watching `free -m`, CPU, and the sync_jobs failure rate
    # (rising `validation_error` means the box is too loaded, not that ASIK
    # is rate-limiting). 1 restores the old strictly-sequential behaviour.
    ASIK_SYNC_CONCURRENCY: int = 2

    # ASIK is ONE national app (Kemenkes) — the same host for every puskesmas;
    # a puskesmas is told apart by its ASIK account, not its domain. The
    # per-row `puskesmas.asik_url` column is no longer read (kept, unused).
    # Change this only if Kemenkes moves ASIK.
    ASIK_HOST: str = "sehatindonesiaku.kemkes.go.id"

    # ASIK login captcha. "local" (default): the SVM from captcha-solver/,
    # ddddocr when that file is unusable — no LLM, no network. "llm": the
    # captcha-flagged / active llm_config (the old path), kept as an escape
    # hatch if ASIK changes its captcha style. The SVM file is NOT in git: it is
    # copied to the server and mounted (docker-compose.yml, celery_worker).
    ASIK_CAPTCHA_SOLVER: Literal["local", "llm"] = "local"
    # Default: <repo>/captcha-solver/models/model_1000.pkl (in the image:
    # /app/captcha-solver/models/model_1000.pkl, the compose mount point).
    ASIK_CAPTCHA_MODEL_PATH: str | None = None

    # Patient merge. False (default): fully deterministic — no llm_config needed;
    # implausible source values are caught by app/services/plausibility.py.
    # True: the old path — the active llm_config also judges both-filled fields
    # (the numeric bounds still apply on top).
    MERGE_USE_LLM: bool = False

    # Wall-clock ceiling on ONE scraper/sync subprocess.
    #
    # Both task loops wait on `while proc.poll() is None` and only break on the
    # Redis cancel flag, so a Playwright subprocess that hangs (a tab that never
    # opens, a page that never settles) holds its Celery slot FOREVER. Observed
    # 2026-07-29: an ASIK scrape stuck 14.5 h and sync subprocesses stuck 25 h,
    # with concurrency=4 that was 3 of 4 slots dead and no error anywhere.
    #
    # These are backstops, not budgets — set them far above the real p99 so they
    # only ever fire on a genuine hang. One sync patient is ~94 s typical; a
    # whole-puskesmas ASIK_SEKOLAH scrape legitimately runs for hours.
    SYNC_SUBPROCESS_TIMEOUT_SECONDS: int = 1800  # 30 min per patient
    SCRAPE_SUBPROCESS_TIMEOUT_SECONDS: int = 21600  # 6 h per scrape job

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def simpus_pull_configured(self) -> bool:
        """True iff the SIMPUS pull service credential is fully set."""
        return bool(
            (self.SIMPUS_API_URL or "").strip()
            and (self.SIMPUS_PULL_USERNAME or "").strip()
            and (self.SIMPUS_PULL_TOKEN or "").strip()
        )

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> "Settings":
        """Fail closed if production is configured with placeholder/weak secrets.

        Only enforced when APP_ENV=production so local dev and tests are
        unaffected. A forgeable JWT secret is a full auth bypass; an invalid
        Fernet key means stored credentials can't be decrypted at all.
        """
        if not self.is_production:
            return self
        if (
            self.JWT_SECRET in _PLACEHOLDER_SECRETS
            or len(self.JWT_SECRET) < _MIN_JWT_SECRET_LEN
        ):
            raise ValueError(
                "JWT_SECRET must be a strong random value of at least "
                f"{_MIN_JWT_SECRET_LEN} characters in production "
                "(generate: python -c \"import secrets; print(secrets.token_urlsafe(48))\")"
            )
        if self.CRED_ENCRYPTION_KEY in _PLACEHOLDER_SECRETS:
            raise ValueError("CRED_ENCRYPTION_KEY must be set to a real Fernet key in production")
        try:
            Fernet(self.CRED_ENCRYPTION_KEY.encode("utf-8"))
        except Exception as exc:  # noqa: BLE001 - surface any malformed-key error
            raise ValueError(
                "CRED_ENCRYPTION_KEY must be a valid Fernet key in production "
                "(generate: python -c \"from cryptography.fernet import Fernet; "
                "print(Fernet.generate_key().decode())\")"
            ) from exc
        return self


settings = Settings()
