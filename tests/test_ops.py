"""Run from the project root:  python -m unittest tests.test_ops"""
import unittest

from flask import Flask

from database import db
from models import ReviewJob
from ops import failed_jobs, retry_job


class OpsTest(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"   # in memory only
        db.init_app(app)
        context = app.app_context()
        context.push()
        self.addCleanup(context.pop)
        db.create_all()

    def test_retry(self):
        job = ReviewJob(source="webhook", owner="sam", repo_name="demo", installation_id="1",
                        pr_number=1, post_to_github=True, status="failed")
        db.session.add(job)
        db.session.commit()
        self.assertEqual(failed_jobs(), [job])
        self.assertTrue(retry_job(job, "admin")[0])
        self.assertEqual(failed_jobs(), [])                       # superseded by the new job
        new = ReviewJob.query.filter_by(status="queued").one()
        self.assertTrue(new.post_to_github)
        self.assertFalse(retry_job(new, "admin")[0])              # only failed jobs


if __name__ == "__main__":
    unittest.main()