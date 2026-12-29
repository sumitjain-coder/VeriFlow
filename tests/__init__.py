"""
Safe settings for every test run, set before the app is imported. They win over
.env for the database, so tests can never touch your MySQL data.
"""
import os

os.environ.update(APP_ENV="development", DATABASE_URL="sqlite:///:memory:")
for name, value in {"GEMINI_API_KEY": "test", "GITHUB_WEBHOOK_SECRET": "test",
                    "ADMIN_PASSWORD": "Str0ng-pass-123"}.items():
    os.environ.setdefault(name, value)
