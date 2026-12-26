"""Sign in with GitHub (OAuth authorization-code flow). The user's token is used once, never stored."""
import logging
import os
import secrets
import time
from datetime import datetime
from urllib.parse import urlencode

import requests
from flask import Blueprint, redirect, render_template, request, session, url_for

from auth import _stamp, safe_next
from database import db
from models import User, UserRepoAccess

log = logging.getLogger("veriflow.auth")
github_bp = Blueprint("github_auth", __name__)
API = "https://api.github.com"


def _fail(message, status=400):
    return render_template("login.html", next_url="", error=message), status


def _pages(path, key, headers):
    for page in range(1, 31):
        response = requests.get(f"{API}{path}", headers=headers, timeout=30,
                                params={"per_page": 100, "page": page})
        response.raise_for_status()
        batch = response.json()[key]
        yield from batch
        if len(batch) < 100:
            return


def _fetch_identity(code):
    """Returns (profile, {github_repo_id: can_write}) for the person who signed in."""
    response = requests.post("https://github.com/login/oauth/access_token", timeout=30,
                             headers={"Accept": "application/json"},
                             data={"client_id": os.getenv("GITHUB_CLIENT_ID"),
                                   "client_secret": os.getenv("GITHUB_CLIENT_SECRET"), "code": code})
    response.raise_for_status()
    token = response.json()["access_token"]  # KeyError if GitHub rejected the code
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}

    me = requests.get(f"{API}/user", headers=headers, timeout=30)
    me.raise_for_status()
    access = {}
    for installation in _pages("/user/installations", "installations", headers):
        for repo in _pages(f"/user/installations/{installation['id']}/repositories", "repositories", headers):
            access[repo["id"]] = bool(repo.get("permissions", {}).get("push"))
    return me.json(), access


@github_bp.route("/auth/github/login")
def start():
    if not (os.getenv("GITHUB_CLIENT_ID") and os.getenv("GITHUB_CLIENT_SECRET")):
        return _fail("GitHub sign-in isn't configured.", 503)
    session["oauth_state"] = secrets.token_urlsafe(32)
    session["oauth_next"] = request.args.get("next", "")
    query = urlencode({"client_id": os.getenv("GITHUB_CLIENT_ID"), "state": session["oauth_state"]})
    return redirect(f"https://github.com/login/oauth/authorize?{query}")


@github_bp.route("/auth/github/callback")
def callback():
    expected = session.pop("oauth_state", None)  # single use
    next_url = session.pop("oauth_next", "")
    code = request.args.get("code")
    if not expected or not secrets.compare_digest(request.args.get("state", "").encode(), expected.encode()) or not code:
        return _fail("GitHub sign-in didn't complete. Please try again.")
    try:
        profile, access = _fetch_identity(code)
    except (requests.RequestException, KeyError, ValueError):
        log.exception("GitHub sign-in failed")
        return _fail("Couldn't reach GitHub. Please try again.", 502)

    user = User.query.filter_by(github_id=profile["id"]).first()
    if user is None:
        # "gh:" can't clash with local usernames; the "password" matches nothing
        user = User(username=f"gh:{profile['id']}", password_hash="github:" + secrets.token_hex(16),
                    role="member", github_id=profile["id"])
        db.session.add(user)
    elif not user.is_active:
        return _fail("This account is disabled.", 403)
    user.github_login = profile["login"]
    user.avatar_url = profile.get("avatar_url")
    user.last_login_at = datetime.utcnow()
    db.session.flush()

    UserRepoAccess.query.filter_by(user_id=user.id).delete(synchronize_session=False)
    db.session.add_all(UserRepoAccess(user_id=user.id, github_repo_id=rid, can_write=write)
                       for rid, write in access.items())
    db.session.commit()

    session.clear()
    session.update(uid=user.id, pws=_stamp(user), csrf=secrets.token_urlsafe(32), gh_at=time.time())
    session.permanent = True
    log.info("github login ok user=%s repos=%d", user.github_login, len(access))
    return redirect(safe_next(next_url))


@github_bp.route("/github/setup")
def setup():
    # GitHub sends people here after installing. installation_id in the URL can be faked,
    # so ignore it and simply refresh the access list by signing in again.
    return redirect(url_for("github_auth.start", next=url_for("repos_page")))