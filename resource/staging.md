# P14 · Staging infrastructure and verification

**Deployment deferred by the owner until the whole project is finished.** No permanent environment, public endpoint, DNS record, cloud resource, live email delivery or deployment credential was provisioned. The [workflow](../.github/workflows/ci.yml) runs tests only. Pushes and pull requests do not publish images or deploy services. D01–D14 in the [decision register](decisions.md) remain open.

## Boundaries

The release pair uses [frontend 1e9b91b](https://github.com/Hasitha3513/bimketha-frontend/commit/1e9b91b282a0d6ac37d0cf59ce25fca3747c2472) and the backend checkout. Both trees must be clean. Keep the frontend SHA pinned in CI. The staging test uses Ubuntu 24.04 for the locked Playwright browser dependencies. The frontend image builds the locked TypeScript project and serves the API pages and assets. The backend image packages Python 3.14, Node 24 for the pinned record policy, the locked runtime dependencies and Alembic. All base images are digest pinned.

[Compose](../compose.staging.yaml) isolates ingress, the API connection, PostgreSQL 17 and Mailpit. Only the web container publishes a host port, on IPv4 loopback. Nginx terminates HTTPS, serves the [Stage G](stage-g.md) storefront and admin shells from the API build and proxies API and health requests. The local demo storefront, demo admin, Swagger and mail viewer have no public route. Nginx summary logs omit URL, IP, cookies and request body. API route events retain status, request ID and duration. Docker logs rotate at 10 MB with three files per service.

The API and Nginx run as non-root users with read-only filesystems. A separate owner runs migrations. The API role has application DML privileges and read-only access to alembic_version. PostgreSQL has its own named volume. No development database, user .env or production connection is used. Mailpit intercepts synthetic SMTP over TLS on the internal mail network. No outbound relay is configured. Use only synthetic identities and disposable sessions. The SMTP capture is for testing, never live account delivery.

This phase exercises common routing and auth for all 60 integration scenarios, particularly INT-01–03 and INT-29, plus the backup and access boundaries of UX-12-054 and UX-15-006. API 0.54.0 includes [D14 wholesale credit](d14.md), [D13 referral review](d13.md), [D12 collection](d12.md), [D01 agent bonuses](d01.md), [D02 franchise royalties](d02.md), [D03 retail tax](d03.md), [D04 commission payouts](d04.md), [D05 settlement controls](d05.md), [D07 batch provenance](d07.md), [D09 advanced loyalty](d09.md), [D08 refund settings](d08.md), [D06 delivery and returns](d06.md), [D11 register limits](d11.md), [D10 role controls](d10.md) and [Stage I](stage-i.md) signed sandbox observations. Migration 0032 adds immutable receipts. Migration 0033 preserves existing staff assignments and adds role switching. Migration 0034 adds optional access boundaries. Migration 0035 adds exchange posting references and member credit history. Callback keys are disabled by default. Bootstrap creates an isolated runtime role on empty volumes. Existing databases require a separate reviewed migration plan when the candidate schema changes.

## Repeat the disposable checks

Use a Linux Docker host, Compose with health start intervals, Bash, flock, OpenSSL, curl, Git, Python 3.14, Node 24 and uv. Keep BIMKETHA-FRONTEND next to BIMKETHA-BACKEND or set FRONTEND_DIR. Use these commands from the backend checkout with the staging templates committed.

```bash
export FRONTEND_DIR=../BIMKETHA-FRONTEND
(cd "$FRONTEND_DIR" && npm ci && npx playwright install --with-deps chromium)
scripts/build_staging.sh
api=$(git rev-parse HEAD)
web=$(git -C "$FRONTEND_DIR" rev-parse HEAD)
scripts/test_staging.sh "${api:0:16}-${web:0:16}"
```

The builder archives tracked files only and refuses to replace an existing release tag. Reuse a previously built pair by skipping the build. The test creates a random fixture project, private files and random loopback port. Its trap removes the fixture containers, test network, test volume, temporary tag aliases and private files. After forced interruption inspect Docker project labels before cleaning up only the interrupted fixture.

The [TLS probe](../deploy/staging_probe.py) checks page assets, unauthenticated reads, cross-origin denial, synthetic OTP registration, single use, secure cookie attributes, staff denial, logout and response metadata. Chromium uses a test certificate fingerprint to exercise EN, SI and TA and simulated failure without a demo fallback. The fixture checks that credentials stay out of logs, restores a dump to a second database, verifies the browser ticket, account count and revision, and switches back between two tags of the same binaries. [Stage H](stage-h.md) compares runtime privileges and counts across the image switch. [Release rehearsal](../scripts/rehearse.sh) separately exercises different API versions and schema rollback on disposable data.

## Operator reference for a future approved rollout

Keep these controls inactive until deployment is requested. [Configuration](../deploy/configure.sh) accepts a new private absolute directory, normally the ignored .staging under the backend. It refuses to overwrite state. It creates distinct database passwords and 30-day self-signed test certificates. The owner-only directory must stay mode 0700 because individual secret files must be readable by different numeric container users. Never commit or distribute the directory. A real environment requires a managed secret store, trusted TLS and renewal, an authorized host and restricted network access. Never replace credentials on a populated volume by rerunning the generator.

[Staging commands](../deploy/staging.sh) use a fixed project, a filesystem lock, an explicit image tag and a separate Compose file. The local default is https://localhost:8443. The status command checks TLS and application responses. First start upgrades an empty schema and checks drift. Later starts take a pre-change backup and require compatible heads before switching the pair. Readiness failure attempts the previous images. Manual rollback selects the prior compatible pair. Stop preserves the database volume. Allow a maintenance window for container recreation. The tool never downgrades a persistent schema. For an incompatible change, stop writes and plan a separate restored slot and reconciliation before authorizing cutover.

The [backup service](../deploy/backup.sh) creates a custom PostgreSQL dump on startup and every 24 hours, validates the archive list, writes a checksum manifest and publishes a timestamped directory. It prunes its own completed backups older than 14 full days. The backup subcommand makes a separate on-demand copy. Use the [monitor](../deploy/monitor.sh) to check HTTPS, certificate expiry within seven days and the latest checksum within 26 hours. It exits nonzero on failure. No timer, external alerts or off-site transfers were installed. Before a live rollout, agree retention and recovery objectives, configure encrypted off-site storage and alert recipients, run an independent restore and verify physical devices. Local backup files contain synthetic data and must remain private.

## Local evidence

129 backend tests passed on disposable PostgreSQL. Ruff, formatting, mypy, OpenAPI snapshot, repeated migrations, schema drift, backup, failed restore and re-upgrade passed. Frontend lint, type checks, build and 287 Node tests passed. The isolated container test verified the HTTPS proxy, SMTP capture, authorization, three browser languages, outage handling, restore and paired image rollback. These results cover local infrastructure. External staging and live release remain deferred.
