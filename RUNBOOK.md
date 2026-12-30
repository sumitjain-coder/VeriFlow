# VeriFlow runbook

## First checks
1. Open `/health`. `"status":"ok","worker":"running"` is healthy.
2. Sign in as admin and open **Operations**: queue, today's usage, failed reviews.
3. Read the host's logs (locally: the terminal). Every setting change needs a restart.

## Monitoring (set up in Phase 12)
- Point an uptime monitor at `/health` every 5 minutes. Use a **keyword** check for `running`:
  the page still returns 200 when the review worker is stopped. A 503 means the database is unreachable.
- Send alerts to an email you read.

## Common problems
| Symptom or log line | What to do |
|---|---|
| Worker `stopped` | Restart. Interrupted reviews are queued again. |
| `review ignored: owner=... is not in ALLOWED_INSTALL_OWNERS` | Add the owner to the setting, restart, redeliver. |
| `review dropped: queue full` | Wait for the queue to drain, then redeliver. |
| Daily limit reached | Resets at 00:00 UTC (05:30 IST). Raise `MAX_REVIEWS_PER_DAY` only if Gemini's quota allows. |
| `429` / `resource_exhausted` | Gemini's own quota. Check AI Studio, wait, then **Retry** in Operations. |
| "Model not found" | Update `MODEL_NAME` in `ai_reviewer.py`, test, deploy. |
| `worker loop error` repeating | Check the database is up and within its connection limit. |
| No webhooks arriving | In the GitHub App's **Advanced** page, check recent deliveries and the webhook URL. |

**Redeliver:** GitHub App settings → Advanced → pick the delivery → Redeliver. GitHub does not retry failed deliveries by itself.

## Restart
Use the host's restart button. Locally: stop with Ctrl+C and start again.

## Rotate a secret
Create the new value, set it on the host, restart, test, then revoke the old one.

| Secret | Where | Note |
|---|---|---|
| `GEMINI_API_KEY` | Google AI Studio | |
| `GITHUB_PRIVATE_KEY` | GitHub App → Private keys | Delete the old key after testing. |
| `GITHUB_CLIENT_SECRET` | GitHub App → Client secrets | |
| `GITHUB_WEBHOOK_SECRET` | GitHub App and host | Deliveries fail while they differ: redeliver them. |
| `SECRET_KEY` | Any long random string | Signs everyone out. |
| Database password | Database host (`DATABASE_URL`) | |
| Admin password | **Account** page | `ADMIN_PASSWORD` only creates the first admin. |

If a secret leaks, rotate it at once. Deleting it from Git does not remove it from history.

## Backup and restore
    mysqldump -h HOST -u USER -p --single-transaction DATABASE > veriflow-$(date +%F).sql
    mysql -h HOST -u USER -p DATABASE < veriflow-YYYY-MM-DD.sql
Back up before every deploy that has a migration. Test a restore into an empty database. Keep backups out of Git.

## Roll back a bad deploy
`git revert` the commit and deploy again. If a migration changed the database, restore the backup too.

## Data deletion request
1. Confirm the request really comes from that account's owner.
2. Have them uninstall the app, then click **Check GitHub connections**.
3. Permanently delete their repositories under "No longer connected".
4. **Disable** on the Users page does not erase the account. To erase it, back up, then run:

       DELETE FROM user_repo_access WHERE user_id = (SELECT id FROM users WHERE github_login = 'NAME');
       DELETE FROM login_attempts WHERE username = (SELECT username FROM users WHERE github_login = 'NAME');
       DELETE FROM users WHERE github_login = 'NAME';

Older backups and server logs may still hold their data until you delete them.