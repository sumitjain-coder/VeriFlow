"""Who may see or re-run what. Admins see everything; everyone else only what GitHub says."""
from flask import g

from database import db
from models import Repository, UserRepoAccess


def visible_repos():
    query = Repository.query
    if g.user.is_admin:
        return query
    allowed = db.session.query(UserRepoAccess.github_repo_id).filter_by(user_id=g.user.id)
    return query.filter(Repository.github_repo_id.in_(allowed))


def can_view(repo):
    return repo is not None and visible_repos().filter(Repository.id == repo.id).first() is not None


def can_write(repo):
    if g.user.is_admin:
        return True
    row = UserRepoAccess.query.filter_by(user_id=g.user.id, github_repo_id=repo.github_repo_id).first()
    return bool(row and row.can_write)