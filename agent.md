# BIMKETHA backend governance

Read [architecture](architecture.md), the [phase plan](resource/roadmap.md) and [decision register](resource/decisions.md) before changing behavior. This file governs the backend tree. AGENTS.md points here for automatic discovery.

## Working agreement

1. Check the current branch, working tree, upstream and relevant frontend requirements. Fetch origin before starting. Preserve unrelated edits. Work on the requested phase and identify the affected UX, INT and decision IDs.
2. Build a vertical feature with its router, contracts, use cases, persistence, migration and tests. Keep business rules in the owning feature. Record cross-feature decisions and breaking changes in resource/. Keep additional Markdown in that directory.
3. Treat browser records, roles, prices and offline claims as untrusted. Enforce subject, outlet, permission, expiry and independent approval on the server. Never infer permission from a visible control. Separate review from execution.
4. Never commit secrets, real customer exports or production data. Redact logs and test with synthetic fixtures. Keep demo settings isolated. Only the designated business owner can authorize live commercial terms. Record scope, approver, evidence, effective date and revision before enabling them.
5. Review changes for duplicate requests, races, partial writes, authorization failures and rollback. Use additive migrations before retiring old fields. Document recovery and obtain explicit authorization for destructive operations or production changes.
6. After the toolchain exists, run Ruff lint and format checks, mypy, pytest against disposable PostgreSQL, Alembic upgrade checks and OpenAPI compatibility checks. Exercise frontend journeys affected by API changes. For documentation check links, coverage counts and staged whitespace. Report unavailable checks explicitly.
7. For every completed change, update local documentation and coverage evidence, stage only task files, inspect the staged diff, commit and push the current work branch to origin. Use a pull request where branch protection requires one. Never force push or discard divergent work. Compare local HEAD with the remote branch SHA and check git status. Report branch, commit, checks and any unsynced work. If offline, retain the commit and retry when connectivity returns.

## Completion criteria

A feature is complete when its acceptance cases have reproducible evidence, negative tests pass, the API contract and migration path are documented and the frontend adapter works against the API. Track implementation separately from production approval. A Git push does not deploy the application or back up business data.
