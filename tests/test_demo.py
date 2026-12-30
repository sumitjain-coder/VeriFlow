"""Run from the project root:  python -m unittest tests.test_demo"""
import unittest
from unittest import mock

import app as veriflow
import auth
import demo
import github_client
import repo_lifecycle as lifecycle
from models import PullRequest, Repository, User


class DemoTest(unittest.TestCase):
    def test_seed_view_and_clear(self):
        client = veriflow.app.test_client()
        with veriflow.app.app_context():
            self.addCleanup(self.clear)
            demo.seed()
            samples = Repository.query.filter_by(installation_id=lifecycle.DEMO_INSTALLATION)
            demo.seed()                                            # running twice doesn't duplicate
            self.assertEqual(samples.count(), 3)
            admin = User.query.filter_by(role="admin").first()
            repo = samples.filter_by(name="online-store").one()
            pr = PullRequest.query.filter_by(repo_id=repo.id, pr_number=12).one()
            uid, stamp, repo_id, pr_id = admin.id, auth._stamp(admin), repo.id, pr.id
            with mock.patch.object(github_client, "get_installation_token", side_effect=RuntimeError) as token:
                lifecycle.sync_with_github()
            self.assertNotIn(mock.call(lifecycle.DEMO_INSTALLATION), token.call_args_list)
        with client.session_transaction() as session:
            session.update(uid=uid, pws=stamp, csrf="t")
        for url in ("/", "/repositories", f"/repo/{repo_id}", f"/pr/{pr_id}"):
            self.assertEqual(client.get(url).status_code, 200, url)
        rerun = client.post(f"/api/pr/{pr_id}/rerun", headers={"X-CSRF-Token": "t"})
        self.assertEqual(rerun.status_code, 409)

    def clear(self):
        with veriflow.app.app_context():
            demo.clear()
            self.assertEqual(Repository.query.filter_by(installation_id=lifecycle.DEMO_INSTALLATION).count(), 0)


if __name__ == "__main__":
    unittest.main()