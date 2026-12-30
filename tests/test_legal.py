"""Run from the project root:  python -m unittest tests.test_legal"""
import unittest

import app as veriflow


class LegalPagesTest(unittest.TestCase):
    def test_public_without_sign_in(self):
        client = veriflow.app.test_client()
        for url in ("/privacy", "/terms"):
            self.assertEqual(client.get(url).status_code, 200, url)


if __name__ == "__main__":
    unittest.main()