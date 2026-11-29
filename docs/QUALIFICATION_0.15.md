# 0.15.0.0 Reliability and Performance Qualification

## Current evidence boundary — 2026-11-29

Source baseline: [`6d734fa`](https://github.com/shreyashjagtap157/UEP/commit/6d734fad8d2f582d59d39c10b74f19e087faa1a8); version `0.15.0.0-SNAPSHOT`. PR #38 merged on 23 November 2026.

[UEP CI run #1395](https://github.com/shreyashjagtap157/UEP/actions/runs/46260590496) completed **7/7 jobs successfully** on this exact source commit. Jobs: `web`, `vulnerability-scan`, `backend (17.11)`, `backend (18.4)`, `keycloak-staging-container`, `repository-policy`, and `windows-local-presentation-smoke`.

Verified by the run:
- Web dependency installation, lint, unit/workflow tests, Playwright native test discovery and production-contract build.
- Windows Real + Offline Demo SQLite startup; API/proxy/Swagger/OpenAPI endpoint smoke; LocalNative local-auth-to-SQLite browser test; full Offline Demo role/workflow browser regression; and native Keycloak Authorization Code + PKCE login.
- The Keycloak browser test verifies the access token contains audience `uep-api` and the reserved local `tenant_id`; the authenticated API request succeeds through the local Keycloak decoder, which validates signing keys, issuer/time claims, audience and tenant.
- The backend `LocalKeycloakJwtDecoderConfigurationTest` passed all four issuer/audience/tenant validator cases on both PostgreSQL matrices.
- PostgreSQL 17.11 and 18.4 Maven verification, UUIDv7 migration callback, least-privilege runtime grants/function ACLs, native and OCI ARM64 API image build/smoke, certificate-validated PostgreSQL TLS, fresh-database packaged-server startup and health smoke.
- Keycloak staging-container optimized build and OCI ARM64 smoke, repository policy, 0.15 qualification, vulnerability scan and SBOM/OSV checks.

This is exact-commit CI evidence on GitHub-hosted runners. It does not establish provider deployment, target-workstation acceptance, production capacity/SLOs, a completed production recovery drill, WCAG 2.2 AA, independent penetration testing or Production Web GA. `main` was observed unprotected; successful workflow execution does not imply required-check rules.

## Historical evidence boundary — 2026-11-02 (superseded)



This milestone is a hardening release; it does not introduce a major business feature.

## Evidence boundary — 2 November 2026

The current source-bearing `main` commit is `e6acf6d4d80c057b5f601fcb4c637ee586b15847`. The latest fully completed all-green main-branch CI run is [#936](https://github.com/shreyashjagtap157/UEP/actions/runs/41424440276) on documentation-only commit `8132e74b135c23a6e0b67c2870f72d54ba351dcb`; all six jobs passed. Its executable source was unchanged from the previously green code-bearing commit `a29485b7b73f522a553a94e769a8318d5b774702` validated in run #935.

[Run #939](https://github.com/shreyashjagtap157/UEP/actions/runs/41425009098) is running against the current source commit. Web lint/tests/build, repository-policy/0.15 qualification, dependency scanning, and Keycloak OCI/ARM64 validation have passed. Both backend matrices have passed Maven verification (including the new notification/webhook persistence privacy tests), PostgreSQL migration callback checks, least-privilege database-grant checks and native-architecture API image builds. Backend ARM64 image smoke and packaged-server startup/health checks remain in progress; #939 must not be described as fully green until terminal-success.

The current source applies entity-level safe failure-category validation to notification outbox, email delivery, webhook event fan-out, outbound webhook delivery and webhook subscription retry metadata. New direct model regression tests cover arbitrary provider/credential-like strings and null inputs. The 0.15 qualification script statically requires these boundaries and their privacy regressions.

Announcement retry/dead-letter work and fixture corrections were covered by [green run #932](https://github.com/shreyashjagtap157/UEP/actions/runs/41404638692). This repository-CI evidence does not establish production deployment, live provider connectivity, production-scale capacity, WCAG conformance or a completed production backup/restore drill. Pull request #26 remains separate and materially divergent; its CI is not used as main-branch evidence and it must not be merged wholesale.

## Automated gates

- `bash scripts/verify-repository.sh` — repository structure, permission/event parity, secret heuristics, staging-workflow security contract, and Git diff checks.
- `python3 scripts/qualify-0.15.py` — reliability configuration, tenant-isolation, and Flyway migration-version uniqueness checks.
- `python3 scripts/load-smoke.py URL REQUESTS CONCURRENCY` — dependency-free HTTP smoke/load probe.
- Backend CI starts the packaged server against a fresh PostgreSQL database and runs 30 concurrent health requests with conservative p95/p99 smoke bounds. This validates startup/migration/runtime wiring; it is not the production load target.
- Historical CI observation (run #297): 118 backend tests passed with zero failures/errors; Flyway validated all 32 migrations; the packaged server booted against a fresh database; and 30/30 concurrent health requests passed at 6-worker concurrency with p95 18.1 ms and p99 20.0 ms. Web lint passed with 2 warnings and 0 errors, all 21 web demo tests and the production build passed, and repository policy/qualification plus dependency scanning passed. These measurements describe the GitHub runner/container only and must not be used as production SLO evidence.
- Historical CI observation (run #298): 123 backend tests passed with zero failures/errors; Flyway validated and applied all 32 migrations on the fresh database; the packaged server became healthy and 30/30 concurrent health requests passed at 6-worker concurrency with p95 57.5 ms and p99 61.2 ms. Web lint, all 26 web demo tests, and the production build passed; repository-policy qualification and the vulnerability scan passed. The packaged-server probe required startup retries before health became available, which is expected during migration/application startup and remains bounded by the 120-second readiness guard. These measurements describe the GitHub runner/container only and must not be used as production SLO evidence.
- Historical CI observation (run #380, commit `341b6cfc970f52dff75f7c2c0a9a974885f7fe47`): 131 backend tests passed with zero failures/errors; Flyway validated and applied all 36 migrations; the packaged server started against a fresh PostgreSQL database; and 30/30 concurrent health requests passed at 6-worker concurrency (p95 39.3 ms, p99 39.7 ms). Web lint/tests/build, repository-policy qualification, backup/restore safety checks, load-smoke checks, static qualification, and the vulnerability scan passed. The messaging database-integrity suite covered cross-tenant creator/participant references, sender-participant membership, and the valid write path. Measurements are CI-runner observations, not production SLO evidence.
- `k6 run scripts/load-smoke.k6.js` — repeatable service-level load profile when k6 is installed.
- `scripts/backup-restore-drill.sh` — custom-format PostgreSQL backup/restore verification.

## Performance baseline

Targets for production qualification are p95 HTTP latency below 750 ms for health/control-plane smoke traffic and p99 below 1500 ms under the included 20 requests/second arrival profile. These are qualification targets, not claims about an unrun environment.

## Reliability controls

The server configures bounded Hikari connection acquisition, validation and lifetime. Migration V023 adds tenant-leading indexes for high-frequency operational, notification, session, recording and enrollment queries.

The `MANUAL` finance provider is explicitly an operator-attested settlement workflow, not an online payment gateway. Recording a payment requires a settlement reference and explicit confirmation that funds have settled; reference reuse is blocked by a tenant/provider database uniqueness index. The provider does not report manual refunds as successful. A production gateway still requires real authorization/capture, signed webhooks, idempotency and reconciliation tests. Provider-declared authorization/capture declines are represented by a committed `FAILED` payment row while the invoice and receipts remain unchanged; a controlled `502` response reports the provider failure without exposing provider-specific details. The finance failure-state regression test verifies both failure branches and the transaction's no-rollback policy. This covers explicit declines; network timeouts after a provider accepted a capture remain ambiguous and require a real gateway's idempotency and reconciliation workflow. Payment creation also locks the current tenant’s invoice row before checking the remaining balance. The concurrent invoice payment integration test races two 60-unit settlements against a 100-unit invoice and asserts that only one is captured, paid, and receipted.

Malware-scanner rejection now commits the terminal `ABORTED` upload state before returning the conflict response, so a rejected session cannot remain `UPLOADING` after its staging file has been deleted. The S3-compatible adapter configures 5-second connection timeout, 5-minute socket timeout, 10-minute attempt timeout, and 30-minute whole-call timeout, and closes its SDK client at shutdown. S3 startup also rejects non-HTTP(S) endpoints, blank buckets, and partially configured static credential pairs (it permits both credentials blank only when explicitly relying on the AWS default credential chain). Google Drive multipart upload is bounded at 30 minutes to avoid a short timeout on large content. These long upper bounds accommodate the configured multi-gigabyte upload limit; they are not latency SLOs. Upload completion registers transaction-completion compensation for the remote object: if metadata/audit persistence rolls back, the provider object is deleted immediately, and a durable `storage_cleanup_outbox` job is created if compensation fails. Successful commits remove the local staging file after commit; the upload cleanup worker retries failed staging-file deletion and persists a `staging_cleaned_at` marker so already-cleaned sessions do not starve newer work in fixed-size batches. The CI unit tests exercise commit, rollback, provider-delete failure, and audit-failure paths. This protects handled transaction failures; a process crash in the narrow interval between provider acceptance and registering the completion callback remains a residual risk that should be covered by provider reconciliation/production restore drills.

## Security and isolation

Existing tenant-isolation integration tests remain mandatory. The 0.15 gate additionally scans for response-level credential exposure and development-only production defaults. Any warning must be reviewed before declaring a production candidate.

## Restore drill

A production-like PostgreSQL instance must be backed up with `pg_dump --format=custom`, restored into a uniquely named disposable database, and checked for tenant, membership, and successful Flyway-migration readability before the release can progress to 0.16. The script requires `RESTORE_TARGET_IS_DISPOSABLE=true`, refuses source/target database identity collisions and backup-file overwrites, uses restrictive backup-file permissions, and stops on restore errors. Never point the restore target at a production database; `pg_restore --clean` intentionally removes conflicting target objects.
