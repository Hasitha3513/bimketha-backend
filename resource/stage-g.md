# Stage G • Paired Docker acceptance

[Local test instructions](staging.md) · [Full checklist](backend-checklist.md) · [Integration audit](system-audit.md)

**6/6 local checks passed (100%). Release checklist 74/77 (96.10%).**

Scope covers storefront UX-01-001, UX-01-008, admin UX-06-018, access and recovery UX-12-054 and UX-15-006, and the common authentication and routing used by INT-01–03 and INT-29. D10 and the other production decisions remain open.

| ID | Check | Evidence |
| --- | --- | --- |
| ✓ G.01 | API image and routes | [TLS probe](../deploy/staging_probe.py) checks nine HTML entries, linked build assets, manifest, API worker, storefront paths, admin aliases and missing paths. |
| ✓ G.02 | Frontend, API and database | [Local fixture](../scripts/test_staging.sh) runs Nginx, FastAPI, PostgreSQL 17, internal test mail and backup. Only loopback HTTPS is exposed. |
| ✓ G.03 | Browser | [Chromium](https://github.com/Hasitha3513/bimketha-frontend/blob/85ffa261a5ee06bdbcc02010e08da802dd007612/scripts/test-staging.mjs) opens all entries, checks English, Sinhala, Tamil, API outage, the 310-entry directory, a worksheet and ticket persistence across reload. |
| ✓ G.04 | Authorization | Guest denial, ungranted account denial, one-time code replay, resend limit, origin checks, manager sign-in, wrong outlet denial and logout. |
| ✓ G.05 | Restore and rollback | Validate backup digest, account count, schema and ticket against the restored database. Repeat ticket check after switching between two tags of the same binaries. |
| ✓ G.06 | Release review | Reconcile the [three open gates](backend-checklist.md) and keep rollout on hold. |

## Boundaries

API 0.34.0 and Alembic 0031 are unchanged. The admin HTML is accessible without a session. Directory data requires authorization. Temporary manager provisioning is confined to a random local fixture after synthetic email verification. Test mail never leaves the internal network.

The previous Docker image copied seven pages. The current image uses the nine API entries including index and admin. Browser coverage here checks loading and selected operations. The [earlier workflow evidence](stage-f.md) covers the individual admin reviews. A 310-entry directory response alone cannot establish 310 successful executions.

For local recovery rerun the paired test with a known compatible revision. Older seven-page packages require their matching smoke checks. The release pointer drill uses identical binaries. The [separate rehearsal](../scripts/rehearse.sh) exercises different versions and database recovery on disposable data. No live rollout or production recovery is authorized.
