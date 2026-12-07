# Security

Report suspected vulnerabilities privately to the repository owner through GitHub private vulnerability reporting when available. Keep credentials, captured payloads and customer data out of public issues.

## Threat model

The supported demonstration runs on loopback with a trusted machine operator. Browser clients and telemetry senders are untrusted. Workspace members can read all projects in their workspace. Editors can mutate project telemetry-adjacent resources, datasets, jobs and alerts. Owners administer project keys and membership. A compromised ingestion key can write misleading telemetry into its project. Revoke it in Settings.

Django stores salted password hashes and rotates sessions at sign-in. The API stores SHA-256 digests of high-entropy random ingestion secrets. A key is shown once. The ingestion endpoint alone is CSRF-exempt and checks a Bearer key. Browser writes use CSRF cookies and same-origin requests. Protected queries derive their project from membership or the key. ORM parameter binding, bounded batches, restricted evaluator rules, explicit asset names, a same-origin CSP and text-node rendering constrain user input. The worker never evaluates uploaded Python or arbitrary target URLs.

Schema validation excludes remote references and regular expression evaluation. Upstream model endpoints are trusted operator configuration. Enabling a judge sends case inputs, references, metadata and actual outputs to that endpoint. Review dataset privacy and provider costs first. Configure only HTTPS endpoints under your control for remote credentials. The default demo uses no provider.

Payload capture is opt-in. Key-based redaction masks common secret field names. Free-form text can still contain private data. Error class names, operation names and arbitrary user-provided attributes deserve the same care as payloads. Request logs omit bodies and authorization headers. Operational logs may contain route names and request IDs. Data at rest relies on host/database protections. For a public deployment add HTTPS, a shared rate limiter, quotas, access monitoring and restricted account provisioning. There is no built-in MFA, email verification or immutable audit trail.

CI runs dependency audits, tenant isolation tests, CSRF checks, validation tests, SDK redaction tests and a Compose smoke test. Findings can change after any successful audit.
