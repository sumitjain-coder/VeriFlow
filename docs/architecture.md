# VeriFlow architecture

## System overview

```mermaid
flowchart LR
    dev([Developer]) -->|opens or updates a PR| gh[GitHub]
    user([Signed-in user]) -->|dashboard| web
    gh -->|signed webhook| web
    subgraph host[One gunicorn process]
        web[Flask app]
        worker[Background worker thread]
    end
    web -->|queue jobs, read reviews| db[(MySQL / TiDB)]
    worker <-->|claim jobs, save reviews| db
    worker <-->|fetch code, post review| gh
    worker <-->|prompt, JSON findings| ai[Gemini API]
    web <-->|OAuth sign-in| gh
    monitor[Uptime monitor] -->|GET /health| web
```

## Pull request lifecycle

Dashboard re-runs enter at the queue. They skip the webhook checks and do not post to GitHub.

```mermaid
sequenceDiagram
    participant G as GitHub
    participant W as Flask webhook
    participant D as Database
    participant K as Worker
    participant A as Gemini
    G->>W: pull_request event
    W->>W: verify signature (401 if bad)
    W->>W: closed or reopened only updates the PR state
    W->>W: check owner allowlist
    W->>W: apply skip rules (draft, bot, label)
    W->>D: enqueue job (merge duplicates, enforce queue cap)
    W-->>G: respond without waiting for the review
    K->>D: claim oldest queued job
    K->>K: check allowlist again, then daily limits
    alt daily limit reached
        K->>D: mark job skipped
        K->>G: note on the PR (webhook jobs only)
    else within limits
        K->>G: fetch changed files and file contents
        K->>K: build context within size budgets
        opt changed code can be analysed
            K->>G: download repository snapshot
            K->>K: impact analysis
        end
        K->>A: diff, context and impact
        A-->>K: JSON findings
        alt findings map to diff lines
            K->>G: review with inline comments
            opt GitHub cannot resolve a position
                K->>G: resend with findings in the summary
            end
        else no inline comments
            K->>G: summary comment
        end
        K->>D: save review
        K->>D: mark job done
    end
```
