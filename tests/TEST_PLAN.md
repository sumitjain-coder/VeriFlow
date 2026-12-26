# VeriFlow test plan (Phases 7a + 7b)

Use a **new, empty GitHub repo** (e.g. `veriflow-test-shop`) and the files in `test-repo-seed/`.

## Setup (once)

1. Create the repo on GitHub. Copy the contents of `test-repo-seed/` into it (not this file), commit to `main`, push.
2. GitHub → your App → **Install App** → Configure → add the new repo to "Only select repositories".
3. In `.env`: keep `APP_ENV=development`, set `ADMIN_PASSWORD` (your old `DASHBOARD_PASSWORD` value also works), and run `pip install -r requirements.txt`.
4. Start Flask (`python app.py`, port 5001) and ngrok (`ngrok http 5001`). The webhook URL is unchanged.
5. On first start the log should show `database updated: added column ...` and `first admin account created: admin`. The new tables (users, review_jobs, login_attempts) are created silently.
6. Open `http://127.0.0.1:5001`. You'll see a **login page** now (no more browser popup). Sign in as `admin` with your `ADMIN_PASSWORD`.

For each scenario: `git checkout main && git checkout -b <branch>`, make the edit, `git commit -am "<branch>"`, `git push -u origin <branch>`, open a PR. Reviews take roughly 10-60 seconds.
To repeat a scenario without a new commit: GitHub App → Advanced → Recent Deliveries → Redeliver.

## What is reliable and what isn't

The **"What else this change could affect"** and **"Review scope"** sections are computed by code, not by the AI, so they must match the expectations below exactly.
The AI's wording and findings can vary between runs, so judge those by whether they are sensible and use the evidence given.

## Scenarios

| # | Branch | Edit | Expect (dashboard + GitHub comment) |
|---|---|---|---|
| A | `swap-args` | `pricing.py`: `apply_discount(price, 15)` → `apply_discount(15, price)` | 7a: AI flags the swapped arguments on that line (it can see the definition above). Impact: `bulk_price` changed, not used anywhere else. |
| B | `signature` | `pricing.py`: `def apply_discount(price, percent):` → `def apply_discount(price, percent, min_price):` | Impact: `apply_discount` **parameters changed** (`price,percent` → `price,percent,min_price`), **8 uses** in `cart.py`, `orders.py`, `test_pricing.py`, `pricing.py`. GitHub comment shows a ⚠️ line. AI should warn that callers now break. |
| C | `rename` | `pricing.py` only: `calculate_tax` → `compute_tax` | Impact: `calculate_tax` **removed or renamed**, **2 uses** (`cart.py`). `compute_tax` is not listed (new). |
| D | `rename-complete` | Rename in `pricing.py` **and** every use in `cart.py` | `calculate_tax` removed, **not used anywhere else**; `checkout_total` changed. |
| E | `rename-half` | Rename in `pricing.py`, and only the **import line** in `cart.py` | `calculate_tax` removed, **1 use left** (the forgotten call in `cart.py`). |
| F | `unused` | `pricing.py`: change the string in `unused_helper` | `unused_helper` changed, **not used anywhere else**. |
| G | `js-signature` | `script.js`: `validateLogin(username, password)` → `validateLogin(username, password, remember)` | **Parameters changed**, **1 use** in `index.html` (the `onclick`). |
| H | `js-method` | `script.js`: change the body of `addItem` | `addItem` changed, **1 use** in `index.html`. |
| I | `big-file` | `big_module.py`: change `return x + 100` inside `func_100` | Review scope says `big_module.py` was read as **lines around the changes** (open the scope list). Impact: `func_100` changed, not used elsewhere. |
| J | `lock-only` | `package-lock.json`: change a version | **No comment** on the PR. Flask log: `job=N failed: No reviewable text changes found (only lock files...)`. |
| K | `lock-plus-code` | A small change in `orders.py` **and** a change in `package-lock.json` | GitHub comment has a **Review scope** section listing `package-lock.json` as "lock file". Dashboard scope line says `1 not reviewed`. |
| L | `docs-only` | `README.md`: edit a sentence | Normal review. **No** impact section (no code analysed). |
| M | `delete-fn` | Delete the whole `calculate_tax` function from `pricing.py` | `calculate_tax` removed or renamed, **2 uses**. |
| N | `new-fn` | Add a new function `def brand_new(x): return x` to `pricing.py` | Normal review. `brand_new` is **not** listed (nothing depends on it yet). |
| O | `generic-name` | Add `def run(a):` to `pricing.py`, then change its signature to `run(a, b)` in a second commit | `run` is never listed (too generic to search for). |

## Dashboard and system checks

- [ ] Webhook deliveries in GitHub show **200 within about a second**, even though the review keeps running (Recent Deliveries).
- [ ] Open two PRs back to back: the log shows `job=N started` for the second only **after** the first finishes (one at a time, oldest first).
- [ ] On a review page: the scope bar expands, "What else this change could affect" lists files with line numbers, and long code lines are cut short.
- [ ] **Re-run review** shows "Waiting in line…" / "Reviewing…", then loads the new review. It adds an entry to the history and does **not** post a comment on GitHub. Clicking it twice quickly joins the same job.
- [ ] After 6+ reviews of one PR, older ones collapse under "Show N older reviews".
- [ ] Repo page: PR titles truncate with "…", the Author and Last reviewed columns disappear on a narrow window.

## Phase 8a checks (login, queue, limits)

**Login and accounts**
- [ ] Open `http://127.0.0.1:5001/pr/1` while signed out: you land on the login page, and after signing in you arrive back at that page.
- [ ] A wrong password and a wrong username give the **same** message ("Wrong username or password.").
- [ ] Five wrong passwords in a row lock that username for about 10 minutes (even the right password is refused). Other usernames still work.
- [ ] Users → create `tester` (Member). The temporary password appears **once**; reload the page and it's gone.
- [ ] Sign in as `tester` in a private window: you're forced to choose a new password first. Weak ones (`short1`, `1234567890`) are refused.
- [ ] As `tester`: no "Users" link, and opening `/admin/users` gives "Forbidden".
- [ ] Change `tester`'s password in the private window: your **other** signed-in browser for `tester` (if any) is signed out.
- [ ] As admin: Disable `tester` → their open session is signed out immediately and login is refused. Enable → login works again.
- [ ] Sign out works from the header button.

**Queue and restarts**
- [ ] Open a PR, and while the review is running press Ctrl+C on Flask, then start it again. The log shows `interrupted ... queued again`, and the review still finishes.
- [ ] `http://127.0.0.1:5001/health` shows `{"status":"ok","worker":"running"}` without logging in.
- [ ] Redeliver the same webhook twice quickly: only one job is created (`already queued` in the log).

**Daily limit**
- [ ] Put `MAX_REVIEWS_PER_DAY=2` in `.env`, restart, and open 3 PRs. The third gets a comment "VeriFlow skipped this review" and no AI call is made. Set it back to `30` afterwards.

## Phase 8b checks (archive, renames, PR state)

**One-time GitHub App setting (needed for instant repo delete/rename detection):** GitHub → Settings → Developer settings → GitHub Apps → your App → **Permissions & events** → *Subscribe to events* → tick **Repository** → Save. (The App already receives `installation_repositories` automatically. If "Repository" isn't offered, tell me.)

**Upgrade and first sync**
- [ ] Start Flask on your existing database. The log shows several `database updated: added column ...` lines and `added unique index`. Nothing else breaks, and all your old repos and reviews are still there.
- [ ] On a repo page, a **Not synced** tab appears (old PRs have no state yet).
- [ ] As admin, press **↻ Check GitHub connections** on the Repositories page. A message reports what it did. Your deleted `test-repo` moves into **No longer connected** (collapsed section at the bottom), and PRs of connected repos get Open / Merged / Closed.
- [ ] Press it a second time: it reports Archived 0, and nothing changes.
- [ ] As a **member** account: no button is visible, and sending the request anyway is refused.

**Archived repositories**
- [ ] Open the archived repo: warning banner, history readable, and on any PR the **Re-run review** button is disabled with an explanation.
- [ ] Admin: the "Delete permanently" box appears only here. Type a wrong name: nothing is deleted. Type the right name (any letter case): the repo and all its PRs, reviews and findings are gone, and a confirmation message shows.
- [ ] A connected repo never offers "Delete permanently".

**Renames**
- [ ] Rename a connected repo on GitHub (repo Settings → Rename). Check GitHub → App → Advanced → Recent Deliveries for a `repository` event with action `renamed`. The dashboard shows the new name on the **same** card (no duplicate). If no event arrived, press Check GitHub connections and confirm the same result.

**Finding out what GitHub really sends (please send me the results)**
Use a **throwaway repo** with the App installed and one reviewed PR in it:
- [ ] Remove the repo from the App's access (Settings → Applications → Configure → Repository access). In Recent Deliveries, is there an `installation_repositories` delivery with `removed`? Did the repo archive by itself?
- [ ] Add it back: it should reconnect by itself (`added`).
- [ ] Delete the throwaway repo on GitHub. Which deliveries appeared (`repository` / `installation_repositories`)? Did it archive by itself, or only after Check GitHub connections?
- [ ] Switch the App from "All repositories" to "Only select repositories" (if you use that option): GitHub sends an empty removed list, so the log says to run Check GitHub connections. That's expected.

**Pull request state**
- [ ] Merge a reviewed PR: its badge becomes **Merged** within seconds, and no new review is posted.
- [ ] Close another PR without merging: **Closed**. Reopen it: **Open**.
- [ ] The tabs (All / Open / Merged / Closed) show the right counts, and filtering plus pagination keep the chosen state.

**Reconnecting**
- [ ] Open a new PR in a repo that is currently archived (after re-adding it to the App). It gets reviewed and the repo returns to the main grid by itself.

**Optional: retention**
- [ ] Put `REVIEW_RETENTION_DAYS=1` in `.env`, restart, wait a minute. Reviews older than a day disappear, except each PR's newest. Set it back to `0` afterwards.

## When something looks wrong

Send me the Flask terminal output for that PR. Log lines now look like `2026-12-09 10:15:02 INFO veriflow.jobs: job=12 started ...`. The useful ones:
`veriflow.app: webhook pull_request ...`, `veriflow.jobs: job=N started / done / failed / skipped`, `veriflow.review: review posted ... / review saved ...`, `veriflow.ai: Gemini temporarily unavailable ...`, `veriflow.auth: login failed ...`, `veriflow.lifecycle: repository archived / reconnected / renamed ...`.
A `webhook rejected: bad signature` line means the webhook secret in GitHub and `.env` don't match.

## Known limits (expected, not bugs)

- Impact analysis matches **names**, not real calls: two unrelated functions with the same name look the same, and dynamic calls (`getattr`, `eval`) are invisible.
- Definitions are understood for **Python and JavaScript/TypeScript** only. Other languages are searched for uses but never analysed for changed functions.
- Very large repositories are searched only partially, and the review says so.
- Pull requests from **forks** haven't been tested.
- Accounts are a **shared workspace**: every signed-in user sees every repository.
- Repository events from GitHub are best-effort. **Check GitHub connections** is the dependable way to catch changes, for example when the App's access is narrowed from "All" to "Selected".
- If you uninstall and reinstall the App, the old repositories show as "No longer connected" until their next pull request is reviewed (GitHub gives the reinstall a new installation id).
- Pull requests reviewed before Phase 8b show "Not synced" until an admin presses Check GitHub connections (40 per click by default).
- If the server dies after posting a review comment but before saving it, the restarted server may post that review again.