# Changelog

## Unreleased — 2026-11-29

### Fixed
- made root `startuep.ps1` a thin compatibility wrapper; retained `LocalNative` as the default and replaced retired implicit Keycloak startup/default credentials with an explicit generated-credential `-IdentityProvider Keycloak` workflow;
- strengthened native-launcher static verification to assert option forwarding and reject legacy Keycloak startup/credential markers.

### Added
- added an isolated local Keycloak 26.8.2 realm with one PKCE-only public client, environment-substituted owner password, fixed tenant claim, native Windows startup and local credential helper;
- added the mutually exclusive `local-keycloak` backend profile, database-backed owner/role bootstrap, OIDC browser test and CI acceptance path;
- corrected first-run Keycloak state migration to add missing credential properties safely under PowerShell strict mode;
- separated the exact Java 21 preview backend toolchain from Keycloak's JDK 25 runtime and made backend build-readiness fail fast on compilation errors;
- validated local Keycloak access tokens against the dedicated `uep-api` audience, exact issuer/time claims and reserved tenant; added validator and live-browser claim regressions;
- corrected JWT test fixtures to include required JOSE headers and documented the safe audience-mapper update for existing local Keycloak realms;

### Documentation and traceability
- reconciled implementation status with merged PR #38, dark-first semantic tokens, Offline Demo persona/session boundaries, SQLite-default local topology and current CI;
- corrected retired hosted-deployment records and added a messaging source-to-spec traceability audit;
- added SMTP email-worker integration coverage for successful submission, persisted retry/backoff, redacted errors and dead-lettering.

### Verification
- [UEP CI #1385](https://github.com/shreyashjagtap157/UEP/actions/runs/46112848647) completed **7/7 jobs successfully** on source commit [`b5d7034`](https://github.com/shreyashjagtap157/UEP/commit/b5d7034f13d83022115121c4b21848e68ed91a54). The docs-only commit containing this entry has its own subsequent CI run.
- [UEP CI #1392](https://github.com/shreyashjagtap157/UEP/actions/runs/46256768952) completed **7/7 jobs successfully** on exact source commit [`586e197`](https://github.com/shreyashjagtap157/UEP/commit/586e197c553dff5ca5622b29fcd800e327e39e95). This includes native Windows Keycloak startup and OIDC Authorization Code + PKCE browser qualification, LocalNative/Offline Demo browser regression, PostgreSQL 17.11/18.4 backend qualification, API and Keycloak OCI ARM64 smoke tests, vulnerability scan and repository-policy checks.
- [UEP CI #1395](https://github.com/shreyashjagtap157/UEP/actions/runs/46260590496) completed **7/7 jobs successfully** on exact source commit [`6d734fa`](https://github.com/shreyashjagtap157/UEP/commit/6d734fad8d2f582d59d39c10b74f19e087faa1a8). This includes live Windows Keycloak OIDC audience/tenant validation, LocalNative and Offline Demo browser regression, both PostgreSQL matrices through packaged-server health, API and Keycloak OCI ARM64 smoke, repository policy and vulnerability scan.



## Historical unreleased work — 2026-11-02 (superseded deployment proposal)

### Deployment preparation
- the original proposal was to establish Cloudflare Pages + Fly.io (Spring Boot API and Keycloak) + Supabase PostgreSQL as a staging target. This proposal was subsequently retired; it is not the current deployment architecture and must not be followed;
- switch the one-shot Flyway migration workflow and static trust-boundary verifier to the dedicated supabase-database-migrations GitHub Environment;
- prepare Singapore Fly app configuration with Flyway disabled in the API runtime, HTTPS health checks, and upload/live-media features disabled until their external dependencies and cost boundaries are qualified.

### Added
- durable scheduled-announcement publication and expiry retry state with bounded exponential backoff, terminal dead-lettering after 12 attempts, and authorized tenant/branch-scoped failure inspection and replay;
- regression coverage for announcement audience resolution at publication time, dead-letter exclusion/replay authorization, retry-state reset, and per-item worker isolation so one invalid item does not stop later due work.

### Fixed
- persist only sanitized exception categories for SMTP delivery and webhook event fan-out failures; redact provider/worker operational logs so raw transport exceptions, callback URLs, query credentials and provider details are not written to logs or retry-state columns;
- restore announcement integration fixtures and correct retry timing/type-cleanup assertions.
- enforce safe failure-category persistence inside the notification outbox entity itself, so future callers cannot bypass the worker's redaction policy; add a direct model regression and static qualification check.
- enforce the same safe-category boundary in webhook delivery and subscription entities while preserving bounded HTTP-status and known operational categories; add direct model regressions for both persistence paths.

### Verification
- GitHub Actions [UEP CI run #935](https://github.com/shreyashjagtap157/UEP/actions/runs/41406036125) passed all six jobs on source commit `a29485b7b73f522a553a94e769a8318d5b774702`.
- GitHub Actions [UEP CI run #936](https://github.com/shreyashjagtap157/UEP/actions/runs/41424440276) passed all six jobs on documentation-only commit `8132e74b135c23a6e0b67c2870f72d54ba351dcb`; the executable source was unchanged from the #935 baseline.
- GitHub Actions [UEP CI run #939](https://github.com/shreyashjagtap157/UEP/actions/runs/41425009098) is running on the current source commit `e6acf6d4d80c057b5f601fcb4c637ee586b15847`. Web, repository-policy/qualification, vulnerability-scan and Keycloak-container jobs have passed; both backend Maven verification and DB checks passed; backend ARM64 image smoke and packaged-server health smoke are not yet terminal.
- GitHub Actions [UEP CI run #932](https://github.com/shreyashjagtap157/UEP/actions/runs/41404638692) passed all six jobs on the announcement fixture restoration commit.

## 0.15.0.0 — Reliability and Performance Qualification

Hardening milestone covering repeatable load probes, database indexes, connection-pool bounds, backup/restore drill tooling, tenant-isolation checks, and security/configuration qualification. (Tracked by the milestone gate in `docs/QUALIFICATION_0.15.md`.)

## Earlier unreleased work — 2026-10-26

### Added
- durable per-recipient messaging receipts with monotonic PENDING → DELIVERED → READ transitions, participant-scoped visibility, and sender inspection of delivery/read state;
- documented the distinction between application-level delivery receipts and external email/push provider delivery; added participant/tenant receipt-visibility regressions;
- tenant-scoped messaging policy controls for enablement, student-to-student restrictions, retention periods, message send limits and report rate limits;
- atomic PostgreSQL-backed per-membership message/report rate windows and a scheduled batch retention worker that preserves reported evidence until its longer retention period expires;
- messaging block/unblock flows, report submission and moderator resolution/redaction with immutable reported-content evidence snapshots;
- paginated conversation/message/report APIs, caller-specific unread counts, durable recipient notification intents, and an administrator policy panel;
- forward-only V037–V041 migrations for block integrity, reports/moderation, report evidence snapshots, tenant policy/rate windows, and default policy seeding for newly created tenants.
- forward-only V036 database constraints that require messaging conversation creators and participants to belong to the same tenant, and require each message sender to be a participant in its conversation;
- PostgreSQL integration tests for cross-tenant integrity, nonparticipant sends, valid tenant-scoped writes, and messaging API error responses.

### Fixed
- resolved the messaging participant repository's invalid Spring Data derived sort path through the embedded primary key, restoring Spring application startup;
- mapped inactive and cross-tenant membership failures to stable messaging API 403/404 responses without leaking identity-module exception details;
- documented the latest green backend, migration, packaged-server smoke, web, policy, and dependency-scan evidence.


## 0.15.0.0-SNAPSHOT — 2026-10-25

### Added
- local, browser-only demonstration workspaces for student, teacher, institution client, product developer, platform administrator, guardian, exam controller, finance administrator, teaching assistant, evaluator, mentor, support, and auditor personas;
- shared local demo state with same-tab/cross-tab updates and a reset-to-seed workflow;
- cross-persona assignment submission, course-scoped grading, attendance updates, product publishing, and synthetic-data reporting;
- native Node test coverage for assignment/grade propagation, attendance persistence, persona submission scope, rejected mutations, duplicate-title activity isolation, schedule/attendance enrollment and organization isolation, and dataset reset;
- stable record identifiers on new local activity events so assignment/result feeds can verify submission, learner, course, organization, and product relationships;
- deterministic advanced grade-policy calculation supporting drop-lowest, best-of-N, extra-credit, minimum-completion, weight renormalization, validation, and configurable rounding without changing the existing default gradebook behavior.

### Fixed
- renumbered the newer learning/mastery integrity migration to V032 to preserve the existing V029 storage-cleanup migration and enforce unique Flyway versions; added a static uniqueness gate;
- tightened staff and client submission, schedule, attendance, learner roster, catalog and invoice queries to active same-organization learners enrolled in each course; unpublished-course academic records are hidden from learner-facing queries and mutation paths; guardian/mentor learner links now enforce the active identity and organization relationship; exam-controller access requires the exact assigned exam session and matching course;
- blocked exam-linked records from the generic student assignment-submit action, kept exam schedules exclusive to exam controllers, made grading reject cross-organization learners, and prevented new attempts after an exam session is completed or cancelled;
- made local product draft IDs collision-safe when multiple products are created within the same clock millisecond;
- replaced activity-title-only ownership inference with stable submission identity checks and ambiguity-safe exact-title handling for legacy assignment, grade, attendance, progress, organization-action, course-publication and product events; ambiguous duplicate display titles are hidden rather than inferred;
- revalidate local demo identities on fresh sign-in and session restore, and revoke open demo sessions when a shared-state account becomes inactive;
- make the scheduled storage-cleanup poller configurable (enabled by default) and disable it only in its targeted integration test to prevent scheduler races from affecting deterministic worker assertions;
- corrected the pending notification-outbox index to use columns actually present in the schema;
- added forward-only V026/V027 migrations for the live-class batch scope and schedule recurrence column type expected by JPA;
- removed the API-credential authorization package cycle through a narrow security-owned authorization port;
- upgraded affected Maven dependency baselines and made OSV scan the resolved Maven SBOM plus the npm lockfile rather than relying on dependency re-resolution of the POM.

### Demo boundary
- local demonstration accounts use synthetic identities and browser storage only; fresh sign-ins and restored sessions reject suspended users, and open sessions are revoked after a shared-state suspension. Profile selection is not production authentication, and backend authorization remains authoritative for production data and operations.
