# Release verification

| Milestone | Implemented and checked locally |
|---|---|
| Foundation | Django migrations, authentication, workspace roles, hashed keys, transactional ingestion, filters and analytics |
| Instrumentation | Installable Python SDK, context propagation, redaction, buffered delivery and three runnable workflows |
| Investigation | Browser-tested dashboard, real waterfall and session drill-down, keyboard controls and mobile layout |
| Evaluation | Versioned JSON/CSV datasets, deterministic replay, optional judge adapter, human review, job recovery, regression CLI and alert history |
| Engineering | Django and SDK tests, Playwright workflow, concurrent ingestion, static checks, dependency audits and measured SQLite benchmarks |
| Delivery | MIT license, setup documentation, architecture decisions, screenshots, benchmark methodology and interview guide |

The original workspace was an unborn Git repository in OneDrive. When Windows denied lock-file and source writes there, implementation continued in a separate checkout with continuous Git history. The owner created the empty public repository and authenticated GitHub CLI. The configured origin is https://github.com/raghavendra-samala/agentlens.git.

The release gate runs clean-checkout tests before pushing and the Verify and Routing regression workflows before tagging. The Verify workflow exercises Compose, the PostgreSQL service, migrations, seeded worker runs and persisted alerts. Docker Engine was unavailable on the Windows development host. The live external judge path uses a mocked provider response in tests. No paid provider credentials were used. See the repository's Actions results and release tag for the verified public revision.
