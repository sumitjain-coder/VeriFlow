"""
SETTINGS
---------
Every tunable value lives here, read from environment variables (.env).
Code elsewhere reads them as `settings.NAME` at the moment it needs them,
so there is one place to look when you want to change a limit.

APP_ENV decides how strict the server is:
  development  (default)  friendly for your own machine
  production              HTTPS enforced, secure cookies, required secrets
"""

import os
from dotenv import load_dotenv

load_dotenv()


def _bool(name, default):
    value = os.getenv(name)
    return default if value is None else value.strip().lower() in ("1", "true", "yes", "on")


def _int(name, default):
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
IS_PRODUCTION = APP_ENV == "production"

SECRET_KEY = os.getenv("SECRET_KEY")        # signs login cookies; REQUIRED in production
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

# Behind a hosting platform's proxy, the real client address and "https"
# arrive in X-Forwarded-* headers. Only trust them when we know a proxy is there.
TRUST_PROXY = _bool("TRUST_PROXY", IS_PRODUCTION)
TRUSTED_PROXY_HOPS = int(os.getenv("TRUSTED_PROXY_HOPS", "1"))
FORCE_HTTPS = _bool("FORCE_HTTPS", IS_PRODUCTION)

# --- Review limits (protect your free AI quota) ---
MAX_REVIEWS_PER_DAY = _int("MAX_REVIEWS_PER_DAY", 30)                  # all repos together; 0 = no limit
MAX_REVIEWS_PER_REPO_PER_DAY = _int("MAX_REVIEWS_PER_REPO_PER_DAY", 15)  # per repository; 0 = no limit

# Reviews one repository may have WAITING at once, so a burst can't fill the queue. 0 = no limit
MAX_QUEUED_JOBS_PER_REPO = _int("MAX_QUEUED_JOBS_PER_REPO", 5)

# --- Who may use the review service (the GitHub App is public) ---
# Comma-separated GitHub users/organisations whose repositories get reviewed. Empty = nobody; * = everyone.
ALLOWED_INSTALL_OWNERS = {name.strip().lower() for name in os.getenv("ALLOWED_INSTALL_OWNERS", "").split(",") if name.strip()}


def owner_allowed(owner):
    return "*" in ALLOWED_INSTALL_OWNERS or (owner or "").lower() in ALLOWED_INSTALL_OWNERS


# --- Pull requests that aren't reviewed automatically ---
SKIP_DRAFT_PRS = _bool("SKIP_DRAFT_PRS", True)
SKIP_BOT_PRS = _bool("SKIP_BOT_PRS", True)                      # dependency bots and the like
SKIP_LABEL = os.getenv("SKIP_LABEL", "skip-review").strip()     # empty = no skip label


# --- Database connections (per server process; the most it opens is the two added together) ---
# Keep the total at least GUNICORN_THREADS + 1 (the review worker), and within your database plan's limit.
DB_POOL_SIZE = _int("DB_POOL_SIZE", 5)          # kept open
DB_MAX_OVERFLOW = _int("DB_MAX_OVERFLOW", 5)    # extra ones opened when busy

# --- Background job queue ---
JOB_STALE_MINUTES = _int("JOB_STALE_MINUTES", 10)   # a 'running' job older than this is presumed dead
JOB_MAX_ATTEMPTS = _int("JOB_MAX_ATTEMPTS", 3)      # a job that keeps getting interrupted is abandoned
SINGLE_INSTANCE = _bool("SINGLE_INSTANCE", True)    # exactly one server process? then restarts recover jobs instantly
WORKER_POLL_SECONDS = _int("WORKER_POLL_SECONDS", 2)

# --- Repository lifecycle (Phase 8b) ---
REVIEW_RETENTION_DAYS = _int("REVIEW_RETENTION_DAYS", 0)   # delete older reviews (keeping each PR's newest); 0 = keep everything
SYNC_MAX_PR_LOOKUPS = _int("SYNC_MAX_PR_LOOKUPS", 40)       # PR states looked up per 'Check GitHub connections' click

# Where the landing page's "Install on GitHub" button points (your GitHub App's install page). Empty = button hidden.
GITHUB_APP_INSTALL_URL = os.getenv("GITHUB_APP_INSTALL_URL", "")

# --- Gemini ---
GEMINI_TIMEOUT_SECONDS = _int("GEMINI_TIMEOUT_SECONDS", 60)   # one request; a hard deadline wraps it

# --- Accounts and login ---
GITHUB_ACCESS_MINUTES = _int("GITHUB_ACCESS_MINUTES", 60)   # then sign in again, refreshing repo access
SESSION_HOURS = _int("SESSION_HOURS", 12)
MIN_PASSWORD_LENGTH = _int("MIN_PASSWORD_LENGTH", 10)
LOGIN_MAX_FAILURES = _int("LOGIN_MAX_FAILURES", 5)         # per username, inside the window below
LOGIN_MAX_FAILURES_PER_IP = _int("LOGIN_MAX_FAILURES_PER_IP", 20)
LOGIN_WINDOW_MINUTES = _int("LOGIN_WINDOW_MINUTES", 10)