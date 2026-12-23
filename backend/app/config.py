from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    # Database
    database_url: str = "sqlite:///./ectlogger.db"
    
    # Backend Server
    backend_port: int = 8000  # Can be changed if port conflicts exist
    
    # Security
    secret_key: str
    # Unused. Sign-in tokens are always HS256 (auth.py::JWT_ALGORITHM).
    # Declared only because existing .env files carry ALGORITHM=HS256 and
    # Settings rejects unknown keys.
    algorithm: str = "HS256"
    # Unused. Session length is Admin > Security > Session Settings
    # (session_config.py). Still declared only because existing .env files
    # carry ACCESS_TOKEN_EXPIRE_MINUTES and Settings rejects unknown keys, so
    # removing it would stop those installs from starting.
    access_token_expire_minutes: int = 43200
    magic_link_expire_days: int = 30  # Magic link validity period
    
    # Logging
    log_level: str = "INFO"  # DEBUG, INFO, WARNING, ERROR
    log_file: Optional[str] = None  # Optional file path for Fail2Ban integration
    
    # Frontend
    frontend_url: str = "http://localhost:3000"
    
    # Deprecated and ignored (2026-11-17). Google, Microsoft and other OpenID
    # Connect sign-in are set up in Admin > Security instead
    # (routers/sign_in_providers.py). Kept only because pydantic-settings
    # refuses unknown .env keys (extra='forbid'), so deleting them would stop a
    # server whose .env still has them from starting. main.py logs a warning
    # when one is set.
    google_client_id: Optional[str] = None
    google_client_secret: Optional[str] = None
    microsoft_client_id: Optional[str] = None
    microsoft_client_secret: Optional[str] = None
    github_client_id: Optional[str] = None
    github_client_secret: Optional[str] = None

    # GitHub Issues (in-app feedback bridge). Separate from the OAuth login
    # credentials above -- this needs a personal/fine-grained access token
    # with issues:write on github_issues_repo. Unset disables the bridge;
    # feedback submission still emails admins either way.
    github_issues_token: Optional[str] = None
    github_issues_repo: str = "bradbrownjr/ectlogger"

    # Email
    # Master send switch. False makes every send a no-op that logs the intended
    # recipient and returns, so a non-production instance cannot mail real users
    # no matter what the SMTP settings below point at. See docs/DEVELOPMENT.md
    # "Enabling and disabling outbound email".
    email_enabled: bool = True
    # Optional recipient allowlist for a test instance that sends real mail:
    # comma-separated shell-style patterns (fnmatch, case-insensitive), e.g.
    # "bradbrownjr+*@gmail.com,bradbrownjr@gmail.com". Empty (the default)
    # allows every recipient, so production is unaffected. A recipient that
    # matches no pattern is suppressed exactly like EMAIL_ENABLED=false.
    email_recipient_allowlist: str = ""
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str
    smtp_password: str
    smtp_from_email: str
    smtp_from_name: str = "ECTLogger"
    
    # Application
    app_name: str = "ECTLogger"
    app_env: str = "development"
    
    # Backups (Admin > Backups holds the schedule and targets; these two are
    # deployment facts an admin session must not be able to change).
    # BACKUP_DIR: local folder for finished backups, default backend/backups.
    backup_dir: Optional[str] = None
    # BACKUP_SCHEDULER: what checks whether a scheduled backup is due.
    #   "cron"     - an external cron entry runs `scripts/backup.py run-if-due`
    #                (install.sh sets it up; keeps running if the web service is down)
    #   "internal" - the web service checks every few minutes (containers with no cron)
    #   "off"      - nothing does; for installs that back up their own volumes
    backup_scheduler: str = "cron"

    # TEAM_STORAGE_MB: the most one team may store in uploaded files (library,
    # training certificates, maintenance and sweep files, ownership documents).
    team_storage_mb: int = 500

    # GeoIP (app/geoip.py): the approximate location of an address in the
    # activity log and security alerts, from DB-IP's free City Lite file,
    # read locally so no address is ever sent anywhere. GEOIP_DB_PATH
    # defaults to backend/data/geoip/dbip-city-lite.mmdb. GEOIP_AUTO_DOWNLOAD
    # fetches it monthly; turn it off on a server that can't reach
    # download.db-ip.com and place the file by hand.
    geoip_db_path: Optional[str] = None
    geoip_auto_download: bool = True

    # Deployment (used by start.sh, not the app itself)
    skip_vite: bool = False  # Set to true when Caddy serves static files
    
    class Config:
        env_file = ".env"
        case_sensitive = False


settings = Settings()
