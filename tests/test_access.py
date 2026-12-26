"""Run from the project root:  python -m unittest tests.test_access   (in-memory database, no network)."""
import os
import unittest
from unittest import mock

os.environ.update(APP_ENV="development", DATABASE_URL="sqlite:///:memory:", GITHUB_WEBHOOK_SECRET="test",
                  ADMIN_PASSWORD="Str0ng-pass-123", GEMINI_API_KEY="test",
                  GITHUB_CLIENT_ID="test", GITHUB_CLIENT_SECRET="test")

import app as veriflow  # noqa: E402
import github_oauth  # noqa: E402
from database import db  # noqa: E402
from models import PullRequest, Repository, Review, ReviewJob  # noqa: E402


class AccessTest(unittest.TestCase):
    def test_user_a_cannot_reach_user_b(self):
        with veriflow.app.app_context():
            ids = []
            for n in (101, 102):
                repo = Repository(owner="o", name=f"r{n}", installation_id="1", github_repo_id=n)
                db.session.add(repo)
                db.session.flush()
                pr = PullRequest(repo_id=repo.id, pr_number=1, title="t", author="a")
                job = ReviewJob(source="rerun", owner="o", repo_name=repo.name, installation_id="1",
                                pr_number=1, post_to_github=False, github_repo_id=n, status="done")
                db.session.add_all([pr, job])
                db.session.flush()
                db.session.add(Review(pr_id=pr.id))
                ids.append((repo.id, pr.id, job.id))
            db.session.commit()
        client = veriflow.app.test_client()
        identity = ({"id": 7, "login": "user-a"}, {101: False})   # read access to the first repo only
        with mock.patch.object(github_oauth, "_fetch_identity", return_value=identity):
            self.assertEqual(client.get("/auth/github/callback?code=x&state=forged").status_code, 400)
            client.get("/auth/github/login")
            with client.session_transaction() as session:
                state = session["oauth_state"]
            self.assertEqual(client.get(f"/auth/github/callback?code=x&state={state}").status_code, 302)
        with client.session_transaction() as session:
            headers = {"X-CSRF-Token": session["csrf"]}
        for (repo_id, pr_id, job_id), expected, rerun in ((ids[0], 200, 403), (ids[1], 404, 404)):
            for url in (f"/repo/{repo_id}", f"/pr/{pr_id}", f"/api/jobs/{job_id}"):
                self.assertEqual(client.get(url).status_code, expected, url)
            self.assertEqual(client.post(f"/api/pr/{pr_id}/rerun", headers=headers).status_code, rerun)


if __name__ == "__main__":
    unittest.main()