"""
REPOSITORY LIFECYCLE (Phase 8b)
--------------------------------
Keeps the dashboard truthful when repositories are deleted, renamed, removed
from the GitHub App, or the app is uninstalled, and when pull requests are
merged or closed.

The big ideas:
  * ARCHIVE, don't delete. The review history is the product's record, so a
    repository that disappears from GitHub is marked `archived_at` and shown
    in a separate "No longer connected" section. Nothing is lost.
  * GitHub's numeric repository id is the identity. Names change; the id
    doesn't. So a rename updates the name instead of creating a duplicate card.
  * Two ways to learn that something changed:
      1. Webhook events (automatic, but best-effort).
      2. "Check GitHub connections" (asks GitHub directly; the dependable one).
  * Every handler is IDEMPOTENT: applying the same change twice leaves the
    database exactly as applying it once.
  * Permanent deletion exists, but only for archived repositories, only for
    admins, and only with a typed confirmation.
"""

import logging
from datetime import datetime, timedelta

import requests
from sqlalchemy import func, select

import github_client
import settings
from database import db
from models import PullRequest, Repository, Review, ReviewFinding, ReviewJob

log = logging.getLogger("veriflow.lifecycle")

# Sample data (demo.py) uses this instead of a real installation, so GitHub is never asked about it
DEMO_INSTALLATION = "demo"


class LifecycleError(Exception):
    """A problem worth showing to the person who clicked the button."""


def _utcnow():
    return datetime.utcnow()


# ---------------------------------------------------------------
# Finding and updating the stored repository
# ---------------------------------------------------------------
def find_repository(github_repo_id=None, owner=None, name=None):
    """Looks a repository up by GitHub id first, then (for older rows without an id) by name."""
    if github_repo_id:
        repo = Repository.query.filter_by(github_repo_id=github_repo_id).first()
        if repo:
            return repo
    if owner and name:
        query = Repository.query.filter(
            func.lower(Repository.owner) == owner.lower(), func.lower(Repository.name) == name.lower()
        )
        if github_repo_id:
            # never claim a row that already belongs to a DIFFERENT GitHub repo
            query = query.filter(Repository.github_repo_id.is_(None))
        return query.first()
    return None


def apply_identity(repo, github_repo_id=None, owner=None, name=None, installation_id=None):
    """Brings a stored repository in line with what GitHub says. Returns what changed."""
    changes = []
    if github_repo_id and repo.github_repo_id is None:
        repo.github_repo_id = github_repo_id
        changes.append("id")
    if owner and name and (repo.owner, repo.name) != (owner, name):
        log.info("repository renamed %s/%s -> %s/%s", repo.owner, repo.name, owner, name)
        repo.owner, repo.name = owner, name
        changes.append("renamed")
    if installation_id and repo.installation_id != str(installation_id):
        repo.installation_id = str(installation_id)
        changes.append("installation")
    return changes


def archive_repository(repo, reason):
    """Marks a repository as no longer connected. Returns True only if something changed."""
    if repo.archived_at is not None:
        return False
    repo.archived_at = _utcnow()
    cancelled = ReviewJob.query.filter_by(owner=repo.owner, repo_name=repo.name, status="queued").update(
        {"status": "skipped", "message": "The repository is no longer connected.", "finished_at": _utcnow()},
        synchronize_session=False,
    )
    log.info("repository archived %s/%s reason=%s cancelled_jobs=%s", repo.owner, repo.name, reason, cancelled)
    return True


def restore_repository(repo):
    if repo.archived_at is None:
        return False
    repo.archived_at = None
    log.info("repository reconnected %s/%s", repo.owner, repo.name)
    return True


# ---------------------------------------------------------------
# Pull request state (open / merged / closed)
# ---------------------------------------------------------------
def record_pr_state(github_repo_id, owner, name, pr_number, state):
    """
    Applies a pull request event to what we have stored. Does nothing for a
    repository or PR we have never reviewed. Any PR event also proves the
    repository is connected, and is a chance to notice a rename.
    """
    repo = find_repository(github_repo_id, owner, name)
    if repo is None:
        return False
    changed = bool(apply_identity(repo, github_repo_id, owner, name))
    changed = restore_repository(repo) or changed
    pr = PullRequest.query.filter_by(repo_id=repo.id, pr_number=pr_number).first()
    if pr is not None and pr.state != state:
        pr.state = state
        changed = True
    db.session.commit()
    return changed


# ---------------------------------------------------------------
# Webhook events (best-effort: "Check GitHub connections" is the dependable path)
# ---------------------------------------------------------------
def handle_installation_event(payload):
    """`installation` deleted = the app was uninstalled: archive everything under it."""
    action = payload.get("action")
    installation_id = (payload.get("installation") or {}).get("id")
    if action != "deleted" or not installation_id:
        log.info("installation event ignored action=%s", action)
        return f"ignored installation action {action}"

    archived = sum(
        archive_repository(repo, "app uninstalled")
        for repo in Repository.query.filter_by(installation_id=str(installation_id)).all()
    )
    db.session.commit()
    return f"archived {archived} repositories"


def handle_installation_repositories_event(payload):
    """Repositories were removed from (or added to) the app's access."""
    action = payload.get("action")
    installation_id = (payload.get("installation") or {}).get("id")
    changed = 0

    if action == "removed":
        removed = payload.get("repositories_removed") or []
        for item in removed:
            owner, _, name = (item.get("full_name") or "").partition("/")
            repo = find_repository(item.get("id"), owner, name or item.get("name"))
            if repo and archive_repository(repo, "removed from the app"):
                changed += 1
        db.session.commit()
        if not removed and payload.get("repository_selection") == "selected":
            # GitHub doesn't list what was removed when "All repositories" becomes "Only select repositories"
            log.warning("access narrowed with no repository list; run 'Check GitHub connections'")
            return "access narrowed; run Check GitHub connections"
        return f"archived {changed} repositories"

    if action == "added":
        for item in payload.get("repositories_added") or []:
            owner, _, name = (item.get("full_name") or "").partition("/")
            repo = find_repository(item.get("id"), owner, name or item.get("name"))
            if repo:
                apply_identity(repo, item.get("id"), owner, name or item.get("name"), installation_id)
                if restore_repository(repo):
                    changed += 1
        db.session.commit()
        return f"reconnected {changed} repositories"

    return f"ignored installation_repositories action {action}"


def handle_repository_event(payload):
    """`repository` deleted / renamed / transferred. (The App must be subscribed to this event.)"""
    action = payload.get("action")
    info = payload.get("repository") or {}
    github_id = info.get("id")
    owner = (info.get("owner") or {}).get("login")
    name = info.get("name")
    installation_id = (payload.get("installation") or {}).get("id")

    if action == "deleted":
        repo = find_repository(github_id, owner, name)
        archived = bool(repo and archive_repository(repo, "repository deleted"))
        db.session.commit()
        return "archived 1 repository" if archived else "nothing to archive"

    if action in ("renamed", "transferred"):
        repo = find_repository(github_id, owner, name)
        if repo is None and action == "renamed":
            old_name = (((payload.get("changes") or {}).get("repository") or {}).get("name") or {}).get("from")
            repo = find_repository(github_id, owner, old_name)  # older rows without an id
        if repo is None:
            return "unknown repository"
        apply_identity(repo, github_id, owner, name, installation_id)
        db.session.commit()
        return f"updated name to {owner}/{name}"

    return f"ignored repository action {action}"


# ---------------------------------------------------------------
# "Check GitHub connections": ask GitHub directly
# ---------------------------------------------------------------
def sync_with_github():
    """
    For every installation we know about, asks GitHub which repositories it can
    still access, then archives / reconnects / renames to match, and fills in
    missing GitHub ids and pull request states. Never archives on a hiccup: only
    a definite "this installation doesn't exist" (404) or a repository missing
    from a successful list counts as gone.
    """
    summary = {"installations": 0, "gone": 0, "archived": 0, "restored": 0, "renamed": 0,
               "ids_filled": 0, "states_refreshed": 0, "errors": []}
    tokens = {}

    for installation_id in sorted({repo.installation_id for repo in Repository.query.all()} - {DEMO_INSTALLATION}):
        summary["installations"] += 1

        try:
            token = github_client.get_installation_token(installation_id)
        except requests.HTTPError as error:
            status = error.response.status_code if error.response is not None else None
            if status == 404:  # GitHub: this installation no longer exists (the app was uninstalled)
                summary["gone"] += 1
                for repo in Repository.query.filter_by(installation_id=installation_id).all():
                    if archive_repository(repo, "app uninstalled"):
                        summary["archived"] += 1
                db.session.commit()
            else:
                summary["errors"].append(f"installation {installation_id}: GitHub answered {status}")
            continue
        except Exception as error:
            summary["errors"].append(f"installation {installation_id}: {type(error).__name__}")
            continue

        try:
            accessible = github_client.list_installation_repositories(token)
        except Exception as error:
            summary["errors"].append(f"installation {installation_id}: could not list repositories ({type(error).__name__})")
            continue

        tokens[installation_id] = token
        by_id = {item["id"]: item for item in accessible}
        by_name = {f"{item['owner']}/{item['name']}".lower(): item for item in accessible}

        for repo in Repository.query.filter_by(installation_id=installation_id).all():
            if repo.github_repo_id:
                match = by_id.get(repo.github_repo_id)
            else:  # older row without an id: match by name once, which also fills in the id
                match = by_name.get(f"{repo.owner}/{repo.name}".lower())

            if match:
                changes = apply_identity(repo, match["id"], match["owner"], match["name"])
                summary["ids_filled"] += "id" in changes
                summary["renamed"] += "renamed" in changes
                summary["restored"] += restore_repository(repo)
            elif archive_repository(repo, "no longer accessible"):
                summary["archived"] += 1
        db.session.commit()

    _refresh_unknown_pr_states(tokens, summary)
    log.info("sync finished %s", {k: v for k, v in summary.items() if k != "errors"} | {"errors": len(summary["errors"])})
    return summary


def _refresh_unknown_pr_states(tokens, summary):
    """Fills in open/merged/closed for PRs reviewed before we tracked state (a limited batch per click)."""
    if settings.SYNC_MAX_PR_LOOKUPS <= 0 or not tokens:
        return
    pending = (
        PullRequest.query.join(Repository, PullRequest.repo_id == Repository.id)
        .filter(PullRequest.state.is_(None), Repository.archived_at.is_(None),
                Repository.installation_id.in_(list(tokens)))
        .order_by(PullRequest.id.desc())
        .limit(settings.SYNC_MAX_PR_LOOKUPS)
        .all()
    )
    failed = 0
    for pr in pending:
        repo = pr.repository
        try:
            pr.state = github_client.get_pr_state(repo.owner, repo.name, pr.pr_number, tokens[repo.installation_id])
            summary["states_refreshed"] += 1
        except Exception:
            failed += 1
    db.session.commit()
    if failed:
        summary["errors"].append(f"{failed} pull request(s) could not be looked up")


def describe_sync(summary):
    """One readable sentence for the flash message."""
    def n(count, singular, plural):
        return f"{count} {singular if count == 1 else plural}"

    parts = [
        f"Checked {n(summary['installations'], 'installation', 'installations')}.",
        f"Archived {n(summary['archived'], 'repository', 'repositories')}",
        f"reconnected {summary['restored']}",
        f"renamed {summary['renamed']}",
        f"refreshed {n(summary['states_refreshed'], 'pull request state', 'pull request states')}.",
    ]
    text = parts[0] + " " + ", ".join(parts[1:])
    if summary["errors"]:
        text += " Some checks failed: " + "; ".join(summary["errors"][:3]) + "."
    return text


# ---------------------------------------------------------------
# Permanent delete and retention
# ---------------------------------------------------------------
def delete_repository_permanently(repo):
    """
    Removes an ARCHIVED repository and everything under it: findings, reviews,
    pull requests, queued/finished jobs. Returns how many rows went.
    """
    if repo.archived_at is None:
        raise LifecycleError("Only repositories that are no longer connected can be deleted.")
    if ReviewJob.query.filter_by(owner=repo.owner, repo_name=repo.name, status="running").first():
        raise LifecycleError("A review for this repository is running right now. Try again in a minute.")

    pr_ids = select(PullRequest.id).where(PullRequest.repo_id == repo.id)
    review_ids = select(Review.id).where(Review.pr_id.in_(pr_ids))

    counts = {
        "findings": ReviewFinding.query.filter(ReviewFinding.review_id.in_(review_ids)).delete(synchronize_session=False),
        "reviews": Review.query.filter(Review.pr_id.in_(pr_ids)).delete(synchronize_session=False),
        "pull_requests": PullRequest.query.filter_by(repo_id=repo.id).delete(synchronize_session=False),
        "jobs": ReviewJob.query.filter_by(owner=repo.owner, repo_name=repo.name).delete(synchronize_session=False),
    }
    db.session.delete(repo)
    db.session.commit()
    log.info("repository deleted permanently %s/%s %s", repo.owner, repo.name, counts)
    return counts


def prune_old_reviews(days):
    """Deletes reviews older than `days`, but always keeps each pull request's newest review."""
    if days <= 0:
        return 0
    cutoff = _utcnow() - timedelta(days=days)
    newest = select(func.max(Review.id)).group_by(Review.pr_id)
    old_ids = [row[0] for row in db.session.execute(
        select(Review.id).where(Review.created_at < cutoff, Review.id.not_in(newest))
    ).all()]

    deleted = 0
    for start in range(0, len(old_ids), 500):
        chunk = old_ids[start:start + 500]
        ReviewFinding.query.filter(ReviewFinding.review_id.in_(chunk)).delete(synchronize_session=False)
        deleted += Review.query.filter(Review.id.in_(chunk)).delete(synchronize_session=False)
    db.session.commit()
    return deleted