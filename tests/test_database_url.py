"""Run from the project root:  python -m unittest tests.test_database_url"""
import unittest

from database import database_url


class DatabaseUrlTest(unittest.TestCase):
    def test_mysql(self):
        url = database_url("mysql://user:pw@host/name")
        self.assertEqual(url.drivername, "mysql+pymysql")
        self.assertEqual(url.query["charset"], "utf8mb4")
        self.assertEqual(url.password, "pw")

    def test_others_unchanged(self):
        self.assertEqual(str(database_url("sqlite:///x.db")), "sqlite:///x.db")
        self.assertIsNone(database_url(None))


if __name__ == "__main__":
    unittest.main()