"""
DASHBOARD DATA (Phase 9)
-------------------------
Everything the Overview page shows, computed from the tables we already have:
reviews, findings, pull requests, repositories and review jobs. No new tables.
Numbers are bucketed in Python (a week of reviews is a few hundred rows at most).
"""

from datetime import datetime, timedelta

from flask import g
from sqlalchemy import func, true

import settings
from access import visible_repos
from database import db
from models import PullRequest, Repository, Review, ReviewFinding, ReviewJob

SEVERITIES = ("critical", "warning", "suggestion")


def time_ago(moment, now=None):
    """'12 min ago', '3 hours ago', 'Yesterday', or a date. Used as a template filter."""
    if moment is None:
        return "Never"
    seconds = ((now or datetime.utcnow()) - moment).total_seconds()
    if seconds < 60:
        return "Just now"
    if seconds < 3600:
        return f"{int(seconds // 60)} min ago"
    if seconds < 86400:
        hours = int(seconds // 3600)
        return f"{hours} hour{'' if hours == 1 else 's'} ago"
    if seconds < 172800:
        return "Yesterday"
    return moment.strftime("%d %b %Y")


def _chunks(values, size=500):
    for start in range(0, len(values), size):
        yield values[start:start + size]


def _latest_review_rows(repo_ids):
    """The newest review of every pull request, with its PR and repository."""
    newest_ids = [row[0] for row in db.session.query(func.max(Review.id)).group_by(Review.pr_id).all()]
    rows = []
    for chunk in _chunks(newest_ids):
        rows += (
            db.session.query(Review.id, Review.created_at, PullRequest.id, PullRequest.pr_number, PullRequest.title,
                             PullRequest.state, Repository.owner, Repository.name, Repository.archived_at)
            .join(PullRequest, PullRequest.id == Review.pr_id)
            .join(Repository, Repository.id == PullRequest.repo_id)
            .filter(Review.id.in_(chunk), Repository.id.in_(repo_ids)).all()
        )
    return rows, newest_ids


def _severity_counts(review_ids):
    counts = {}
    for chunk in _chunks(list(review_ids)):
        for review_id, severity, n in (
            db.session.query(ReviewFinding.review_id, ReviewFinding.severity, func.count(ReviewFinding.id))
            .filter(ReviewFinding.review_id.in_(chunk)).group_by(ReviewFinding.review_id, ReviewFinding.severity).all()
        ):
            counts.setdefault(review_id, {})[severity] = n
    return counts


def _chart(per_day):
    """Bar geometry for the 'reviews per day' SVG (values go in as attributes, so no inline styles)."""
    biggest = max((n for _, n in per_day), default=0) or 1
    scale = 135 / biggest
    return [{"x": 50 + i * 70, "h": round(n * scale), "y": 170 - round(n * scale), "label": day.strftime("%a"),
             "value": n, "today": i == len(per_day) - 1} for i, (day, n) in enumerate(per_day)]


def _severity_bar(totals):
    """Three proportional segments across a 300-wide track."""
    total = sum(totals.values())
    if not total:
        return []
    usable = 300 - 3 * (len([v for v in totals.values() if v]) - 1)
    segments, x = [], 0
    for key in SEVERITIES:
        if totals[key]:
            width = max(round(usable * totals[key] / total), 8)
            segments.append({"key": key, "x": x, "w": width})
            x += width + 3
    return segments


def overview_data():
    visible = visible_repos().with_entities(Repository.id, Repository.github_repo_id).all()
    repo_ids = [row[0] for row in visible]
    github_ids = [row[1] for row in visible if row[1]]
    now = datetime.utcnow()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = today - timedelta(days=6)
    prev_start = week_start - timedelta(days=7)

    # ---- reviews per day, this week vs last week ----
    per_day = {week_start + timedelta(days=i): 0 for i in range(7)}
    this_week = last_week = 0
    week_pr_ids = set()
    for _id, pr_id, created in db.session.query(Review.id, Review.pr_id, Review.created_at)\
            .join(PullRequest, PullRequest.id == Review.pr_id)\
            .filter(Review.created_at >= prev_start, PullRequest.repo_id.in_(repo_ids)).all():
        if created >= week_start:
            this_week += 1
            week_pr_ids.add(pr_id)
            per_day[created.replace(hour=0, minute=0, second=0, microsecond=0)] += 1
        else:
            last_week += 1
    if last_week:
        change = round((this_week - last_week) * 100 / last_week)
        delta = {"text": f"{abs(change)}% {'more' if change >= 0 else 'fewer'} than last week", "bad": False}
    else:
        delta = {"text": "No reviews the week before" if this_week else "Nothing yet this week", "bad": False}

    # ---- findings: the newest review of each PR (connected repositories only) ----
    rows, newest_ids = _latest_review_rows(repo_ids)
    counts = _severity_counts(newest_ids)
    totals = {k: 0 for k in SEVERITIES}
    critical_repos, attention, open_this_week = set(), [], 0
    for review_id, created, pr_id, number, title, state, owner, name, archived_at in rows:
        if archived_at is not None:
            continue
        found = counts.get(review_id, {})
        if pr_id in week_pr_ids:
            for key in SEVERITIES:
                totals[key] += found.get(key, 0)
            open_this_week += state == "open"
            if found.get("critical"):
                critical_repos.add((owner, name))
        if state in (None, "open") and (found.get("critical") or found.get("warning")):
            attention.append({"pr_id": pr_id, "repo": f"{owner}/{name}", "number": number, "title": title,
                              "critical": found.get("critical", 0), "warning": found.get("warning", 0), "when": created})
    attention.sort(key=lambda a: (a["critical"], a["warning"], a["when"] or datetime.min), reverse=True)

    # ---- today's quota ----
    used = ReviewJob.query.filter(ReviewJob.started_at >= today, ReviewJob.status.in_(("running", "done", "failed"))).count()

    return {
        "stats": {
            "reviews_week": this_week, "delta": delta, "prs_week": len(week_pr_ids), "open_week": open_this_week,
            "critical": totals["critical"], "critical_repos": len(critical_repos),
            "quota_used": used, "quota_limit": settings.MAX_REVIEWS_PER_DAY,
            "repo_count": visible_repos().filter(Repository.archived_at.is_(None)).count(),
        },
        "bars": _chart(sorted(per_day.items())),
        "severity_totals": totals, "severity_total": sum(totals.values()), "severity_segments": _severity_bar(totals),
        "attention": attention[:5],
        "activity": _activity(now, repo_ids, github_ids),
    }


def _activity(now, repo_ids, github_ids):
    events = []
    recent = (db.session.query(Review.id, Review.created_at, PullRequest.pr_number, Repository.owner, Repository.name)
              .join(PullRequest, PullRequest.id == Review.pr_id).join(Repository, Repository.id == PullRequest.repo_id)
              .filter(Repository.id.in_(repo_ids))
              .order_by(Review.created_at.desc(), Review.id.desc()).limit(6).all())
    found = _severity_counts([r[0] for r in recent])
    for review_id, created, number, owner, name in recent:
        n = sum(found.get(review_id, {}).values())
        events.append({"icon": "check", "when": created, "text": f"Review finished for {owner}/{name} #{number}",
                       "sub": f"{n} finding{'' if n == 1 else 's'}"})
    for repo in visible_repos().filter(Repository.archived_at.isnot(None)).order_by(Repository.archived_at.desc()).limit(3).all():
        events.append({"icon": "archive", "when": repo.archived_at, "text": f"{repo.owner}/{repo.name} is no longer connected", "sub": ""})
    for job in ReviewJob.query.filter_by(source="rerun", status="done")\
            .filter(ReviewJob.github_repo_id.in_(github_ids) if not g.user.is_admin else true()).order_by(ReviewJob.finished_at.desc()).limit(3).all():
        events.append({"icon": "sync", "when": job.finished_at, "sub": "",
                       "text": f"{job.requested_by or 'Someone'} re-ran {job.owner}/{job.repo_name} #{job.pr_number}"})
    events = [e for e in events if e["when"] is not None]
    events.sort(key=lambda e: e["when"], reverse=True)
    for e in events:
        e["ago"] = time_ago(e["when"], now)
    return events[:6]