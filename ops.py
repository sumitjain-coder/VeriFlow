"""
ADMIN OPERATIONS PAGE (Phase 11)
Queue, worker, today's usage against the limits, and failed reviews with Retry.
"""
import logging

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, url_for
from sqlalchemy import func

import jobs
import settings
from auth import admin_required
from dashboard_data import time_ago
from database import db
from models import Repository, ReviewJob

log = logging.getLogger("veriflow.ops")
ops_bp = Blueprint("ops", __name__)


def failed_jobs(limit=20):
    """Failures that are still the latest job for their pull request (a later job supersedes them)."""
    latest = db.session.query(func.max(ReviewJob.id)).group_by(
        ReviewJob.owner, ReviewJob.repo_name, ReviewJob.pr_number)
    return (ReviewJob.query.filter(ReviewJob.id.in_(latest), ReviewJob.status == "failed")
            .order_by(ReviewJob.id.desc()).limit(limit).all())


def usage_today():
    """Counted the same way the daily limits count it. Returns (total, [((owner, repo), used)])."""
    rows = (db.session.query(ReviewJob.owner, ReviewJob.repo_name, func.count(ReviewJob.id))
            .filter(ReviewJob.started_at >= jobs._today_start(),
                    ReviewJob.status.in_(("running", "done", "failed")))
            .group_by(ReviewJob.owner, ReviewJob.repo_name).all())
    repos = sorted((((owner, name), n) for owner, name, n in rows), key=lambda r: -r[1])
    return sum(n for _, n in repos), repos


def retry_job(job, requested_by):
    """Queues a fresh copy of a failed job. Returns (ok, message)."""
    if job.status != "failed":
        return False, "Only failed reviews can be retried."
    repo = (Repository.query.filter_by(github_repo_id=job.github_repo_id).first() if job.github_repo_id
            else Repository.query.filter_by(owner=job.owner, name=job.repo_name).first())
    if repo is not None and repo.is_archived:
        return False, "That repository is no longer connected."
    try:
        _, created = jobs.enqueue_review(
            source="rerun", owner=job.owner, repo_name=job.repo_name, installation_id=job.installation_id,
            pr_number=job.pr_number, pr_title=job.pr_title, pr_author=job.pr_author,
            post_to_github=job.post_to_github, requested_by=requested_by[:64],
            github_repo_id=job.github_repo_id)
    except jobs.QueueFull as error:
        return False, str(error)
    return True, "Review queued again." if created else "A review for this pull request is already in the queue."


@ops_bp.route("/admin/operations")
@admin_required
def page():
    total, repos = usage_today()
    waiting = ReviewJob.query.filter_by(status="queued")
    oldest = waiting.order_by(ReviewJob.id).first()
    return render_template(
        "ops.html", worker=jobs.worker_alive(), waiting=waiting.count(),
        running=ReviewJob.query.filter_by(status="running").count(),
        oldest=time_ago(oldest.created_at) if oldest else None,
        total=total, repos=repos, day_limit=settings.MAX_REVIEWS_PER_DAY,
        repo_limit=settings.MAX_REVIEWS_PER_REPO_PER_DAY,
        failed=[(job, time_ago(job.finished_at)) for job in failed_jobs()])


@ops_bp.route("/admin/operations/retry/<int:job_id>", methods=["POST"])
@admin_required
def retry(job_id):
    job = db.session.get(ReviewJob, job_id) or abort(404)
    ok, message = retry_job(job, g.user.display_name)
    if ok:
        jobs.start_worker(current_app._get_current_object())
        log.info("job=%s retried by=%s", job.id, g.user.username)
    flash(message, "success" if ok else "error")
    return redirect(url_for("ops.page"))