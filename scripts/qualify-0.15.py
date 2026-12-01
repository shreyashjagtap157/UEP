#!/usr/bin/env python3
"""Static reliability/performance qualification for the 0.15 milestone."""
from __future__ import annotations
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
errors=[]; warnings=[]

def text(rel): return (ROOT/rel).read_text(encoding='utf-8')
version=(ROOT/'VERSION').read_text().strip()
if version != '0.15.0.0-SNAPSHOT': errors.append(f'VERSION is {version}, expected 0.15.0.0-SNAPSHOT')

# Flyway requires one migration per version; catch collisions before application startup.
migration_dir = ROOT / 'apps/platform-server/src/main/resources/db/migration'
migration_versions: dict[str, list[str]] = {}
for migration_path in migration_dir.glob('V*__*.sql'):
    version_prefix = migration_path.name.split('__', 1)[0]
    if not version_prefix.startswith('V') or not version_prefix[1:].isdigit() or not migration_path.name.endswith('.sql'):
        errors.append(f'invalid Flyway migration filename: {migration_path.name}')
        continue
    migration_versions.setdefault(version_prefix[1:], []).append(migration_path.name)
for migration_version, migration_names in sorted(migration_versions.items()):
    if len(migration_names) > 1:
        errors.append(f'duplicate Flyway migration version {migration_version}: {", ".join(sorted(migration_names))}')
app=text('apps/platform-server/src/main/resources/application.yaml')
for needle in ['maximum-pool-size:', 'connection-timeout:', 'max-lifetime:', 'platform:', 'security:']:
    if needle not in app: errors.append(f'application.yaml missing {needle}')
if 'enabled: ${EMAIL_NOTIFICATIONS_ENABLED:false}' not in app:
    errors.append('mail health must be tied to EMAIL_NOTIFICATIONS_ENABLED so optional SMTP cannot make disabled mail unhealthy')

# OCI API instances must never run Flyway as the restricted runtime database role.
oci_profile = text('apps/platform-server/src/main/resources/application-oci.yaml')
for required in ['spring:', '  flyway:', '    enabled: false']:
    if required not in oci_profile:
        errors.append(f'OCI runtime profile must set spring.flyway.enabled=false: {required}')
migration_runner = text('apps/platform-server/src/main/java/com/universalplatform/DatabaseMigrationRunner.java')
for required in [
    'UEP_DATABASE_MIGRATION_JDBC_URL',
    'UEP_DATABASE_MIGRATION_USERNAME',
    'UEP_DATABASE_MIGRATION_PASSWORD',
    'UEP_DATABASE_RUNTIME_USERNAME',
    'flyway.migrate()',
    'flyway.validate()',
]:
    if required not in migration_runner:
        errors.append(f'OCI migration path is missing the explicit least-privilege migration contract: {required}')

guard = text('apps/platform-server/src/main/java/com/universalplatform/security/ProductionSecretGuard.java')
required_guard_contract = [
    'validateProductionSecrets(environment)',
    '"spring.datasource.password"',
    '"platform.recording.playback-secret"',
    '"platform.integrations.secret-key"',
    '"platform.live-learning.livekit.api-key"',
    '"platform.live-learning.livekit.api-secret"',
    'value == null || value.isBlank()',
    'value.equals(devDefault)',
    'value.trim().length() < minimumLength',
    'cannot be enabled with the prod/production Spring profile',
]
for required in required_guard_contract:
    if required not in guard:
        errors.append(f'ProductionSecretGuard is missing fail-closed validation: {required}')
if not (ROOT / 'apps/platform-server/src/test/java/com/universalplatform/security/ProductionSecretGuardTest.java').exists():
    errors.append('missing ProductionSecretGuard regression tests')

# Local OIDC development is a distinct, explicit profile; it must not leak into local-native or prod.
local_keycloak_profile = text('apps/platform-server/src/main/resources/application-local-keycloak.yaml')
for required in [
    'address: 127.0.0.1',
    'OIDC_ISSUER_URI:http://localhost:8081/realms/education',
    'OIDC_JWK_SET_URI:http://localhost:8081/realms/education/protocol/openid-connect/certs',
    'platform:',
    '  security:',
    '      audience: uep-api',
    '  background-workers:',
]:
    if required not in local_keycloak_profile:
        errors.append(f'local Keycloak profile is missing its loopback OIDC contract: {required}')
for required in [
    'local-native and local-keycloak are mutually exclusive identity profiles',
    'a local identity profile cannot be combined with the prod/production Spring profile',
]:
    if required not in guard:
        errors.append(f'ProductionSecretGuard does not protect local identity profiles: {required}')
local_keycloak_identity = text('apps/platform-server/src/main/java/com/universalplatform/identity/LocalKeycloakIdentityBootstrapper.java')
local_keycloak_tenant = text('apps/platform-server/src/main/java/com/universalplatform/tenancy/LocalKeycloakTenantBootstrapService.java')
for required in [
    '@Profile("local-keycloak")',
    'SystemRoleKey.ORGANIZATION_OWNER',
    'OWNER_SUBJECT',
    'OWNER_ASSIGNED_BY',
]:
    if required not in local_keycloak_identity:
        errors.append(f'local Keycloak identity bootstrap is incomplete: {required}')
if 'TENANT_ID' not in local_keycloak_tenant or 'refusing to remap OIDC claims' not in local_keycloak_tenant:
    errors.append('local Keycloak tenant bootstrap must pin and validate the mapped tenant ID')
local_keycloak_test = text('apps/platform-server/src/test/java/com/universalplatform/identity/LocalKeycloakIdentityBootstrapperIntegrationTest.java')
for required in [
    'localKeycloakProfileBootstrapsTheRealmOwnerIntoTheSameTenantAndRoleModel',
    'keycloakProfileDoesNotBootstrapTheLocalNativeOwner',
]:
    if required not in local_keycloak_test:
        errors.append(f'missing local Keycloak bootstrap integration test: {required}')
local_realm = __import__('json').loads(text('infra/keycloak/education-realm.json'))
local_client = next((client for client in local_realm.get('clients', []) if client.get('clientId') == 'platform-web'), None)
if local_realm.get('realm') != 'education' or local_client is None:
    errors.append('local Keycloak realm/client configuration is missing')
else:
    if len(local_realm.get('clients', [])) != 1:
        errors.append('local realm must not expose unused direct-grant bootstrap clients')
    if local_client.get('publicClient') is not True or local_client.get('standardFlowEnabled') is not True:
        errors.append('local Keycloak platform-web client must be public Authorization Code')
    if local_client.get('implicitFlowEnabled') is not False or local_client.get('directAccessGrantsEnabled') is not False:
        errors.append('local Keycloak platform-web must not enable implicit or password grants')
    if local_client.get('attributes', {}).get('pkce.code.challenge.method') != 'S256':
        errors.append('local Keycloak client must require PKCE S256')
    if local_client.get('attributes', {}).get('post.logout.redirect.uris') != '+':
        errors.append('local Keycloak client must allow its validated post-logout redirect URIs')
    owner = next((user for user in local_realm.get('users', []) if user.get('username') == 'uep-owner'), None)
    if owner is None or owner.get('credentials', [{}])[0].get('value') != '$' + '{UEP_LOCAL_KEYCLOAK_OWNER_PASSWORD}':
        errors.append('local Keycloak owner must use the generated environment-substituted password')
    if owner is None or owner.get('attributes', {}).get('tenant_id') != ['b1b2789e-9b87-4c9d-a6f7-6f5d7e8a1d44']:
        errors.append('local Keycloak owner tenant claim does not match the local backend bootstrap')

    audience_mapper = next((mapper for mapper in local_client.get('protocolMappers', [])
                            if mapper.get('protocolMapper') == 'oidc-audience-mapper'
                            and mapper.get('name') == 'uep-api-audience'), None)
    if audience_mapper is None:
        errors.append('local Keycloak access tokens must include the dedicated UEP API audience mapper')
    else:
        audience_config = audience_mapper.get('config', {})
        if audience_config.get('included.custom.audience') != 'uep-api':
            errors.append('local Keycloak audience mapper must target uep-api')
        if audience_config.get('access.token.claim') != 'true' or audience_config.get('id.token.claim') != 'false':
            errors.append('UEP API audience must be emitted in access tokens only')

local_jwt_decoder = text('apps/platform-server/src/main/java/com/universalplatform/security/LocalKeycloakJwtDecoderConfiguration.java')
for required in [
    '@Profile("local-keycloak")',
    'NimbusJwtDecoder.withJwkSetUri',
    'JwtValidators.createDefaultWithIssuer',
    'DelegatingOAuth2TokenValidator',
    'jwt.getAudience().contains(expectedAudience)',
    'LocalKeycloakTenantBootstrapService.TENANT_ID.toString()',
]:
    if required not in local_jwt_decoder:
        errors.append(f'local Keycloak JWT decoder is missing required issuer/audience/tenant validation: {required}')
local_jwt_test = text('apps/platform-server/src/test/java/com/universalplatform/security/LocalKeycloakJwtDecoderConfigurationTest.java')
for required in [
    'acceptsTokensForTheExpectedApiAudienceAndLocalTenant',
    'rejectsTokensForAnotherAudience',
    'rejectsTokensForAnotherTenant',
    'rejectsTokensFromAnotherIssuer',
]:
    if required not in local_jwt_test:
        errors.append(f'missing local Keycloak JWT validator regression: {required}')

# Standard OIDC applies the same API audience contract outside local identity profiles.
application_config = text('apps/platform-server/src/main/resources/application.yaml')
if 'audience: ${OIDC_AUDIENCE:uep-api}' not in application_config:
    errors.append('standard OIDC resource server must configure OIDC_AUDIENCE')
if 'OIDC_AUDIENCE must be a nonblank API audience' not in guard:
    errors.append('ProductionSecretGuard must require the production OIDC API audience')
standard_oidc_decoder = text('apps/platform-server/src/main/java/com/universalplatform/security/OidcJwtDecoderConfiguration.java')
for required in [
    '@Profile("!local-native & !local-keycloak")',
    'NimbusJwtDecoder.withJwkSetUri',
    'JwtValidators.createDefaultWithIssuer',
    'jwt.getAudience().contains(expectedAudience)',
]:
    if required not in standard_oidc_decoder:
        errors.append(f'standard OIDC decoder is missing API audience enforcement: {required}')
standard_oidc_test = text('apps/platform-server/src/test/java/com/universalplatform/security/OidcJwtDecoderConfigurationTest.java')
for required in [
    'acceptsTokensForTheExpectedApiAudience',
    'rejectsTokensForAnotherAudience',
    'rejectsTokensWithoutAnAudience',
    'rejectsTokensFromAnotherIssuer',
]:
    if required not in standard_oidc_test:
        errors.append(f'missing standard OIDC audience validator regression: {required}')

tenant_filter = text('apps/platform-server/src/main/java/com/universalplatform/security/JwtTenantContextFilter.java')
for required in [
    'authentication.getPrincipal()',
    'parseTenantIdClaim',
    'catch (IllegalArgumentException invalidTenantClaim)',
    'finally',
]:
    if required not in tenant_filter:
        errors.append(f'JWT tenant context filter must fail closed and clear scoped state: {required}')
tenant_filter_test = text('apps/platform-server/src/test/java/com/universalplatform/security/JwtTenantContextFilterTest.java')
for required in [
    'establishesAndClearsTenantContextForValidJwt',
    'allowsTenantlessJwtToReachPlatformScopedAuthorization',
    'rejectsTenantlessJwtWithoutPlatformSuperAdminRole',
    'rejectsMalformedTenantClaimBeforeContinuingTheChain',
    'doesNotTranslateDownstreamIllegalArgumentIntoTenantFailure',
    'resolvesTenantFromApiCredentialPrincipal',
]:
    if required not in tenant_filter_test:
        errors.append(f'missing tenant-context filter regression: {required}')
if 'TENANT_CONTEXT_REQUIRED' not in tenant_filter_test:
    errors.append('malformed tenant claims must preserve the structured tenant-context error contract')

staging_realm = __import__('json').loads(text('infra/keycloak/education-realm-staging.json'))
staging_client = next((client for client in staging_realm.get('clients', []) if client.get('clientId') == 'platform-web'), None)
staging_audience_mapper = next((mapper for mapper in staging_client.get('protocolMappers', [])
                                if mapper.get('name') == 'uep-api-audience'
                                and mapper.get('protocolMapper') == 'oidc-audience-mapper'), None) if staging_client else None
if staging_audience_mapper is None:
    errors.append('staging Keycloak realm must emit the UEP API audience')
elif staging_audience_mapper.get('config', {}).get('included.custom.audience') != 'uep-api':
    errors.append('staging Keycloak realm must target the uep-api audience')

local_keycloak_browser_test = text('apps/web/test/native/real-keycloak.native.spec.ts')
for required in [
    "code_challenge_method')).toBe('S256')",
    "code_challenge')).toMatch(",
    "response_type')).toBe('code')",
    'Organization Owner',
    "audiences).toContain('uep-api')",
    "tokenClaims.tenant_id).toBe('b1b2789e-9b87-4c9d-a6f7-6f5d7e8a1d44')",
]:
    if required not in local_keycloak_browser_test:
        errors.append(f'missing Keycloak OIDC browser acceptance assertion: {required}')
launcher = text('scripts/Start-UEP.ps1')
if 'keycloak-26.8.2.zip' not in launcher or '321ffee62ec28fab18fe885d8cd62cc814edce72a35cd062dc81b504c1a406b3' not in launcher:
    errors.append('local Keycloak installer must pin and verify the official 26.8.2 archive SHA-256')
for required in [
    'JAVA_HOME_21_X64',
    'if ($javaMajor -ne 21 -or $javaMajor -ne $javacMajor)',
    'JAVA_HOME_25_X64',
    'newer JDKs are not compatible',
    'BUILD FAILURE',
    'APPLICATION FAILED TO START',
]:
    if required not in launcher:
        errors.append(f'local Keycloak must keep Java 21 preview compilation separate from its JDK 25 runtime: {required}')
if "set-default: false" not in text('.github/workflows/ci.yml')[text('.github/workflows/ci.yml').find("java-version: '25'") - 200:text('.github/workflows/ci.yml').find("java-version: '25'") + 200]:
    errors.append('the Windows OIDC CI setup must install JDK 25 without overriding the JDK 21 default toolchain')
for required in [
    'Add-Member -NotePropertyName KeycloakAdminPassword',
    'Add-Member -NotePropertyName KeycloakOwnerPassword',
]:
    if required not in launcher:
        errors.append(f'Keycloak first-run state migration must add missing credential properties safely: {required}')

# The destructive restore drill must protect its source and require explicit disposable-target consent.
restore_script = text('scripts/backup-restore-drill.sh')
required_restore_contract = [
    'RESTORE_TARGET_IS_DISPOSABLE',
    '[[ "$RESTORE_TARGET_IS_DISPOSABLE" != "true" ]]',
    'source_database" == "$restore_database"',
    'source_identity" == "$restore_identity"',
    'if [[ -e "$BACKUP_FILE"',
    'pg_restore --exit-on-error --clean --if-exists',
    "SELECT count(*) FROM flyway_schema_history WHERE success;",
]
for required in required_restore_contract:
    if required not in restore_script:
        errors.append(f'backup/restore drill is missing safety check: {required}')

if not (ROOT / 'scripts/test-backup-restore-drill.sh').exists():
    errors.append('missing backup/restore drill safety regression test')

# Webhook fan-out must be durable, idempotent, and processed independently of the source transaction.
required_webhook_files = [
    'apps/platform-server/src/main/resources/db/migration/V028__durable_webhook_event_outbox.sql',
    'apps/platform-server/src/main/java/com/universalplatform/integration/WebhookEventOutbox.java',
    'apps/platform-server/src/main/java/com/universalplatform/integration/WebhookEventOutboxService.java',
    'apps/platform-server/src/main/java/com/universalplatform/integration/WebhookEventFanoutWorker.java',
    'apps/platform-server/src/test/java/com/universalplatform/integration/WebhookEventOutboxIntegrationTest.java',
]
for rel in required_webhook_files:
    if not (ROOT / rel).exists():
        errors.append(f'missing durable webhook fan-out component: {rel}')

fanout_worker = text('apps/platform-server/src/main/java/com/universalplatform/integration/WebhookEventFanoutWorker.java')
delivery_worker = text('apps/platform-server/src/main/java/com/universalplatform/integration/WebhookWorker.java')
webhook_outbox_test = text('apps/platform-server/src/test/java/com/universalplatform/integration/WebhookEventOutboxIntegrationTest.java')
if 'fanout-initial-delay-ms:0' not in fanout_worker:
    errors.append('webhook fan-out scheduler must expose an initial-delay control for deterministic tests')
if 'poll-initial-delay-ms:0' not in delivery_worker:
    errors.append('webhook delivery scheduler must expose an initial-delay control for deterministic tests')
for required in ['platform.integrations.webhooks.poll-initial-delay-ms=3600000',
                 'platform.integrations.webhooks.fanout-initial-delay-ms=3600000']:
    if required not in webhook_outbox_test:
        errors.append(f'webhook outbox integration test must prevent scheduled-worker races: {required}')
listener = text('apps/platform-server/src/main/java/com/universalplatform/integration/WebhookNotificationListener.java')
if 'WebhookEventOutboxService' not in listener or 'outbox.enqueue(event)' not in listener:
    errors.append('WebhookNotificationListener must persist fan-out intent in the transactional outbox')

outbox_migration = text('apps/platform-server/src/main/resources/db/migration/V028__durable_webhook_event_outbox.sql')
if 'FOREIGN KEY (tenant_id, source_outbox_id)' not in outbox_migration:
    errors.append('V028 must constrain webhook fan-out to a source notification outbox row in the same tenant')

# Recording retention runs from a scheduled worker over detached JPA snapshots. Require an explicit
# transactional reload/save boundary and regression tests so provider deletion cannot leave READY rows forever.
recording_service = text('apps/platform-server/src/main/java/com/universalplatform/recording/RecordingService.java')
if '@Transactional\n    void purgeDue(Recording candidate)' not in recording_service:
    errors.append('recording retention purge must execute in a transaction')
if 'recordings.findByTenantIdAndId(candidate.tenantId(), candidate.id())' not in recording_service:
    errors.append('recording retention purge must reload its candidate inside the transaction')
if 'recordings.save(recording)' not in recording_service:
    errors.append('recording retention purge must persist the final deleted state')
if not (ROOT / 'apps/platform-server/src/test/java/com/universalplatform/recording/RecordingPurgeLifecycleTest.java').exists():
    errors.append('missing recording purge lifecycle regression tests')

# Direct recording reads must enforce the same active-batch boundary as list(), including at stream open.
for required in [
    'RecordingView get(UUID id) { return view(requireVisibleRecording(id)); }',
    'Recording r = requireVisibleRecording(id);',
    'private Recording requireVisibleRecording(UUID id)',
    'if (auth.has(PermissionKey.RECORDINGS_MANAGE)) return recording;',
    'if (!activeBatchIds.contains(recordingBatchId))',
]:
    if required not in recording_service:
        errors.append(f'recording detail/playback is missing batch-scope enforcement: {required}')
recording_access_test = text('apps/platform-server/src/test/java/com/universalplatform/recording/RecordingPurgeLifecycleTest.java')
for required in [
    'directReadPlaybackAndStreamEnforceActiveBatchVisibility',
    'recordingManagerCanReadAnyBatchRecordingWithinTheTenant',
    'Enrollment revocation after token issuance must stop playback at stream-open time',
]:
    if required not in recording_access_test:
        errors.append(f'missing recording authorization regression test: {required}')

# Learners can only enumerate published assessments assigned to active batches; question-bank authoring stays privileged.
assessment_service = text('apps/platform-server/src/main/java/com/universalplatform/assessment/AssessmentService.java')
assessment_repositories = text('apps/platform-server/src/main/java/com/universalplatform/assessment/AssessmentRepositories.java')
role_seeder = text('apps/platform-server/src/main/java/com/universalplatform/identity/DefaultRoleSeeder.java')
for required in [
    'assignedVersionIds(tid, batchIds)',
    'findAllByTenantIdAndStatusAndIdIn(tid, AssessmentStatus.PUBLISHED, assignedAssessmentIds, pageable)',
    'List<AssessmentVersion> visible = found.stream().filter(version -> assignedVersionIds.contains(version.id())).toList()',
]:
    if required not in assessment_service:
        errors.append(f'assessment catalog is missing published/assigned visibility enforcement: {required}')
for required in [
    'findAllByTenantIdAndStatusAndIdIn',
    'findAllByTenantIdAndIdIn',
    'findAllByTenantIdAndBatchIdIn',
]:
    if required not in assessment_repositories:
        errors.append(f'assessment repositories are missing scope query: {required}')
if 'PermissionKey.ASSESSMENTS_VIEW, PermissionKey.ASSESSMENTS_TAKE' not in role_seeder:
    errors.append('Student role must receive ASSESSMENTS_TAKE to start and submit assigned attempts')
if 'Set<PermissionKey> guardian = java.util.EnumSet.of(' not in role_seeder or 'role("Guardian", "Guardian identity with read-only academic visibility; learner data remains relationship-scoped.", guardian)' not in role_seeder:
    errors.append('Guardian permissions must stay separate from learner submission permissions')
assessment_access_test = text('apps/platform-server/src/test/java/com/universalplatform/assessment/AssessmentAccessScopeTest.java')
for required in [
    'learnerAssessmentListContainsOnlyPublishedAssessmentsAssignedToActiveBatches',
    'learnerWithoutActiveBatchAssignmentsSeesNoAssessments',
    'learnerCannotEnumerateAnUnassignedAssessmentVersions',
    'assessmentManagerRetainsTenantWideAssessmentCatalogAccess',
]:
    if required not in assessment_access_test:
        errors.append(f'missing assessment visibility regression test: {required}')
role_access_test = text('apps/platform-server/src/test/java/com/universalplatform/identity/DefaultRoleSeederPermissionTest.java')
if 'studentSystemRoleIncludesAssessmentTakingPermission' not in role_access_test:
    errors.append('missing Student/Guardian assessment permission regression test')
role_permission_migration = ROOT / 'apps/platform-server/src/main/resources/db/migration/V044__student_assessment_take_guardian_read_only.sql'
if not role_permission_migration.exists():
    errors.append('missing data migration for existing Student/Guardian permission rows')
else:
    migration_text = role_permission_migration.read_text(encoding='utf-8')
    for required in ["rd.system_key = 'STUDENT'", "SELECT rd.id, 'ASSESSMENTS_TAKE'", "rd.system_key = 'GUARDIAN'", "'ASSESSMENTS_TAKE'", "'ASSIGNMENTS_TAKE'", "'REVIEW_SUBMIT'", "'LIVE_CLASS_CHAT'"]:
        if required not in migration_text:
            errors.append(f'Student/Guardian permission migration is missing: {required}')

question_bank = text('apps/platform-server/src/main/java/com/universalplatform/questionbank/QuestionBankService.java')
question_bank_list_start = question_bank.find('public PageResult<QuestionView> list(')
question_bank_list_end = question_bank.find('@Transactional', question_bank_list_start + 1)
question_bank_list = question_bank[question_bank_list_start:question_bank_list_end] if question_bank_list_start >= 0 and question_bank_list_end > question_bank_list_start else ''
question_bank_versions_start = question_bank.find('public List<QuestionVersionView> versions(')
question_bank_versions_end = question_bank.find('@Override', question_bank_versions_start + 1)
question_bank_versions = question_bank[question_bank_versions_start:question_bank_versions_end] if question_bank_versions_start >= 0 and question_bank_versions_end > question_bank_versions_start else ''
if 'authorization.require(PermissionKey.ASSESSMENTS_MANAGE)' not in question_bank_list:
    errors.append('question-bank catalog reads must require assessment management permission')
if 'authorization.require(PermissionKey.ASSESSMENTS_MANAGE)' not in question_bank_versions:
    errors.append('question-version catalog reads must require assessment management permission')
if not (ROOT / 'apps/platform-server/src/test/java/com/universalplatform/questionbank/QuestionBankAccessScopeTest.java').exists():
    errors.append('missing question-bank access-control regression tests')
question_ui = text('apps/web/src/assessment/AssessmentWorkspace.tsx')
if "enabled: has(me, 'ASSESSMENTS_MANAGE')" not in question_ui or '{canManage && <section className="panel">' not in question_ui:
    errors.append('question bank UI must be absent for non-manager personas')

drive_storage = text('apps/platform-server/src/main/java/com/universalplatform/storage/GoogleDriveStorageAdapter.java')
if not re.search(r'statusCode\(\)\s*!=\s*404', drive_storage):
    errors.append('Google Drive deletes must treat already-missing objects as idempotently deleted')
for timeout_contract in [
    'connectTimeout(Duration.ofSeconds(5))',
    'timeout(Duration.ofMinutes(30))',
    'timeout(Duration.ofSeconds(15))',
]:
    if timeout_contract not in drive_storage:
        errors.append(f'Google Drive adapter is missing bounded HTTP timeout: {timeout_contract}')

s3_storage = text('apps/platform-server/src/main/java/com/universalplatform/storage/S3StorageAdapter.java')
for timeout_contract in [
    'connectionTimeout(Duration.ofSeconds(5))',
    'socketTimeout(Duration.ofMinutes(5))',
    'apiCallAttemptTimeout(Duration.ofMinutes(10))',
    'apiCallTimeout(Duration.ofMinutes(30))',
    '@PreDestroy',
    'client.close()',
]:
    if timeout_contract not in s3_storage:
        errors.append(f'S3 storage adapter is missing bounded lifecycle contract: {timeout_contract}')
if '<artifactId>apache-client</artifactId>' not in text('apps/platform-server/pom.xml'):
    errors.append('S3 storage adapter must declare the explicit Apache HTTP client dependency')

for required in [
    'accessKeyMissing != secretKeyMissing',
    'S3 endpoint must be an absolute HTTP(S) URI',
    'S3 bucket must be configured',
    'S3 access-key and secret-key must both be set or both be blank',
]:
    if required not in s3_storage:
        errors.append(f'S3 storage adapter is missing startup validation: {required}')
if not (ROOT / 'apps/platform-server/src/test/java/com/universalplatform/storage/S3StorageAdapterConfigurationTest.java').exists():
    errors.append('missing S3 endpoint/bucket/credential configuration regression tests')

# The smoke helper must use a valid nearest-rank percentile and enforce optional latency bounds.
load_probe = text('scripts/load-smoke.py')
for required in [
    'def percentile(sorted_values: list[float], quantile: float)',
    'math.ceil(quantile * len(sorted_values))',
    'if max_p95 is not None and p95 > max_p95',
    'if max_p99 is not None and p99 > max_p99',
]:
    if required not in load_probe:
        errors.append(f'load-smoke probe is missing a percentile/latency contract: {required}')

if not (ROOT / 'scripts/test-load-smoke.py').exists():
    errors.append('missing load-smoke percentile and HTTP status regression tests')

workflow = text('.github/workflows/ci.yml')
for runtime_contract in [
    'Start packaged server on a fresh database and run health smoke',
    'CREATE DATABASE education_platform_smoke OWNER education',
    'python3 scripts/load-smoke.py http://localhost:8080/actuator/health 30 6 2500 4000',
]:
    if runtime_contract not in workflow:
        errors.append(f'CI is missing packaged-server runtime smoke contract: {runtime_contract}')

# API credentials require explicit least-privilege permission scopes and never treat empty as unrestricted.
api_credential_service = text('apps/platform-server/src/main/java/com/universalplatform/security/ApiCredentialService.java')
authorization_service = text('apps/platform-server/src/main/java/com/universalplatform/identity/AuthorizationService.java')
integration_controller = text('apps/platform-server/src/main/java/com/universalplatform/integration/IntegrationController.java')
api_spec = text('docs/api/openapi.yaml')
web_integration = text('apps/web/src/integration/IntegrationWorkspace.tsx')
for required in [
    'At least one explicit API credential permission scope is required',
    'filter(c -> !scopeSet(c.scopes()).isEmpty())',
]:
    if required not in api_credential_service:
        errors.append(f'API credential service is missing empty-scope rejection: {required}')
if 'if (scopedCredential) result.removeIf' not in authorization_service:
    errors.append('authorization must intersect scoped-credential permissions even when the scope set is empty')
if '@NotEmpty Set<PermissionKey> scopes' not in integration_controller:
    errors.append('API credential endpoint must require a non-empty scope set')
if 'required: [membershipId, name, scopes]' not in api_spec or 'minItems: 1' not in api_spec:
    errors.append('OpenAPI API credential schema must require at least one scope')
if 'Select at least one explicit permission scope.' not in web_integration:
    errors.append('integration UI must prevent empty-scope credential creation')
if not (ROOT / 'apps/platform-server/src/test/java/com/universalplatform/identity/IdentityAuthorizationIntegrationTest.java').exists():
    errors.append('missing API credential explicit-scope regression tests')

if not (ROOT / 'apps/platform-server/src/test/java/com/universalplatform/security/ApiCredentialLastUsedConcurrencyIntegrationTest.java').exists():
    errors.append('missing concurrent API credential last-used update regression test')
credential_repository = text('apps/platform-server/src/main/java/com/universalplatform/security/ApiCredentialRepository.java')
if 'int touchLastUsedAt(' not in credential_repository:
    errors.append('API credential last-used metadata must update atomically without optimistic-lock contention')

# Malware rejection is a terminal state transition; throwing must not roll that transition back.
upload_service_for_rejection = text('apps/platform-server/src/main/java/com/universalplatform/content/UploadService.java')
if 'rollbackFor = {IOException.class, GeneralSecurityException.class}' not in upload_service_for_rejection:
    errors.append('upload finalization must roll back checked I/O and security failures')
if 'noRollbackFor = UploadRejectedException.class' not in upload_service_for_rejection:
    errors.append('malware rejection must commit the ABORTED upload state')
if not re.search(
        r'@Transactional\(rollbackFor = IOException\.class\)\s+UploadView initiate\(',
        upload_service_for_rejection):
    errors.append('upload initiation must roll back checked I/O failures')
if not re.search(
        r'@Transactional\(rollbackFor = IOException\.class,\s*noRollbackFor = ResponseStatusException\.class\)\s+UploadView append\(',
        upload_service_for_rejection):
    errors.append('upload append must roll back checked I/O while committing terminal conflict state')
if 'throw new UploadRejectedException("Upload rejected by malware scanner")' not in upload_service_for_rejection:
    errors.append('malware rejection must throw the non-rollback terminal exception')
if not (ROOT / 'apps/platform-server/src/main/java/com/universalplatform/content/UploadRejectedException.java').exists():
    errors.append('missing terminal upload rejection exception type')
if 'malwareRejectionCommitsTerminalAbortAndRemovesStagingFile' not in text('apps/platform-server/src/test/java/com/universalplatform/content/UploadFinalizationCompensationTest.java'):
    errors.append('missing malware rejection terminal-state regression test')

# Payment recording uses its dedicated permission separately from general finance management.
finance_service_for_auth = text('apps/platform-server/src/main/java/com/universalplatform/finance/FinanceService.java')
finance_ui_for_auth = text('apps/web/src/finance/FinanceWorkspace.tsx')
payment_method_start = finance_service_for_auth.find('PaymentView pay(UUID invoiceId,BigDecimal amount,String currency,String settlementReference,boolean settlementConfirmed)')
payment_method_end = finance_service_for_auth.find('@Transactional(readOnly=true) PageView<InvoiceView> listInvoices', payment_method_start)
payment_method = finance_service_for_auth[payment_method_start:payment_method_end] if payment_method_start >= 0 and payment_method_end > payment_method_start else ''
if 'auth.require(PermissionKey.PAYMENTS_MANAGE);' not in payment_method:
    errors.append('recording a payment must require PAYMENTS_MANAGE, not just FINANCE_MANAGE')
if 'requireForUpdate(invoiceId)' not in payment_method:
    errors.append('payment balance checks must use a locked tenant-scoped invoice row')
invoice_repository_for_payments = text('apps/platform-server/src/main/java/com/universalplatform/finance/InvoiceRepository.java')
if '@Lock(LockModeType.PESSIMISTIC_WRITE)' not in invoice_repository_for_payments or 'lockByTenantIdAndId' not in invoice_repository_for_payments:
    errors.append('payment creation must lock the invoice at the tenant/id boundary')
if not (ROOT / 'apps/platform-server/src/test/java/com/universalplatform/finance/ConcurrentInvoicePaymentIntegrationTest.java').exists():
    errors.append('missing concurrent invoice overpayment regression test')
if "const canManagePayments = me.permissions.includes('PAYMENTS_MANAGE')" not in finance_ui_for_auth:
    errors.append('finance UI must gate payment recording on PAYMENTS_MANAGE')

if not (ROOT / 'apps/platform-server/src/test/java/com/universalplatform/finance/FinancePaymentAuthorizationIntegrationTest.java').exists():
    errors.append('missing finance-vs-payment permission separation regression test')
finance_openapi = text('docs/api/openapi.yaml')
if 'required: [amount, currency, settlementReference, confirmSettlement]' not in finance_openapi:
    errors.append('OpenAPI must require settlement reference and confirmation for manual payments')
if 'Record an operator-verified manual settlement' not in finance_openapi:
    errors.append('OpenAPI must describe the manual settlement behavior rather than an online gateway capture')

# Manual payments represent operator-attested external settlement, not an implicit successful gateway.
manual_provider = text('apps/platform-server/src/main/java/com/universalplatform/finance/ManualPaymentProvider.java')
finance_service = text('apps/platform-server/src/main/java/com/universalplatform/finance/FinanceService.java')
finance_controller = text('apps/platform-server/src/main/java/com/universalplatform/finance/FinanceController.java')
payment_migration = text('apps/platform-server/src/main/resources/db/migration/V031__prevent_duplicate_manual_settlement_references.sql')
finance_ui = text('apps/web/src/finance/FinanceWorkspace.tsx')
for required in [
    'A valid external settlement reference is required',
    'Operator-verified manual settlement recorded',
    'not automated',
]:
    if required not in manual_provider:
        errors.append(f'MANUAL payment provider is missing an explicit settlement/refund guard: {required}')
if 'settlementReference' not in finance_service or 'Confirm that the funds have settled' not in finance_service:
    errors.append('finance service must require explicit settlement reference and confirmation')
if not re.search(r'@NotBlank\s+@Size\(\s*max\s*=\s*120\s*\)\s+String\s+settlementReference', finance_controller) or not re.search(r'@NotNull\s+@jakarta\.validation\.constraints\.AssertTrue\s+Boolean\s+confirmSettlement', finance_controller):
    errors.append('finance payment request must validate settlement evidence and confirmation')
if 'uq_payment_tenant_provider_reference' not in payment_migration:
    errors.append('duplicate external settlement references must be rejected per tenant/provider')
if not (ROOT / 'apps/platform-server/src/test/java/com/universalplatform/finance/ManualPaymentProviderTest.java').exists():
    errors.append('missing manual payment provider regression tests')
if 'No online payment gateway was contacted.' not in finance_ui:
    errors.append('finance UI must clearly identify manual settlement and avoid implying gateway capture')

payment_method_for_amount = finance_service_for_auth[finance_service_for_auth.find('PaymentView pay(UUID invoiceId'):finance_service_for_auth.find('@Transactional(readOnly=true) PageView<InvoiceView> listInvoices', finance_service_for_auth.find('PaymentView pay(UUID invoiceId'))]
if 'amount.scale()>2' not in payment_method_for_amount:
    errors.append('payment amounts with more than two decimal places must be rejected before provider invocation')
if 'subCentPaymentIsRejectedBeforeCreatingPaymentOrCallingProvider' not in text('apps/platform-server/src/test/java/com/universalplatform/finance/FinancePaymentFailureStateTest.java'):
    errors.append('missing sub-cent payment amount regression test')

# A provider-declared decline must leave a committed FAILED payment row, not roll the whole transaction back.
finance_service_failure = text('apps/platform-server/src/main/java/com/universalplatform/finance/FinanceService.java')
for required in [
    '@Transactional(noRollbackFor = PaymentProcessingException.class)',
    'throw new PaymentProcessingException("Payment authorization failed")',
    'throw new PaymentProcessingException("Payment capture failed")',
]:
    if required not in finance_service_failure:
        errors.append(f'finance provider failure handling is missing durable failure-state contract: {required}')
for rel in [
    'apps/platform-server/src/main/java/com/universalplatform/finance/PaymentProcessingException.java',
    'apps/platform-server/src/main/java/com/universalplatform/finance/FinanceApiExceptionHandler.java',
    'apps/platform-server/src/test/java/com/universalplatform/finance/FinancePaymentFailureStateTest.java',
]:
    if not (ROOT / rel).exists():
        errors.append(f'missing durable payment failure-state component/test: {rel}')

# Persisted webhook failures must use safe categories, not raw transport exceptions/URLs.
webhook_worker = text('apps/platform-server/src/main/java/com/universalplatform/integration/WebhookWorker.java')
for required in [
    'safeFailureMessage(e)',
    'Thread.currentThread().interrupt()',
    'Outbound endpoint validation failed',
    'HTTP transport error',
    'HTTP request timed out',
]:
    if required not in webhook_worker:
        errors.append(f'webhook worker is missing safe failure handling: {required}')
for rel in [
    'apps/platform-server/src/test/java/com/universalplatform/integration/WebhookWorkerFailureRedactionTest.java',
    'apps/platform-server/src/test/java/com/universalplatform/integration/WebhookWorkerTransactionIntegrationTest.java',
]:
    if not (ROOT / rel).exists():
        errors.append(f'missing webhook failure-redaction regression test: {rel}')

external_notification_service = text('apps/platform-server/src/main/java/com/universalplatform/integration/ExternalNotificationService.java')
for required in [
    'Thread.currentThread().interrupt()',
    'External notification delivery failed for tenant {} provider {} (failure type {})',
    'throw new IllegalStateException("External notification delivery failed");',
]:
    if required not in external_notification_service:
        errors.append(f'external notification failure handling is missing safe logging contract: {required}')
if 'throw new IllegalStateException("External notification delivery failed", x)' in external_notification_service:
    errors.append('external notification failures must not attach raw transport exceptions as logged causes')
if not (ROOT / 'apps/platform-server/src/test/java/com/universalplatform/integration/ExternalNotificationFailurePrivacyTest.java').exists():
    errors.append('missing external notification failure privacy regression test')

# Upload provider side effects must be compensated after rollback, with durable retry when delete fails.
storage_cleanup_worker = text('apps/platform-server/src/main/java/com/universalplatform/content/StorageCleanupWorker.java')
storage_cleanup_job = text('apps/platform-server/src/main/java/com/universalplatform/content/StorageCleanupJob.java')
storage_cleanup_repository = text('apps/platform-server/src/main/java/com/universalplatform/content/StorageCleanupRepository.java')
storage_cleanup_operations = text('apps/platform-server/src/main/java/com/universalplatform/content/StorageCleanupOperationsService.java')
storage_cleanup_controller = text('apps/platform-server/src/main/java/com/universalplatform/content/StorageCleanupOperationsController.java')
storage_cleanup_test = text('apps/platform-server/src/test/java/com/universalplatform/content/StorageCleanupWorkerIntegrationTest.java')
if '@ConditionalOnProperty(prefix = "platform.storage.cleanup", name = "enabled"' not in storage_cleanup_worker:
    errors.append('storage cleanup scheduler must support disabling the managed poller for deterministic integration tests')
if '"platform.storage.cleanup.enabled=false"' not in storage_cleanup_test:
    errors.append('storage cleanup worker integration tests must disable the managed background poller')
if 'enqueueWithinCurrentTransactionRollsBackWithCaller' not in storage_cleanup_test:
    errors.append('storage cleanup outbox must have a database integration test proving caller-transaction rollback and commit')
storage_cleanup_migration = text('apps/platform-server/src/main/resources/db/migration/V029__storage_cleanup_outbox.sql')
for required in [
    'CREATE TABLE storage_cleanup_outbox',
    'UNIQUE (tenant_id, provider, locator)',
]:
    if required not in storage_cleanup_migration:
        errors.append(f'storage cleanup migration is missing invariant: {required}')
required_cleanup_files = [
    'apps/platform-server/src/main/java/com/universalplatform/content/StorageCleanupJob.java',
    'apps/platform-server/src/main/java/com/universalplatform/content/StorageCleanupRepository.java',
    'apps/platform-server/src/main/java/com/universalplatform/content/StorageCleanupOutboxService.java',
    'apps/platform-server/src/main/java/com/universalplatform/content/StorageCleanupWorker.java',
    'apps/platform-server/src/main/java/com/universalplatform/content/StorageCleanupOperationsService.java',
    'apps/platform-server/src/main/java/com/universalplatform/content/StorageCleanupOperationsController.java',
    'apps/platform-server/src/test/java/com/universalplatform/content/StorageCleanupOperationsServiceTest.java',
    'apps/platform-server/src/test/java/com/universalplatform/content/UploadFinalizationCompensationTest.java',
    'apps/platform-server/src/test/java/com/universalplatform/content/StorageCleanupWorkerIntegrationTest.java',
]
for rel in required_cleanup_files:
    if not (ROOT / rel).exists():
        errors.append(f'missing storage cleanup component/test: {rel}')
storage_cleanup_entity = storage_cleanup_job
for required in ['MAX_ATTEMPTS = 12', 'deadLetteredAt', 'void requeue(Instant now)', 'safeFailureType']:
    if required not in storage_cleanup_entity:
        errors.append(f'storage cleanup entity is missing bounded dead-letter contract: {required}')
for required in [
    'job.deadLetteredAt is null', 'job.attemptCount < 12',
    'findTop100ByTenantIdAndDeletedAtIsNullAndDeadLetteredAtIsNotNullOrderByDeadLetteredAtAsc',
    'lockByTenantIdAndId', 'claimIfAvailable',
    'processingLeaseExpiresAt is null or job.processingLeaseExpiresAt <= :now',
    'THEN EXCLUDED.quota_reservation_id',
    'THEN EXCLUDED.object_key',
    'IS DISTINCT FROM (EXCLUDED.object_key, EXCLUDED.quota_reservation_id)',
]:
    if required not in storage_cleanup_repository:
        errors.append(f'storage cleanup repository is missing terminal/identity invariant: {required}')
for required in ['OPERATIONS_VIEW', 'OPERATIONS_MANAGE', 'scope.tenantWide()', 'STORAGE_CLEANUP_REQUEUED']:
    if required not in storage_cleanup_operations:
        errors.append(f'storage cleanup operations service is missing authorization/audit contract: {required}')
for required in ['/dead-letter', '/{id}/requeue']:
    if required not in storage_cleanup_controller:
        errors.append(f'storage cleanup controller is missing operations endpoint: {required}')
for required in [
    'claimTransaction.execute',
    'jobs.claimIfAvailable',
    'processingTransaction.executeWithoutResult',
    'failureTransaction.executeWithoutResult',
    'status.setRollbackOnly()',
    'job.failed(failureType, clock.instant())',
    'claimToken.equals(job.processingToken())',
    'Duration.ofMinutes(5)',
]:
    if required not in storage_cleanup_worker:
        errors.append(f'storage cleanup worker is missing independent retry persistence: {required}')
if 'reason.getClass().getSimpleName(), reason' in storage_cleanup_worker:
    errors.append('storage cleanup worker logs must not attach raw provider throwable details')
for required in [
    'ADD COLUMN dead_lettered_at timestamptz',
    'attempt_count >= 12',
    'dead_lettered_at IS NULL',
    'uq_storage_cleanup_pending_reservation',
    'processing_token uuid',
    'processing_lease_expires_at timestamptz',
]:
    if required not in text('apps/platform-server/src/main/resources/db/migration/V050__storage_cleanup_dead_letter_and_identity_guard.sql'):
        errors.append(f'V050 storage cleanup migration is missing: {required}')
for test_name in [
    'providerCleanupDeadLettersAfterTwelveFailuresAndCanBeRequeued',
    'enqueueRejectsAConflictingObjectIdentityForAnActiveLocator',
    'enqueueRejectsQuotaReservationReuseForAnotherPhysicalLocator',
    'enqueueAllowsANewObjectGenerationAfterThePreviousLocatorWasDeleted',
    'durableClaimLeaseExcludesConcurrentClaimsAndRecoversAfterExpiry',
]:
    if test_name not in storage_cleanup_test:
        errors.append(f'missing storage cleanup integration regression: {test_name}')
if 'IS DISTINCT FROM (EXCLUDED.object_key, EXCLUDED.quota_reservation_id)' not in storage_cleanup_repository:
    errors.append('cleanup enqueue must distinguish an idempotent duplicate from a new object generation')
if 'deletedAt()).isNotNull()' not in storage_cleanup_test:
    errors.append('duplicate enqueue must not reopen a completed provider deletion')
if 'Tenant-wide operations scope is required' not in storage_cleanup_operations:
    errors.append('storage cleanup recovery must reject branch-scoped operations identities')
storage_cleanup_operations_test = text('apps/platform-server/src/test/java/com/universalplatform/content/StorageCleanupOperationsServiceTest.java')
for test_name in [
    'deadLetterListingRequiresTenantWideOperationsScope',
    'branchScopedOperationsCannotInspectTenantWideStorageCleanupFailures',
    'requeueRequiresTenantWideManageScopeAndWritesAuditEvent',
    'requeueCannotResolveJobFromAnotherTenant',
]:
    if test_name not in storage_cleanup_operations_test:
        errors.append(f'missing storage cleanup operations authorization regression: {test_name}')
upload_initiation_service = text('apps/platform-server/src/main/java/com/universalplatform/content/UploadService.java')
upload_compensation_test = text('apps/platform-server/src/test/java/com/universalplatform/content/UploadFinalizationCompensationTest.java')
if 'registerInitiationStagingCompensation(tenant, id, path)' not in upload_initiation_service:
    errors.append('upload initiation must register filesystem compensation before transaction completion')
if 'afterCompletion(int completionStatus)' not in upload_initiation_service or 'Files.deleteIfExists(stagingPath)' not in upload_initiation_service:
    errors.append('upload initiation rollback must remove the pre-commit staging file')
if 'initiationRollbackRemovesStagingFileCreatedBeforeDatabaseCommit' not in upload_compensation_test:
    errors.append('missing upload initiation transaction rollback cleanup regression')

upload_append_service = upload_initiation_service
upload_corruption_tests = text('apps/platform-server/src/test/java/com/universalplatform/content/UploadFinalizationCompensationTest.java')
upload_staging_boundary_tests = text('apps/platform-server/src/test/java/com/universalplatform/content/UploadStorageBindingTest.java')
for required in [
    'realignIfStagingIsAheadOfCommittedOffset(path, u.receivedBytes)',
    'UPLOAD_ABORTED_STAGING_CORRUPTION',
    'noRollbackFor = ResponseStatusException.class',
    'UploadStatus.ABORTED',
]:
    if required not in upload_append_service:
        errors.append(f'upload append corruption handling is missing: {required}')
for test_name in [
    'truncatedStagingFileAbortsUploadReleasesQuotaAndReturnsConflict',
    'missingStagingFileAbortsUploadReleasesQuotaAndReturnsConflict',
]:
    if test_name not in upload_corruption_tests:
        errors.append(f'missing upload corruption lifecycle regression: {test_name}')
for test_name in [
    'stagingRealignmentTruncatesOnlyUncommittedTrailingBytes',
    'stagingRealignmentRejectsFilesShorterThanCommittedOffset',
    'stagingRealignmentRejectsMissingFiles',
]:
    if test_name not in upload_staging_boundary_tests:
        errors.append(f'missing staging realignment boundary regression: {test_name}')

staging_service = text('apps/platform-server/src/main/java/com/universalplatform/content/UploadStagingCleanupService.java')
if 'Propagation.REQUIRES_NEW' not in staging_service or 'staging_cleaned_at = CURRENT_TIMESTAMP' not in staging_service:
    errors.append('committed staging cleanup must persist its marker in a new transaction')

# Recording workers must drain candidate sets using stable keyset cursors rather than top-100 slices.
recording_repository = text('apps/platform-server/src/main/java/com/universalplatform/recording/RecordingRepository.java')
recording_worker = text('apps/platform-server/src/main/java/com/universalplatform/recording/RecordingWorker.java')
recording_worker_test = text('apps/platform-server/src/test/java/com/universalplatform/recording/RecordingWorkerKeysetPaginationTest.java')
for required in [
    'findProcessableAfter(',
    'findArchiveCandidatesAfter(',
    'findPurgeCandidatesAfter(',
    'order by r.requestedAt asc, r.id asc',
    'order by r.readyAt asc, r.id asc',
]:
    if required not in recording_repository:
        errors.append(f'recording repository is missing stable keyset query: {required}')
for required in [
    'findProcessableAfter(',
    'findArchiveCandidatesAfter(',
    'findPurgeCandidatesAfter(',
    'while (true)',
    'PageRequest.of(0, BATCH_SIZE)',
]:
    if required not in recording_worker:
        errors.append(f'recording worker is missing keyset pagination: {required}')
for stale in [
    'findTop100ByStatusInOrderByRequestedAtAsc(',
    'findTop100ByStatusInAndReadyAtBeforeOrderByReadyAtAsc(',
    'findTop100ByStatusInOrderByReadyAtAsc(',
]:
    if stale in recording_worker:
        errors.append(f'recording worker must not use starvation-prone top-100 query: {stale}')
for required_test in [
    'processVisitsEveryCandidateAcrossMoreThanTwoPages',
    'archiveVisitsEveryCandidateAcrossMoreThanTwoPages',
    'purgeVisitsEveryCandidateAcrossMoreThanTwoPages',
]:
    if required_test not in recording_worker_test:
        errors.append(f'missing recording worker keyset pagination regression: {required_test}')

# Notification outbox failures must be durably backed off outside a rollback-only materialization transaction.
notification_outbox_processor = text('apps/platform-server/src/main/java/com/universalplatform/notification/NotificationOutboxProcessor.java')
notification_outbox_test = text('apps/platform-server/src/test/java/com/universalplatform/notification/NotificationIntegrationTest.java')
for required in [
    'processingTransaction.executeWithoutResult',
    'failureTransaction.executeWithoutResult',
    'status.setRollbackOnly()',
    'event.failed(reason.getClass().getSimpleName()',
]:
    if required not in notification_outbox_processor:
        errors.append(f'notification outbox retry handling is missing: {required}')
if 'invalidOutboxEventPersistsRetryBackoffOutsideFailedProcessingTransaction' not in notification_outbox_test:
    errors.append('missing notification outbox poisoned-event retry persistence regression')

# SMTP delivery must exercise outbox -> delivery -> worker state transitions and stale poller safety.
notification_email_worker_test = text('apps/platform-server/src/test/java/com/universalplatform/notification/NotificationEmailWorkerIntegrationTest.java')
for required_test in [
    'sendsEmailAndPersistsSmtpAcceptance',
    'persistsRetryBackoffAndDeadLettersAfterEightFailedAttempts',
    'The post-lock check must preserve the new backoff',
    'must not resurrect the delivery',
]:
    if required_test not in notification_email_worker_test:
        errors.append(f'missing notification SMTP worker integration regression: {required_test}')

notification_email_worker = text('apps/platform-server/src/main/java/com/universalplatform/notification/NotificationEmailWorker.java')
for required_guard in [
    'delivery.status() == NotificationDeliveryStatus.DEAD_LETTERED',
    'delivery.attemptCount() >= NotificationDelivery.MAX_ATTEMPTS',
    'delivery.nextAttemptAt().isAfter(now)',
]:
    if required_guard not in notification_email_worker:
        errors.append(f'notification SMTP worker is missing post-lock eligibility check: {required_guard}')

# Scheduled announcement workers must isolate per-record failures so one bad row cannot stop the batch.
announcement_worker = text('apps/platform-server/src/main/java/com/universalplatform/communication/AnnouncementPublishingWorker.java')
announcement_worker_test = text('apps/platform-server/src/test/java/com/universalplatform/communication/AnnouncementPublishingWorkerTest.java')
if 'catch (RuntimeException failure)' not in announcement_worker:
    errors.append('announcement worker must isolate per-announcement publish/expiry failures')
for test_name in [
    'oneInvalidScheduledAnnouncementDoesNotBlockLaterDueAnnouncements',
    'oneInvalidExpiryDoesNotBlockLaterDueAnnouncements',
]:
    if test_name not in announcement_worker_test:
        errors.append(f'missing announcement worker batch-progress regression: {test_name}')

# Content-retention polling must not let a persistent oldest-page failure starve later resources.
content_repository = text('apps/platform-server/src/main/java/com/universalplatform/content/LearningResourceRepository.java')
content_worker = text('apps/platform-server/src/main/java/com/universalplatform/content/ContentRetentionWorker.java')
content_retention_test = text('apps/platform-server/src/test/java/com/universalplatform/content/ContentRetentionWorkerKeysetPaginationTest.java')
for required in [
    'findExpiredForPurgeAfter(',
    'order by r.expiresAt asc, r.id asc',
    'afterExpiresAt',
    'afterId',
]:
    if required not in content_repository:
        errors.append(f'content repository is missing retention keyset contract: {required}')
for required in [
    'findExpiredForPurgeAfter(',
    'while (true)',
    'PageRequest.of(0, RETENTION_BATCH_SIZE)',
    'FIRST_CURSOR',
    'FIRST_ID',
]:
    if required not in content_worker:
        errors.append(f'content retention worker is missing keyset pagination: {required}')
if 'findTop100ByExpiresAtBeforeAndPurgedAtIsNullOrderByExpiresAtAsc' in content_worker:
    errors.append('content retention worker must not use starvation-prone top-100 polling')
if 'retentionPollVisitsEveryResourceAcrossMoreThanTwoPages' not in content_retention_test:
    errors.append('missing content retention pagination regression beyond 100 resources')

# Tenant isolation gate: require tenant-leading indexes for the high-frequency 0.15 query paths.
required_indexes = {
    "ix_tenant_membership_tenant_status", "ix_enrollment_tenant_status_started",
    "ix_audit_event_tenant_occurred", "ix_notification_tenant_member_created",
    "ix_notification_outbox_available", "ix_platform_session_active",
    "ix_recording_lifecycle", "ix_live_class_session_status"
}
v023 = text('apps/platform-server/src/main/resources/db/migration/V023__reliability_performance_indexes.sql')
for index_name in sorted(required_indexes):
    if index_name not in v023:
        errors.append(f'V023 is missing required performance index {index_name}')
# Local-native logout must revoke the process-owned launcher session without exposing its token.
local_auth_filter = text('apps/platform-server/src/main/java/com/universalplatform/security/LocalDevelopmentAuthenticationFilter.java')
local_auth_controller = text('apps/platform-server/src/main/java/com/universalplatform/security/LocalDevelopmentSessionController.java')
local_auth_control = text('apps/platform-server/src/main/java/com/universalplatform/security/LocalDevelopmentSessionControl.java')
if 'sessionControl.isActive()' not in local_auth_filter or 'restart the native launcher to reconnect' not in local_auth_filter:
    errors.append('local-native authentication must reject a launcher token after explicit logout')
if '@PostMapping("/logout")' not in local_auth_controller or 'session.revoke(' not in local_auth_controller:
    errors.append('local-native logout endpoint must revoke only the authenticated current session')
if 'AtomicBoolean' not in local_auth_control or 'active.compareAndSet(true, false)' not in local_auth_control:
    errors.append('local-native session revocation must be monotonic and process-local')
local_web_app = text('apps/web/src/app/App.tsx')
local_web_api = text('apps/web/src/platform/api-core.ts')
if 'logoutLocalDevelopmentSession()' not in local_web_app or '/api/v1/local/session/logout' not in local_web_api:
    errors.append('Real local-native UI must call the authenticated local-session logout endpoint')
if 'Reconnect after restarting the launcher' not in local_web_app:
    errors.append('Real local-native signed-out state must explain how a fresh owner session is established')

# Local demo authentication must remain separate from the real OIDC identity query.
app_source = text('apps/web/src/app/App.tsx')
if 'queryFn: localMode ? fetchLocalCurrentIdentity : fetchCurrentIdentity' in app_source or 'fetchLocalCurrentIdentity' in app_source:
    errors.append('local demo must not reuse the mock identity through the main authenticated query')
if 'enabled: oidcAuthenticated && !localMode' not in app_source or 'if (localMode) return <LocalExperience />' not in app_source:
    errors.append('local demo must have an isolated entry point and disabled real-identity query')
if "nav.filter(item => item.visible && (!localMode || item.id === 'overview'))" in app_source or '{localMode ? (' in app_source:
    errors.append('unreachable local-mode dashboard branches should not remain in authenticated UI')

# Shared workspace exposes a grading action only for authorized teaching roles.
shared_dashboard = text('apps/web/src/dashboard/SpecialistLocalDashboard.tsx')
submission_panel_start = shared_dashboard.find('function SubmissionPanel(')
submission_panel_end = shared_dashboard.find('function MenteePanel(', submission_panel_start)
submission_panel = shared_dashboard[submission_panel_start:submission_panel_end] if submission_panel_start >= 0 and submission_panel_end > submission_panel_start else ''
if "profile.role === 'teacher' || profile.role === 'teaching-assistant' || profile.role === 'evaluator'" not in submission_panel:
    errors.append('teacher, teaching assistant, and evaluator must have role-authorized grade controls')
if 'onSubmit={submitAssignment}' not in shared_dashboard or 'function submitAssignment(' not in shared_dashboard:
    errors.append('student submission flow must be wired into the shared workspace')
if "case 'student': return 'Student learning workspace'" not in shared_dashboard:
    errors.append('every core persona must receive a meaningful shared-workspace heading')

# Every advertised local demo persona must be reachable through the sign-in registry.
local_accounts = text('apps/web/src/dashboard/localDemoAccounts.ts')
local_experience = text('apps/web/src/dashboard/LocalExperience.tsx')
specialist_dashboard = text('apps/web/src/dashboard/SpecialistLocalDashboard.tsx')
for required in [
    'export const demoAccounts: LocalAccount[] = DEMO_PROFILES.map(profile => ({',
    'familiarLoginAliases[profile.role] ?? profile.email',
]:
    if required not in local_accounts:
        errors.append(f'local demo registry is missing canonical identity wiring: {required}')
if 'SpecialistLocalDashboard profile={account.profile}' not in local_experience:
    errors.append('every local demo account must route to the common role-aware workspace')
if local_experience.count('activeUserForProfile(loadDemoState(), account.profile)') < 2:
    errors.append('fresh sign-in and restored sessions must both reject inactive demo accounts')
if 'This demo account is inactive.' not in local_experience:
    errors.append('inactive demo sign-in must explain the account status to the user')
if 'suspended demo profiles fail the centralized active-user guard' not in text('apps/web/test/LocalDemoStore.test.mjs'):
    errors.append('missing suspended-account identity regression test')
session_validation_start = local_experience.find('const validateSession = () => {')
session_validation_end = local_experience.find('const unsubscribe = subscribeDemoState(validateSession)', session_validation_start)
session_validation = local_experience[session_validation_start:session_validation_end] if session_validation_start >= 0 and session_validation_end > session_validation_start else ''
for required in [
    'activeUserForProfile(loadDemoState(), account.profile)',
    'clearStoredDemoAccount()',
    'setSessionNotice(',
    'setAccount(null)',
]:
    if required not in session_validation:
        errors.append(f'Demo session revocation callback is missing its fail-closed behavior: {required}')
if 'const unsubscribe = subscribeDemoState(validateSession)' not in local_experience or 'validateSession()' not in local_experience:
    errors.append('active Demo sessions must subscribe to shared-store changes and close the initial-read race')
if "sessionStorage.removeItem('uep-local-account')" not in local_experience:
    errors.append('Demo session revocation must clear the stored account when browser storage is available')
if "from './LocalDashboard'" in local_experience or 'from "./LocalDashboard"' in local_experience or 'LocalDemoWorkflowStore' in local_experience:
    errors.append('local demo entry point still splits roles across separate stores')
for role in ['student', 'teacher', 'client', 'developer', 'product-maintainer', 'admin', 'guardian', 'exam-controller', 'finance-admin', 'teaching-assistant', 'evaluator', 'mentor', 'support', 'auditor']:
    if f"'{role}'" not in specialist_dashboard:
        errors.append(f'missing shared dashboard scope for role: {role}')
if 'local demo sign-in exposes all fourteen canonical profiles through one shared workspace' not in text('apps/web/test/LocalDemoStore.test.mjs'):
    errors.append('missing regression test proving all fourteen profiles use the shared demo state')
local_demo_store = text('apps/web/src/dashboard/LocalDemoStore.ts')
if "actor.role !== 'product-maintainer'" not in local_demo_store:
    errors.append('product lifecycle mutations must be restricted to the Product Maintainer persona')
if "profile.role === 'product-maintainer'" not in specialist_dashboard:
    errors.append('Product Maintainer must have a dedicated role-scoped product workspace')
if 'Switch user' not in specialist_dashboard or "sessionStorage.removeItem('uep-local-account')" not in local_experience:
    errors.append('the authenticated Demo workspace must provide a working account-switch/sign-out path')
if 'Platform team' not in local_experience or 'Client & institution management' not in local_experience or 'Institution teaching & learning' not in local_experience:
    errors.append('the local sign-in selector must group all Demo personas by the three organizational constituencies')

# Student and guardian academic records must always be constrained by enrollment/course scope.
local_demo_store = text('apps/web/src/dashboard/LocalDemoStore.ts')
local_demo_tests = text('apps/web/test/LocalDemoStore.test.mjs')
if "item.studentId === profile.userId" not in local_demo_store or "enrolledCourseIds.has(item.courseId)" not in local_demo_store:
    errors.append('student submissions must be restricted to their own enrolled courses')
if "item.studentId === linkedLearner.id" not in local_demo_store or "enrolledCourseIds.has(item.courseId)" not in local_demo_store:
    errors.append('guardian submissions must be restricted to the linked learner enrollment')
if 'student, guardian and mentor submission lists exclude non-enrolled course records' not in local_demo_tests:
    errors.append('missing regression test for student/guardian enrollment-scoped submissions')
if "item.status === 'Assigned' && !item.examScheduleId" not in local_demo_store:
    errors.append('generic student assignment submission must not mutate dedicated exam records')
if 'export function submitDemoExam' not in local_demo_store or 'export function gradeDemoExamSubmission' not in local_demo_store:
    errors.append('dedicated exam submit and result workflows must be implemented in the shared store')
if "session.status !== 'Scheduled'" not in local_demo_store or "session.status === 'Cancelled'" not in local_demo_store:
    errors.append('exam attempts/results must respect scheduled, completed and cancelled session lifecycle')
if 'cancelled exam sessions must not publish results' not in local_demo_tests:
    errors.append('missing exam lifecycle regression for cancelled sessions')
local_specialist_for_exam = text('apps/web/src/dashboard/SpecialistLocalDashboard.tsx')
if 'Submit exam attempt' not in local_specialist_for_exam or 'Publish exam result (80%)' not in local_specialist_for_exam:
    errors.append('student and exam-controller dashboards must wire the dedicated exam workflows')
if 'exam attempts and results use the exact assigned exam session' not in local_demo_tests:
    errors.append('missing dedicated exam submit/result authorization regression')
if 'learner.organization !== user.organization' not in local_demo_store:
    errors.append('grading and attendance mutations must enforce the active instructor organization')
if 'item.submissionId !== undefined' not in local_demo_store or 'legacySubmissionMatches' not in local_demo_store:
    errors.append('activity timelines must use record identity instead of duplicate display titles')
if 'activity timelines bind repeated assignment titles to learner and submission identity' not in local_demo_tests:
    errors.append('missing duplicate-title activity isolation regression test')
if 'const legacyAttendanceMatches = (item: DemoActivity): boolean =>' not in local_demo_store:
    errors.append('legacy attendance events must be resolved through unique attendance records')
if 'const legacyProgressMatches = (item: DemoActivity): boolean =>' not in local_demo_store:
    errors.append('legacy progress events must be resolved through unique learner/course records')
if 'const legacyProductActivityMatches = (item: DemoActivity): boolean =>' not in local_demo_store:
    errors.append('legacy product activity must resolve to one exact product title')
if 'legacy product activity hides ambiguous duplicate product titles' not in local_demo_tests:
    errors.append('missing legacy product activity ambiguity regression')
if 'const candidates = state.organizationActions.filter(candidate =>' not in local_demo_store:
    errors.append('legacy organization-action events must be matched to one exact title and organization')
if 'const candidates = state.courses.filter(course => course.status === \'Published\'' not in local_demo_store:
    errors.append('legacy course-publication events must be matched to one exact published course title')
if 'legacy organization and course-published events hide ambiguous duplicate titles' not in local_demo_tests:
    errors.append('missing ambiguous legacy organization-action/course-publication regression')
for test_name in ['legacy attendance activity hides ambiguous duplicate learner and course titles', 'legacy learning-progress activity requires a unique learner and scoped course match']:
    if test_name not in local_demo_tests:
        errors.append(f'missing legacy activity ambiguity regression: {test_name}')

# Exam-controller access must be tied to an explicitly linked exam session, not merely its course.
local_demo_store = text('apps/web/src/dashboard/LocalDemoStore.ts')
if 'examScheduleId?: string' not in local_demo_store:
    errors.append('exam submissions must have an explicit exam session link')
if 'const session = item.examScheduleId ? assignedExamSessions.get(item.examScheduleId) : undefined' not in local_demo_store:
    errors.append('exam-controller submissions must resolve the exact assigned exam session')
if 'session.courseId === item.courseId' not in local_demo_store:
    errors.append('exam submissions must match the exact exam-session course')
if "item.kind !== 'Exam'" not in local_demo_store or 'item.participantIds.includes(user.id)' not in local_demo_store:
    errors.append('teaching assistants and evaluators must not see unassigned exam sessions in course schedule')
if 'course assignment alone must not reveal a dedicated exam schedule to evaluators' not in local_demo_tests:
    errors.append('missing schedule isolation regression for course-assigned non-exam roles')
if '!item.examScheduleId' not in local_demo_store or 'assigned.has(item.courseId)' not in local_demo_store:
    errors.append('ordinary staff grading must exclude exam records and enforce assigned courses')
if "examRows.every((item) => item.courseId === 'course-data' && item.examScheduleId === 'schedule-sql-exam')" not in text('apps/web/test/LocalDemoStore.test.mjs'):
    errors.append('missing regression test for strict exam-session submission scope')

# Specialist local personas must have real seeded finance/support records and safe schema migration.
local_demo_store = text('apps/web/src/dashboard/LocalDemoStore.ts')
local_specialist = text('apps/web/src/dashboard/SpecialistLocalDashboard.tsx')
local_demo_tests = text('apps/web/test/LocalDemoStore.test.mjs')
if 'migrateDemoUsers(parsed.users, seed.users)' not in local_demo_store or 'v4 demo state migrates the old Product Developer and adds Product Maintainer' not in local_demo_tests:
    errors.append('missing v4-to-v5 migration for the Developer/Product Maintainer account split')
if 'while (state.products.some(existing => existing.id === id))' not in local_demo_store:
    errors.append('product creation must avoid duplicate IDs within the shared dataset')
if 'rapid product creation allocates unique IDs even when the clock has not advanced' not in local_demo_tests:
    errors.append('missing rapid product ID collision regression')
for required in [
    "const STORAGE_KEY = 'uep.local-demo-data.v5'",
    'invoices: Array.isArray(parsed.invoices) ? parsed.invoices : seed.invoices',
    'supportCases: Array.isArray(parsed.supportCases) ? parsed.supportCases : seed.supportCases',
    'messages: Array.isArray(parsed.messages) ? parsed.messages : seed.messages',
    "actor.role !== 'support' || !activeActor(state, actor)",

]:
    if required not in local_demo_store:
        errors.append(f'local specialist state is missing migration or authorization invariant: {required}')
if 'export function messagesForProfile' not in local_demo_store or 'export function markDemoMessageRead' not in local_demo_store:
    errors.append('shared inbox must use role-scoped message queries and recipient-level read state')
if 'studentIds.has(invoice.studentId)' not in local_demo_store or 'invoice.organization === financeUser.organization' not in local_demo_store:
    errors.append('finance demo invoices must match both organization and student owner scope')
if "courseFor(state, item.courseId)?.status === 'Published'" not in local_demo_store:
    errors.append('learner academic queries must hide unpublished course records')
if 'draft-course records are hidden from learner workflows and cannot be mutated' not in local_demo_tests:
    errors.append('missing draft-course academic record visibility and mutation regression')
if 'invoice-owner-not-student' not in local_demo_tests or 'invoice-owner-other-org' not in local_demo_tests:
    errors.append('missing invoice owner and organization isolation regression')
if 'export function scheduleForProfile' not in local_demo_store or 'export function attendanceForProfile' not in local_demo_store:
    errors.append('schedule and attendance access must use central role-scoped query helpers')
if 'const linkedLearner = linkedLearnerForProfile(state, profile)' not in local_demo_store:
    errors.append('guardian/mentor submissions must reuse the centralized relationship guard')
for helper in ['activeUserForProfile', 'linkedLearnerForProfile', 'learnersForProfile', 'coursesForProfile']:
    if f'export function {helper}' not in local_demo_store:
        errors.append(f'missing centralized profile access query: {helper}')
if "['teacher', 'teaching-assistant', 'evaluator'].includes(profile.role)" not in local_demo_store:
    errors.append('assigned learner scope must include teachers, teaching assistants and evaluators')
if "profile.role === 'teaching-assistant' || profile.role === 'evaluator'" not in local_specialist:
    errors.append('teaching assistant and evaluator analytics must use their scoped learner query')
if 'teaching assistants and evaluators receive scoped learner counts' not in local_demo_tests:
    errors.append('missing scoped learner-count regression for teaching assistants and evaluators')
for helper in ['learnersForProfile(state, profile)', 'coursesForProfile(state, profile)', 'linkedLearnerForProfile(state, profile)']:
    if helper not in local_specialist:
        errors.append(f'shared dashboard bypasses centralized identity/course scope helper: {helper}')
if 'learner and course catalog queries enforce active organization and relationship scope' not in local_demo_tests:
    errors.append('missing learner/catalog organization and relationship isolation regression')
if 'scheduleForProfile(state, profile)' not in local_specialist or 'attendanceForProfile(state, profile)' not in local_specialist:
    errors.append('the shared dashboard must consume central schedule and attendance scope helpers')
if 'schedule and attendance queries enforce active identity, enrollment and organization scope' not in local_demo_tests:
    errors.append('missing schedule/attendance identity, enrollment and organization scope regression')
for required in ['invoices.map', 'state.supportCases.map', 'updateDemoSupportCase(fresh, caseId, status, profile)', 'messagesForProfile(state, profile)', 'markDemoMessageRead(fresh, messageId, profile)']:
    if required not in local_specialist:
        errors.append(f'specialist dashboard is not wired to finance/support state: {required}')
for required in ['legacy browser state migrates to v5 with finance, support and inbox backfills', 'shared inbox is recipient-scoped and read state persists per recipient', 'finance ledger is seeded and support case transitions are role-scoped and persistent']:
    if required not in local_demo_tests:
        errors.append(f'missing finance/support regression test: {required}')

# Gradebook reads must scope the learner target and the requesting identity, not merely verify target enrollment.
gradebook_service = text('apps/platform-server/src/main/java/com/universalplatform/gradebook/GradebookService.java')
for required in [
    'auth.require(PermissionKey.GRADEBOOK_VIEW,batch.branchId())',
    'Students may only view their own gradebook',
    'Guardian gradebook access requires a verified learner relationship',
    'enrollment.activeBatchIdsForMembership(viewerMembershipId).contains(batch.id())',
]:
    if required not in gradebook_service:
        errors.append(f'gradebook authorization is missing: {required}')
gradebook_tests = text('apps/platform-server/src/test/java/com/universalplatform/gradebook/GradebookFormulaTest.java')
for required in [
    'studentCannotReadAnotherLearnersGradebook',
    'guardianCannotReadAnotherLearnersGradebookWithoutVerifiedRelationship',
    'staffOutsideLearnerBatchCannotReadGradebook',
    'staffCanReadLearnerWithinTheirAssignedBatchScope',
    'academicAdministratorCanReadLearnerAcrossBatches',
    'branchScopedReaderCanReadWithinTheirAssignedBranch',
]:
    if required not in gradebook_tests:
        errors.append(f'missing gradebook access regression test: {required}')

# Every answer-revision decision must use the same scope boundary as review resolution.
review_service = text('apps/platform-server/src/main/java/com/universalplatform/academicreview/AcademicReviewService.java')
decision_start = review_service.find('public AnswerRevisionView decideRevision(')
decision_end = review_service.find('    @Transactional(readOnly = true)', decision_start + 1)
decision_method = review_service[decision_start:decision_end] if decision_start >= 0 and decision_end > decision_start else ''
if 'requireReviewScope(tid, review);' not in decision_method:
    errors.append('answer-revision decisions must enforce review batch scope')
review_access_test = text('apps/platform-server/src/test/java/com/universalplatform/academicreview/AcademicReviewAuthorizationTest.java')
for required in [
    'reviewerCannotDecideRevisionForLearnerOutsideAssignedBatches',
    'reviewerCanDecideRevisionWhenLearnerSharesAnAssignedBatch',
]:
    if required not in review_access_test:
        errors.append(f'missing answer-revision scope regression test: {required}')

# Scheduled announcement workers must use durable retry/backoff and authorized dead-letter replay.
announcement_entity = text('apps/platform-server/src/main/java/com/universalplatform/communication/Announcement.java')
announcement_repo = text('apps/platform-server/src/main/java/com/universalplatform/communication/AnnouncementRepository.java')
announcement_service = text('apps/platform-server/src/main/java/com/universalplatform/communication/AnnouncementService.java')
announcement_worker = text('apps/platform-server/src/main/java/com/universalplatform/communication/AnnouncementPublishingWorker.java')
announcement_controller = text('apps/platform-server/src/main/java/com/universalplatform/communication/AnnouncementController.java')
announcement_migration = text('apps/platform-server/src/main/resources/db/migration/V049__announcement_worker_retry_and_dead_letter.sql')
for required in ['publishDeadLetteredAt', 'expiryDeadLetteredAt', 'MAX_WORKER_ATTEMPTS = 12', 'retryDelaySeconds']:
    if required not in announcement_entity:
        errors.append(f'announcement retry model is missing: {required}')
for required in ['publishAvailableAt <= :now', 'publishDeadLetteredAt is null', 'expiryAvailableAt <= :now', 'expiryDeadLetteredAt is null', 'a.id asc']:
    if required not in announcement_repo:
        errors.append(f'announcement due query lacks backoff/dead-letter/stable ordering: {required}')
for required in ['recordPublicationFailure', 'recordExpiryFailure', 'requeueWorkerFailure', 'currentScope(PermissionKey.ANNOUNCEMENTS_MANAGE)']:
    if required not in announcement_service:
        errors.append(f'announcement worker service contract is missing: {required}')
for required in ['recordPublicationFailure(id, failure.getClass().getSimpleName())', 'recordExpiryFailure(id, failure.getClass().getSimpleName())']:
    if required not in announcement_worker:
        errors.append(f'announcement worker must persist safe failure type: {required}')
for required in ['/operations/failed', '/{id}/worker-retry']:
    if required not in announcement_controller:
        errors.append(f'announcement controller lacks scoped retry endpoint: {required}')
for required in ['publish_dead_lettered_at', 'expiry_dead_lettered_at', 'ix_announcement_publish_worker_due', 'ix_announcement_expiry_worker_due']:
    if required not in announcement_migration:
        errors.append(f'V049 retry migration is missing invariant: {required}')
if 'deadLetteredPublicationIsExcludedAndTenantAdministratorCanReplayIt' not in text('apps/platform-server/src/test/java/com/universalplatform/communication/CommunicationIntegrationTest.java'):
    errors.append('missing announcement dead-letter filtering and authorized replay integration test')
if 'ON CONFLICT (id) DO UPDATE SET' not in text('apps/platform-server/src/test/java/com/universalplatform/communication/CommunicationIntegrationTest.java'):
    errors.append('communication integration test identity fixture must be idempotent across multiple test methods')
if 'expiryAvailableAt()).isEqualTo(start.plusSeconds(11))' not in text('apps/platform-server/src/test/java/com/universalplatform/communication/AnnouncementRetryStateTest.java'):
    errors.append('announcement expiry backoff test must account for its start-plus-one-second attempt time')
if 'expiryAvailableAt()).isEqualTo(attemptAt.plusSeconds(3600))' not in text('apps/platform-server/src/test/java/com/universalplatform/communication/AnnouncementRetryStateTest.java'):
    errors.append('announcement expiry retry test must assert the expiry backoff field, not publication state')
if not (ROOT / 'apps/platform-server/src/test/java/com/universalplatform/communication/AnnouncementRetryStateTest.java').exists():
    errors.append('missing announcement retry/dead-letter state-machine tests')

# Draft and final submission paths must enforce identical published-assignment and active-batch eligibility.
assignment_service = text('apps/platform-server/src/main/java/com/universalplatform/assignment/AssignmentService.java')
if assignment_service.count('requirePublishedAndAssignedToLearner(a, tid, mid);') < 2:
    errors.append('assignment submit and draft-save paths must share the learner eligibility guard')
if 'private void requirePublishedAndAssignedToLearner(Assignment assignment, UUID tenantId, UUID membershipId)' not in assignment_service:
    errors.append('assignment learner guard must validate publication and active batch assignment')
if 'List.of(AssignmentStatus.PUBLISHED, AssignmentStatus.CLOSED)' not in assignment_service or 'findAllByTenantIdAndStatusInAndIdIn(' not in assignment_service:
    errors.append('learner assignment catalog must exclude DRAFT and ARCHIVED records while retaining closed work')
assignment_repository = text('apps/platform-server/src/main/java/com/universalplatform/assignment/AssignmentRepository.java')
if 'findAllByTenantIdAndStatusInAndIdIn' not in assignment_repository:
    errors.append('assignment repository is missing status-constrained learner catalog query')
assignment_draft_test = text('apps/platform-server/src/test/java/com/universalplatform/assignment/AssignmentDraftAuthorizationTest.java')
for required in [
    'draftCannotBeSavedForAnUnpublishedAssignment',
    'draftCannotBeSavedForAnAssignmentOutsideTheLearnersActiveBatches',
    'draftCanBeSavedForAPublishedAssignmentInTheLearnersActiveBatch',
    'learnerAssignmentListExcludesDraftAndArchivedAssignmentsButKeepsClosedWorkVisible',
]:
    if required not in assignment_draft_test:
        errors.append(f'missing assignment draft authorization regression test: {required}')

# Retire the disconnected six-role local demo implementation after consolidation.
obsolete_local_demo_sources = [
    'LocalDashboard.tsx',
    'LocalDemoControls.tsx',
    'LocalDemoWorkflowStore.ts',
    'localDemoData.ts',
]
for filename in obsolete_local_demo_sources:
    if (ROOT / 'apps/web/src/dashboard' / filename).exists():
        errors.append(f'obsolete split-store demo source must be removed: {filename}')
if "from './LocalDashboard'" in local_experience or 'from "./LocalDashboard"' in local_experience or 'LocalDemoWorkflowStore' in local_experience:
    errors.append('the local demo entry point must not import disconnected core-role components')

# Learning outcomes and mastery records must preserve tenant and domain ownership coherence.
learning_service = text('apps/platform-server/src/main/java/com/universalplatform/learning/LearningService.java')
if 'mappingTargetTable(targetType)' not in learning_service or 'require(t, targetId, targetTable)' not in learning_service:
    errors.append('learning outcome mappings must validate the target within the active tenant')
if 'pathItemTargetTable(itemType)' not in learning_service or 'require(t, itemId, targetTable)' not in learning_service:
    errors.append('learning path items must validate their targets within the active tenant')
if 'requireCompetencyForOutcome(t, competencyId, outcomeId)' not in learning_service:
    errors.append('competency mastery must reject competencies owned by a different outcome')
if '!Double.isFinite(progress)' not in learning_service:
    errors.append('learning path progress must reject NaN and infinite values')
for action in ['LEARNING_PATH_PROGRESS_RECORDED', 'COMPETENCY_MASTERY_RECORDED']:
    if action not in learning_service:
        errors.append(f'learning outcome mutation must emit an audit event: {action}')
learning_integrity_migration = ROOT / 'apps/platform-server/src/main/resources/db/migration/V032__enforce_learning_mastery_outcome_coherence.sql'
if not learning_integrity_migration.exists():
    errors.append('missing V032 learning mastery outcome-coherence constraints')
else:
    migration_text = learning_integrity_migration.read_text(encoding='utf-8')
    for required in ['fk_mastery_competency_outcome', 'UPDATE competency_mastery AS cm', 'uq_competency_tenant_outcome_id']:
        if required not in migration_text:
            errors.append(f'V032 missing integrity contract: {required}')
learning_integrity_test_path = ROOT / 'apps/platform-server/src/test/java/com/universalplatform/learning/LearningServiceIntegrityTest.java'
if not learning_integrity_test_path.exists():
    errors.append('missing learning mapping/mastery ownership regression tests')
else:
    integrity_test_text = learning_integrity_test_path.read_text(encoding='utf-8')
    for required in ['pathItemRejectsTargetThatDoesNotExistInTheActiveTenant', 'progressRejectsNonFiniteValuesBeforePersisting', 'successfulProgressUpdateIsAudited', 'successfulMasteryUpdateIsAudited']:
        if required not in integrity_test_text:
            errors.append(f'learning integrity regression test missing: {required}')

# All integration tests that exercise tenant isolation must remain present.
required_tests = [
    'apps/platform-server/src/test/java/com/universalplatform/tenancy/TenantIsolationIntegrationTest.java',
    'apps/platform-server/src/test/java/com/universalplatform/organization/OrganizationIsolationIntegrationTest.java',
]
for rel in required_tests:
    if not (ROOT / rel).exists():
        errors.append(f'missing mandatory isolation test: {rel}')
# Operational worker/compensation logs must not serialize raw throwable messages or stack traces.
failure_log_sources = [
    'apps/platform-server/src/main/java/com/universalplatform/content/UploadService.java',
    'apps/platform-server/src/main/java/com/universalplatform/content/UploadCleanupWorker.java',
    'apps/platform-server/src/main/java/com/universalplatform/recording/RecordingService.java',
    'apps/platform-server/src/main/java/com/universalplatform/recording/RecordingWorker.java',
    'apps/platform-server/src/main/java/com/universalplatform/notification/NotificationOutboxProcessor.java',
    'apps/platform-server/src/main/java/com/universalplatform/notification/NotificationEmailWorker.java',
    'apps/platform-server/src/main/java/com/universalplatform/integration/WebhookEventFanoutWorker.java',
    'apps/platform-server/src/main/java/com/universalplatform/content/StorageCleanupWorker.java',
]
for rel in failure_log_sources:
    source = text(rel)
    if 'getClass().getSimpleName()' not in source:
        errors.append(f'{rel} must log safe exception categories for operational failures')
    throwable_names = set(re.findall(
        r'catch\s*\([^)]*?\b([A-Za-z_$][\w$]*)\s*\)', source))
    throwable_names.update({
        'failure', 'exception', 'reason', 'cleanupFailure', 'enqueueFailure',
        'persistenceFailure', 'processingFailure', 'releaseFailure',
        'stagingCorruption', 'failureRecordingException', 'transactionFailure',
        'claimFailure', 'cause',
    })
    for call in re.findall(r'log\\.(?:warn|error)\\s*\\(([\\s\\S]*?)\\)\\s*;', source):
        last_argument = call.rsplit(',', 1)[-1].strip()
        if last_argument in throwable_names:
            errors.append(f'{rel} must not attach raw throwable {last_argument} to an operational log')

# Notification email and webhook fan-out retry state must store only safe exception categories.
notification_delivery = text('apps/platform-server/src/main/java/com/universalplatform/notification/NotificationDelivery.java')
notification_email_worker = text('apps/platform-server/src/main/java/com/universalplatform/notification/NotificationEmailWorker.java')
webhook_event_outbox = text('apps/platform-server/src/main/java/com/universalplatform/integration/WebhookEventOutbox.java')
webhook_fanout_worker = text('apps/platform-server/src/main/java/com/universalplatform/integration/WebhookEventFanoutWorker.java')
for required in ['safeFailureType(error)', 'EmailDeliveryFailure', 'value.matches("[A-Za-z0-9_$]{1,160}")']:
    if required not in notification_delivery:
        errors.append(f'notification delivery failure persistence is not redacted: {required}')
if 'delivery.failed(exception.getClass().getSimpleName(), now, now.plusSeconds(seconds))' not in notification_email_worker:
    errors.append('notification email worker must persist exception category rather than SMTP message')
if 'exception.getMessage()' in notification_email_worker:
    errors.append('notification email worker must not persist raw SMTP exception messages')
for required in ['safeFailureType(message)', 'WebhookFanoutFailure', 'value.matches("[A-Za-z0-9_$]{1,160}")']:
    if required not in webhook_event_outbox:
        errors.append(f'webhook fan-out failure persistence is not redacted: {required}')
if 'event.failed(exception.getClass().getSimpleName(), clock.instant()' not in webhook_fanout_worker:
    errors.append('webhook fan-out worker must persist exception category rather than callback/transport message')
if 'exception.getMessage()' in webhook_fanout_worker:
    errors.append('webhook fan-out worker must not persist raw transport exception messages')
for rel, test_name in [
    ('apps/platform-server/src/test/java/com/universalplatform/integration/WebhookFailurePersistencePrivacyTest.java',
     'webhookDeliveryCannotPersistRawProviderFailureText'),
    ('apps/platform-server/src/test/java/com/universalplatform/notification/NotificationOutboxFailurePrivacyTest.java',
     'failedOutboxFailurePersistsOnlyAnExceptionCategory'),
    ('apps/platform-server/src/test/java/com/universalplatform/notification/NotificationDeliveryFailurePrivacyTest.java',
     'failedEmailDeliveryPersistsOnlyAnExceptionCategory'),
    ('apps/platform-server/src/test/java/com/universalplatform/integration/WebhookEventOutboxFailurePrivacyTest.java',
     'failedFanoutPersistsOnlyAnExceptionCategory'),
]:
    test_source = text(rel)
    if test_name not in test_source:
        errors.append(f'missing persistence redaction regression: {test_name}')

# Notification outbox model state must enforce safe failure categories independently of its worker.
notification_outbox = text('apps/platform-server/src/main/java/com/universalplatform/notification/NotificationOutbox.java')
for required in ['safeFailureType(message)', 'NotificationOutboxFailure', 'value.matches("[A-Za-z0-9_$]{1,160}")']:
    if required not in notification_outbox:
        errors.append(f'notification outbox failure persistence is not redacted: {required}')

# Outbound webhook delivery and subscription retry state enforce safe error persistence at the entity boundary.
webhook_delivery = text('apps/platform-server/src/main/java/com/universalplatform/integration/WebhookDelivery.java')
webhook_subscription = text('apps/platform-server/src/main/java/com/universalplatform/integration/WebhookSubscription.java')
for rel, source, fallback in [
    ('webhook delivery', webhook_delivery, 'WebhookDeliveryFailure'),
    ('webhook subscription', webhook_subscription, 'WebhookSubscriptionFailure'),
]:
    for required in ['safeFailure(error)', fallback, 'value.matches("[A-Za-z0-9_$]{1,160}")']:
        if required not in source:
            errors.append(f'{rel} failure persistence is not redacted: {required}')
    if 'SAFE_FAILURE_MESSAGES' not in source or 'Webhook HTTP [1-5][0-9]{2}' not in source:
        errors.append(f'{rel} must retain only documented safe operational failure categories')

# PII/secret response anti-patterns in controllers.
for p in (ROOT/'apps/platform-server/src/main/java/com/universalplatform').rglob('*Controller.java'):
    s=p.read_text(encoding='utf-8')
    if re.search(r'(?i)password|clientsecret|apisecret|privatekey', s) and 'return' in s:
        if re.search(r'CredentialView|ProviderView', s):
            continue
        warnings.append(f'{p.relative_to(ROOT)}: inspect controller response for credential-field exposure')
if errors:
    print('0.15 qualification failed:')
    for e in errors: print('  '+e)
    raise SystemExit(1)
print('0.15 qualification checks passed')
if warnings:
    print('qualification warnings:')
    for w in warnings: print('  '+w)
