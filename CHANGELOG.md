# Changelog

## 1.0.0

First public release.

- Automatic pull request reviews with plain-English summaries and inline comments.
- Context-aware reviews and impact analysis.
- Dashboard, GitHub sign-in and per-user access.
- Durable review queue, daily limits and admin tools.
- Deployed on Render with TiDB Cloud.

### Fixed before release

- Inline comment positions were off by one.
- A rejected inline position no longer loses the review.
- A successful inline review was posted twice.
- Login logs and throttling now use the visitor's address behind multiple proxies.
