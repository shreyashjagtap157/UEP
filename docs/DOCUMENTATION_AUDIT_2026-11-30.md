# UEP Documentation Audit — 2026-11-30

Scope: documentation-only audit performed through a connector-based repository scan on 2026-11-30. No build, test, migration, or deployment was executed by this audit. Observations come from the repository's own documentation, commit history, and CI records referenced by documentation, as observed on this date. This audit does not constitute acceptance evidence.

## Purpose

UEP (Universal Education, Training and Learning Operations Platform) is a web-first, API-first, multi-tenant education and training operations platform: Spring Boot 4.1.x control plane on Java 21 (apps/platform-server), React + TypeScript web client (apps/web), Maven 3.9+, Node 22.22.0+, PostgreSQL 18 (SQLite default locally), optional Keycloak 26.8.2 OIDC, optional Valkey 9.1.x. First-party code is proprietary; entitlements and limits govern commercial capability.

## Release position (from README, 2026-11-28 status)

- Release gate: NOT QUALIFIED FOR PRODUCTION. Source baseline b5d7034, version 0.15.0.0-SNAPSHOT. PR #38 merged 23 Nov 2026 (merge commit 6b4dc16f).
- Exact-head CI run 46112848647 (UEP CI #1385) completed 7/7 jobs: Windows Real + Offline Demo browser acceptance, PostgreSQL 17.11/18.4 validation, ARM64 API image smoke, certificate-validated TLS, packaged-server health smoke. These are GitHub-runner results, explicitly not target-workstation acceptance or production deployment.
- Hosted staging is retired: Fly API machine stopped (Sydney), Fly Keycloak absent, Supabase UEP Free project paused/INACTIVE with no migrations applied; Fly manifests and the hosted-migration workflow were removed from main; Cloudflare Pages is documented for the static fixture demo only. main was observed unprotected.
- Local path: startuep.ps1 (Presentation default: Real + fixture-backed Offline Demo; SQLite default; PostgreSQL opt-in with separate Flyway migrator/runtime roles; Keycloak 26.8.2 opt-in via -IdentityProvider Keycloak; default LocalNative never starts Keycloak; launcher API token injected via the Node-side Vite proxy, never embedded in the browser bundle).

## Milestone scope implemented in source (from README)

- Through 0.15.0.0-SNAPSHOT: OIDC-backed multi-tenant identity, memberships, RBAC, branches, session revocation; flexible academic periods/programs; courses/subjects/modules; batches with concurrency-safe seat allocation; learner enrollments with exactly-one-target integrity; teacher/evaluator assignments; role-aware dashboards; PostgreSQL tenant-aware composite foreign keys; finite IANA-timezone recurrence with materialized occurrences and conflict detection; announcements with publication-time audience snapshots; transactional notification outbox (in-app inbox, optional SMTP, bounded retries, dead-letter visibility); universal Today dashboard; versioned learning resources; streamed/resumable uploads with SHA-256 verification; local/S3/Google Drive/Shared Drive storage adapters; visibility/download policies with release/expiry windows; immutable grade revisions with bounded teacher overrides; academic review cases; grading/review workspaces; stable grading/review APIs; LiveKit live classrooms with presence, attendance, moderation, low-bandwidth profiles; recording platform with Egress capture, storage adapters, retention, signed playback, watermarks.
- Milestones: 0.12 analytics and operations (tenant-scoped analytics, forecasting, bounded CSV exports); 0.13 advanced academic platform (outcomes, competencies, learning paths, credentials, mentoring, surveys); 0.14 integration platform (API credentials, signed webhooks, OIDC federation, OneRoster 1.2 CSV, QTI 3.0, external storage/notification adapters); 0.15 reliability and performance qualification (load probes, indexes, pool bounds, backup/restore drills, tenant-isolation checks, security/configuration qualification).

## Observed activity (commit history, 2026-11-29)

- 9defb7a fix(security): enforce OIDC audience and tenant context
- febbbf3 docs: record local Keycloak audience acceptance
- 6d734fa test(identity): fix JWT fixture and document realm update
- Additional same-day commits: validate local Keycloak API audience and tenant; record verified native Keycloak CI acceptance; isolate Java 21 backend and Keycloak JDK 25.

## Documentation inventory (code search, path:docs, 55 matches; principal entries)

- docs/README.md, docs/VERSIONING.md, docs/MASTER_IMPLEMENTATION_PLAN.md, docs/IMPLEMENTATION_STATUS.md, docs/QUALIFICATION_0.15.md, docs/FRONTEND_DESIGN_SYSTEM.md, docs/DEMO_READINESS_AUDIT.md, docs/DEMO_READY_CHECKLIST.md, docs/DEMO_INTERACTION_MATRIX.md, docs/CLOUDFLARE_DEMO_DEPLOY.md.
- Architecture: ACADEMIC_CORE, ASSESSMENT_CORE, LEARNING_CONTENT, LIVE_LEARNING, RECORDING_PLATFORM, TENANCY_AND_SECURITY, INTEGRATION_PLATFORM, NATIVE_CLIENT_SCOPE, FOUNDATION_STATUS.
- ADRs: 0001 modular monolith, 0002 commercial entitlements, 0004 flexible academic core, 0008 assignments and gradebook, 0011 analytics and operations.
- Operations: LOCAL_NATIVE_WINDOWS, IDENTITY_BOOTSTRAP, FLY_SUPABASE_STAGING (retired hosting record), OCI_CLOUDFLARE_STAGING; commercial: LICENSING_ARCHITECTURE, OFFLINE_LICENSE_FORMAT.

## Observations and recommended documentation actions

1. The README's 2026-11-28 status block is the newest top-level status; the historical 2026-11-03 snapshot is retained above it. Consider collapsing the superseded snapshot into docs/operations or a history file to keep one current source of truth, consistent with the repository's own documentation discipline.
2. README records that main was observed unprotected; either enable required checks or record the intentional unprotected state, so governance documentation matches live settings.
3. LocalNative Windows runtime still requires acceptance testing on the target workstation (per README); LOCAL_NATIVE_WINDOWS_TEST_PROMPT.md is the referenced qualification path — record actual browser/API/database evidence there when run.
4. PostgreSQL and SQLite modes have separate evidence boundaries (per README); keep qualification records per mode rather than merging results.
5. Version 0.15.0.0-SNAPSHOT intentionally remains a snapshot pending release gates; ensure QUALIFICATION_0.15.md stays synchronized with the master plan's gate list when gates complete.
