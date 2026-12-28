"""Which pull request events get an automatic review (saves AI quota)."""
import settings


def skip_reason(action, pr, label=None):
    """Returns why this event shouldn't be reviewed, or None to review it."""
    wanted = settings.SKIP_LABEL.lower()
    if action == "unlabeled":
        # Removing the skip label asks for the review that was held back
        if not wanted or ((label or {}).get("name") or "").lower() != wanted or pr.get("state") != "open":
            return f"ignored action {action}"
    elif action not in ("opened", "synchronize", "ready_for_review"):
        return f"ignored action {action}"
    if settings.SKIP_DRAFT_PRS and pr.get("draft"):
        return "draft pull request"
    if settings.SKIP_BOT_PRS and (pr.get("user") or {}).get("type") == "Bot":
        return "opened by a bot"
    if wanted and any((item.get("name") or "").lower() == wanted for item in pr.get("labels") or []):
        return f"has the {settings.SKIP_LABEL} label"
    return None