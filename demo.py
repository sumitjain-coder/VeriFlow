"""
DEMO MODE (Phase 11): sample repositories and reviews, as a presentation backup.

    flask --app app demo seed     (re)create the sample data, dated relative to now
    flask --app app demo clear    remove it; real data is never touched

Nothing here calls GitHub or Gemini. Sign in as a local admin to see it.
"""
from datetime import datetime, timedelta

from flask.cli import AppGroup

import repo_lifecycle as lifecycle
from database import db
from models import Repository
from persistence import save_review

OWNER = "demo.sample"   # GitHub names can't contain a dot, so this never collides with a real account

# severity, file, line, issue, why it matters, suggested fix
SQL = ("critical", "app/users.py", 42, "The username is pasted straight into the SQL query.",
       "Someone could type SQL as their name and read or delete your data.", "Use a parameterised query.")
DIVIDE = ("warning", "cart/total.py", 18, "The average is calculated even when the cart is empty.",
          "Dividing by zero crashes the page.", "Return 0 early when there are no items.")
NAME = ("suggestion", "cart/total.py", 7, "The variable name 'x' doesn't say what it holds.",
        "Clear names make code easier to change later.", "Rename it to 'item_price'.")
SECRET = ("critical", "config.js", 3, "An API key is written directly in the code.",
          "Anyone who can read the repository can use your key.", "Load it from an environment variable and replace the key.")

# repository, PR number, title, state, hours ago, summary, impact, findings
REVIEWS = [
    ("online-store", 12, "Add user search", "open", 2, "Adds a box for searching users by name.",
     "Affects the user list. A mistake here could expose the database.", [SQL]),
    ("online-store", 11, "Show average item price", "open", 26, "Shows the average price of items in the cart.",
     "Affects the cart page, which could crash.", [DIVIDE, NAME]),
    ("online-store", 9, "Tidy up the footer", "merged", 75, "Cleans up the footer links.",
     "Only changes how the footer looks.", []),
    ("weather-app", 4, "Connect the forecast service", "open", 50, "Gets the forecast from a weather service.",
     "Affects every forecast shown in the app.", [SECRET]),
    ("weather-app", 3, "Add a dark theme", "merged", 200, "Adds a dark colour theme.",
     "Only changes colours.", [NAME]),
    ("old-blog", 1, "First blog page", "closed", 300, "Adds the first page of the blog.",
     "A new page, so nothing existing is affected.", []),
]


def clear():
    """Removes the sample repositories and everything under them. Returns how many."""
    repos = Repository.query.filter_by(installation_id=lifecycle.DEMO_INSTALLATION).all()
    for repo in repos:
        repo.archived_at = repo.archived_at or datetime.utcnow()   # only archived repos can be deleted
        lifecycle.delete_repository_permanently(repo)
    return len(repos)


def seed():
    clear()
    keys = ("severity", "file", "line", "issue", "why_it_matters", "suggested_fix")
    for name, number, title, state, hours, summary, impact, findings in REVIEWS:
        review = save_review(
            OWNER, name, lifecycle.DEMO_INSTALLATION, number, title, "sample-student",
            {"plain_english_summary": summary, "impact_summary": impact,
             "findings": [dict(zip(keys, finding)) for finding in findings]})
        review.created_at = datetime.utcnow() - timedelta(hours=hours)
        review.pull_request.state = state
    # one disconnected repository, so that section has something to show
    old = Repository.query.filter_by(owner=OWNER, name="old-blog").one()
    old.archived_at = datetime.utcnow() - timedelta(days=3)
    db.session.commit()


demo_cli = AppGroup("demo", help="Sample data for presentations.")


@demo_cli.command("seed")
def seed_command():
    seed()
    print(f"Sample data ready ({len(REVIEWS)} reviews). Sign in as a local admin to see it.")


@demo_cli.command("clear")
def clear_command():
    print(f"Removed {clear()} sample repositories.")