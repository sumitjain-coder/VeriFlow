# VeriFlow

AI code review for GitHub pull requests, written for beginner programmers. VeriFlow explains each change in plain English, comments on the lines that need attention, and shows where the changed code is used elsewhere.

**Live app: https://veriflow-f2gc.onrender.com**

Anyone can view it and sign in with GitHub. Automatic reviews run only for repository owners on the server's allowlist.

![VeriFlow landing page](docs/screenshots/landing.png)

## Screenshots

These show the built-in sample data.

| Overview | Review detail |
|---|---|
| ![Overview dashboard](docs/screenshots/overview.png) | ![Review detail page](docs/screenshots/review.png) |

## Features

- **Automatic reviews** on pull requests: summary, impact, and findings with severity, reason and suggested fix, posted as inline comments where possible.
- **Context and impact analysis:** reads surrounding code within size budgets and searches the repository for uses of changed functions and classes (Python, JavaScript and TypeScript definitions; name-based matching).
- **Dashboard:** overview, repositories, pull requests, review history and re-runs.
- **Sign in with GitHub:** people see only repositories that both they and the App can access. Re-running needs write access.
- **Durable queue** stored in the database, with crash recovery and daily limits.
- **Admin tools:** users, Operations page (queue, usage, retry), repository sync and permanent delete.

## Stack

Python 3.15, Flask, SQLAlchemy with Alembic migrations, MySQL (TiDB Cloud in production), Jinja with plain CSS and JavaScript, Gemini API, gunicorn.

## Architecture

```mermaid
flowchart LR
    dev([Developer]) -->|opens or updates a PR| gh[GitHub]
    user([Signed-in user]) -->|dashboard| web
    gh -->|signed webhook| web
    subgraph host[One gunicorn process]
        web[Flask app]
        worker[Background worker thread]
    end
    web -->|queue jobs, read reviews| db[(MySQL / TiDB)]
    worker <-->|claim jobs, save reviews| db
    worker <-->|fetch code, post review| gh
    worker <-->|prompt, JSON findings| ai[Gemini API]
    web <-->|OAuth sign-in| gh
    monitor[Uptime monitor] -->|GET /health| web
```

### Pull request lifecycle

Dashboard re-runs enter at the queue. They skip the webhook checks and do not post to GitHub.

```mermaid
sequenceDiagram
    participant G as GitHub
    participant W as Flask webhook
    participant D as Database
    participant K as Worker
    participant A as Gemini
    G->>W: pull_request event
    W->>W: verify signature (401 if bad)
    W->>W: closed or reopened only updates the PR state
    W->>W: check owner allowlist
    W->>W: apply skip rules (draft, bot, label)
    W->>D: enqueue job (merge duplicates, enforce queue cap)
    W-->>G: respond without waiting for the review
    K->>D: claim oldest queued job
    K->>K: check allowlist again, then daily limits
    alt daily limit reached
        K->>D: mark job skipped
        K->>G: note on the PR (webhook jobs only)
    else within limits
        K->>G: fetch changed files and file contents
        K->>K: build context within size budgets
        opt changed code can be analysed
            K->>G: download repository snapshot
            K->>K: impact analysis
        end
        K->>A: diff, context and impact
        A-->>K: JSON findings
        alt findings map to diff lines
            K->>G: review with inline comments
            opt GitHub cannot resolve a position
                K->>G: resend with findings in the summary
            end
        else no inline comments
            K->>G: summary comment
        end
        K->>D: save review
        K->>D: mark job done
    end
```

## Local setup

You need Python 3.15, MySQL, a GitHub App, a Gemini API key and a tunnel such as ngrok.

### 1. Install

```bash
git clone https://github.com/sumitjain-coder/VeriFlow.git
cd VeriFlow
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp env.example .env
```

### 2. Create the database

```sql
CREATE DATABASE code_review_platform CHARACTER SET utf8mb4;
```

Tables are created and migrated when the app starts.

### 3. Create a GitHub App

| Setting | Value |
|---|---|
| Webhook URL | `https://<your-url>/webhook`, with a secret |
| Callback URL | `https://<your-url>/auth/github/callback` |
| Setup URL | `https://<your-url>/github/setup` |
| Repository permissions | Pull requests: read and write. Contents: read |
| Events | Pull request, Repository |

Generate a private key and a client secret. Use a separate App for local development and production, because each App has one webhook URL.

### 4. Fill in `.env`

| Variable | Purpose |
|---|---|
| `GEMINI_API_KEY` | Gemini access |
| `GITHUB_APP_ID` | App ID |
| `GITHUB_PRIVATE_KEY_PATH` or `GITHUB_PRIVATE_KEY` | Key file, or the key text (takes priority) |
| `GITHUB_WEBHOOK_SECRET` | Must match the App |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | GitHub sign-in |
| `DATABASE_URL` | `mysql+pymysql://user:password@host/database` |
| `ALLOWED_INSTALL_OWNERS` | Comma-separated owners to review. **Empty means nobody**, `*` means everyone |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | Creates the first admin on first start (password of 10+ characters) |
| `SECRET_KEY` | Signs sessions. Required in production, 32+ characters |

### 5. Run

```bash
python app.py          # http://127.0.0.1:5001
ngrok http 5001        # in a second terminal
```

Put the ngrok URL in your development App, install the App on a test repository and open a pull request.

## Optional settings

| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` | `development` | `production` enforces HTTPS, secure cookies and `SECRET_KEY` |
| `LOG_LEVEL` | `INFO` | Log detail |
| `PORT` | 5001 (`python app.py`), 8000 (gunicorn) | Listening port |
| `TRUST_PROXY`, `FORCE_HTTPS` | on in production | Proxy headers and HTTPS redirect |
| `TRUSTED_PROXY_HOPS` | 1 | Proxies in front of the app (3 on Render, measured) |
| `MAX_REVIEWS_PER_DAY` | 30 | All repositories, resets 00:00 UTC (0 = no limit) |
| `MAX_REVIEWS_PER_REPO_PER_DAY` | 15 | Per repository (0 = no limit) |
| `MAX_QUEUED_JOBS_PER_REPO` | 5 | Waiting reviews per repository (0 = no limit) |
| `SKIP_DRAFT_PRS`, `SKIP_BOT_PRS` | true | Skip automatic reviews |
| `SKIP_LABEL` | `skip-review` | Label that holds a review back |
| `GEMINI_TIMEOUT_SECONDS` | 60 | Timeout for one request |
| `SINGLE_INSTANCE` | true | Recover all running jobs at boot. Set false if processes can overlap |
| `JOB_STALE_MINUTES`, `JOB_MAX_ATTEMPTS` | 10, 3 | Recovery of interrupted jobs |
| `WORKER_POLL_SECONDS` | 2 | How often the queue is checked |
| `WEB_CONCURRENCY`, `GUNICORN_THREADS` | 1, 8 | gunicorn processes and threads |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` | 5, 5 | Database connections per process |
| `GITHUB_APP_INSTALL_URL` | empty | Shows the install button |
| `SESSION_HOURS`, `GITHUB_ACCESS_MINUTES` | 12, 60 | Session length and GitHub access refresh |
| `MIN_PASSWORD_LENGTH` | 10 | Local passwords |
| `LOGIN_MAX_FAILURES`, `LOGIN_MAX_FAILURES_PER_IP`, `LOGIN_WINDOW_MINUTES` | 5, 20, 10 | Login throttling |
| `REVIEW_RETENTION_DAYS` | 0 (keep all) | Delete old reviews, keeping each PR's newest |
| `SYNC_MAX_PR_LOOKUPS` | 40 | PR states refreshed per sync |

## Deployment

VeriFlow runs on a Render web service with TiDB Cloud Starter.

- Build: `pip install -r requirements.txt`
- Start: `gunicorn -c gunicorn.conf.py app:app`
- Set `APP_ENV=production` and the variables above as host environment variables. Use `GITHUB_PRIVATE_KEY` for the key.
- For TiDB, add `?ssl_ca=/etc/ssl/certs/ca-certificates.crt&ssl_verify_cert=true&ssl_verify_identity=true` to `DATABASE_URL`.
- Monitor `/health` with a keyword check for `running`: it returns 200 even if the worker has stopped.

See [RUNBOOK.md](RUNBOOK.md) for troubleshooting, backup and rollback.

## Tests

```bash
python -m unittest discover -s tests -t . -v
```

Tests use an in-memory database. CI also checks migrations on MySQL, runs `pip-audit` and scans for secrets with Gitleaks. Manual scenarios are in [tests/TEST_PLAN.md](tests/TEST_PLAN.md).

Sample data for a demonstration: `flask --app app demo seed` (remove it with `demo clear`).

## Security

- Webhooks are accepted only with a valid HMAC-SHA256 signature.
- Local passwords are stored as salted hashes, and failed logins are throttled.
- Forms and API calls are protected against CSRF. Session cookies are HttpOnly, SameSite=Lax, and Secure in production.
- GitHub sign-in uses a single-use `state`, and the user token is not stored.
- A Content-Security-Policy and other security headers are set on responses.
- Secrets come from environment variables. CI scans the history with Gitleaks.

## Privacy and limits

- Diffs, surrounding code and usage snippets are sent to the Gemini API. Do not connect code you are not allowed to share. See the `/privacy` page.
- AI reviews can be wrong or miss problems. Treat them as advice.
- Lock files, minified, binary and vendored files are skipped, and large changes are only partly read. The review states what was covered.

## License

[MIT](LICENSE) © 2027 Sumit Jain. The bundled Geist fonts have their own [SIL Open Font License](static/fonts/Geist-OFL-LICENSE.txt).

See also the [changelog](CHANGELOG.md) and [roadmap](roadmap.md).
