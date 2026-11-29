#!/usr/bin/env python3
"""Static contract checks for the native Windows UEP launcher.

This does not execute Windows services. CI separately parses the PowerShell source;
the real Windows acceptance run must still be performed on a developer workstation.
"""
from pathlib import Path
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
launcher_path = ROOT / "scripts" / "Start-UEP.ps1"
wrapper_path = ROOT / "startuep.ps1"
vite_path = ROOT / "apps" / "web" / "vite.config.ts"
pom_path = ROOT / "apps" / "platform-server" / "pom.xml"
migration_path = ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "DatabaseMigrationRunner.java"
sqlite_profile_path = ROOT / "apps" / "platform-server" / "src" / "main" / "resources" / "application-local-sqlite.yaml"
local_native_profile_path = ROOT / "apps" / "platform-server" / "src" / "main" / "resources" / "application-local-native.yaml"
local_native_profile = local_native_profile_path.read_text(encoding="utf-8")
local_tenant_bootstrap_path = ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "tenancy" / "LocalTenantBootstrapService.java"
local_tenant_bootstrap = local_tenant_bootstrap_path.read_text(encoding="utf-8")
workflow_path = ROOT / ".github" / "workflows" / "ci.yml"

launcher = launcher_path.read_text(encoding="utf-8")
wrapper = wrapper_path.read_text(encoding="utf-8")
vite = vite_path.read_text(encoding="utf-8")
pom = pom_path.read_text(encoding="utf-8")
migration = migration_path.read_text(encoding="utf-8")
sqlite_profile = sqlite_profile_path.read_text(encoding="utf-8")
sqlite_test = (ROOT / "apps" / "platform-server" / "src" / "test" / "java" / "com" / "universalplatform" / "tenancy" / "SQLiteLocalQualificationIntegrationTest.java").read_text(encoding="utf-8")
scheduled_worker_paths = [
    "apps/platform-server/src/main/java/com/universalplatform/communication/AnnouncementPublishingWorker.java",
    "apps/platform-server/src/main/java/com/universalplatform/content/ContentRetentionWorker.java",
    "apps/platform-server/src/main/java/com/universalplatform/content/StorageCleanupWorker.java",
    "apps/platform-server/src/main/java/com/universalplatform/content/UploadCleanupWorker.java",
    "apps/platform-server/src/main/java/com/universalplatform/integration/WebhookEventFanoutWorker.java",
    "apps/platform-server/src/main/java/com/universalplatform/integration/WebhookWorker.java",
    "apps/platform-server/src/main/java/com/universalplatform/messaging/MessagingRetentionWorker.java",
    "apps/platform-server/src/main/java/com/universalplatform/notification/NotificationEmailWorker.java",
    "apps/platform-server/src/main/java/com/universalplatform/notification/NotificationOutboxProcessor.java",
    "apps/platform-server/src/main/java/com/universalplatform/recording/RecordingWorker.java",
    "apps/platform-server/src/main/java/com/universalplatform/storage/StorageQuotaReconciliationWorker.java",
]
workflow = workflow_path.read_text(encoding="utf-8")
class_version_verifier = (ROOT / "scripts" / "verify-java-class-version.ps1").read_text(encoding="utf-8")

checks = {
    "launcher supports Demo, Real, Both and Presentation modes": (
        "ValidateSet('Demo', 'Real', 'Both', 'Presentation')" in launcher
        and "ValidateSet('Demo', 'Real', 'Both', 'Presentation')" in wrapper
        and "PRESENTATION MODE" in launcher
    ),
    "launcher supports SQLite and PostgreSQL local database modes": (
        "ValidateSet('SQLite', 'PostgreSQL')" in launcher
        and "function Initialize-LocalSqliteDatabase" in launcher
        and "function Initialize-LocalDatabase" in launcher
    ),
    "SQLite mode bypasses PostgreSQL install and Flyway": (
        "if ($Database -eq 'PostgreSQL') { Ensure-Postgres }" in launcher
        and "if ($Database -eq 'SQLite') {\n            Initialize-LocalSqliteDatabase" in launcher
        and "set SPRING_PROFILES_ACTIVE=local-sqlite" in launcher
        and "set PLATFORM_BACKGROUND_WORKERS_ENABLED=false" in launcher
    ),
    "local-native profile binds the real API to loopback": (
        "address: 127.0.0.1" in local_native_profile
        and "local-auth:\n    enabled: true" in local_native_profile
    ),
    "Demo mode enables local fixture authentication": "set VITE_LOCAL_MODE=true" in launcher,
    "Real mode disables local fixture authentication": "set VITE_LOCAL_MODE=false" in launcher,
    "Real mode keeps the local API credential in the Node-side Vite proxy": (
        "set VITE_LOCAL_API_MODE=true" in launcher
        and "set UEP_LOCAL_AUTH_TOKEN=" in launcher
        and "process.env.UEP_LOCAL_AUTH_TOKEN" in vite
        and "headers: localApiProxyHeaders" in vite
        and "'X-UEP-Local-Auth': localApiAuthToken" in vite
        and "VITE_LOCAL_API_AUTH_TOKEN" not in launcher
        and "VITE_LOCAL_API_AUTH_TOKEN" not in (ROOT / "apps" / "web" / "src" / "platform" / "api-core.ts").read_text(encoding="utf-8")
        and "X-UEP-Local-Auth" not in (ROOT / "apps" / "web" / "src" / "platform" / "api-core.ts").read_text(encoding="utf-8")
    ),
    "Real mode leaves the API base URL same-origin for Vite proxying": "set VITE_BACKEND_URL=" in launcher,
    "Vite proxies API requests to the IPv4 loopback backend": (
        "'/api'" in vite and "target: 'http://127.0.0.1:8080'" in vite
    ),
    "backend listens on the configured local API port": "set PORT=8080" in launcher,
    "frontend and backend have explicit local endpoints": (
        "http://localhost:5173" in launcher and ("http://localhost:8080" in launcher or "http://127.0.0.1:8080" in launcher)
    ),
    "Both and Presentation modes run separately labelled Real and Demo apps": (
        "5174" in launcher
        and "set VITE_LOCAL_MODE=false" in launcher
        and "set VITE_LOCAL_MODE=true" in launcher
        and "VITE_UEP_PRESENTATION_LABEL=REAL UEP - LOCAL " in launcher
        and "VITE_UEP_PRESENTATION_LABEL=OFFLINE DEMO - SEEDED BROWSER DATA" in launcher
        and "Start-Process 'http://localhost:5173'; Start-Process 'http://localhost:5174'" in launcher
    ),
    "PostgreSQL is provisioned without a container engine": (
        "PostgreSQL 18.4" in launcher and "pg_isready.exe" in launcher
        and not re.search(r"\b(?:docker|podman)\s+(?:run|compose|build)\b", launcher, re.I)
    ),
    "LocalNative remains the default and does not invoke the Keycloak process": (
        "[string]$IdentityProvider = 'LocalNative'" in launcher
        and "if ($IdentityProvider -eq 'Keycloak') {\n            Initialize-KeycloakState" in launcher
        and "Start-LocalKeycloak" in launcher
        and "VITE_LOCAL_API_MODE=true" in launcher
        and "set SPRING_PROFILES_ACTIVE=local-sqlite,local-native" in launcher
        and "set SPRING_PROFILES_ACTIVE=local-sqlite,local-keycloak" in launcher
        and "issuer-uri:" not in local_native_profile
        and "jwk-set-uri:" not in local_native_profile
        and "Test-PortAvailable 8081" in launcher
    ),
    "opt-in Keycloak installs a checksum-verified official release and runs loopback-only": (
        "keycloak-26.8.2.zip" in launcher
        and "321ffee62ec28fab18fe885d8cd62cc814edce72a35cd062dc81b504c1a406b3" in launcher
        and "Get-FileHash -LiteralPath $zip -Algorithm SHA256" in launcher
        and "Find-JavaAtLeast 25" in launcher
        and "EclipseAdoptium.Temurin.25.JDK" in launcher
        and "--http-host=127.0.0.1" in launcher
        and "--http-port=8081" in launcher
        and "http://localhost:8081/realms/education" in launcher
        and "UEP_LOCAL_KEYCLOAK_OWNER_PASSWORD" in launcher
        and "KeycloakOwnerPassword" in launcher
    ),
    "local Keycloak credentials are kept in the protected per-user state and exposed only by the explicit helper": (
        "KeycloakAdminPassword" in launcher
        and "KeycloakOwnerPassword" in launcher
        and "Add-Member -NotePropertyName KeycloakAdminPassword" in launcher
        and "Add-Member -NotePropertyName KeycloakOwnerPassword" in launcher
        and "Protect-File $StateFile" in launcher
        and "scripts\\Show-UEP-LocalKeycloakCredentials.ps1" in launcher
        and "Write-Host ('  Password:" not in launcher
        and "KeycloakAdminPassword" in (ROOT / "scripts" / "Show-UEP-LocalKeycloakCredentials.ps1").read_text(encoding="utf-8")
        and "KeycloakOwnerPassword" in (ROOT / "scripts" / "Show-UEP-LocalKeycloakCredentials.ps1").read_text(encoding="utf-8")
        and "Get-Content -LiteralPath $stateFile" in (ROOT / "scripts" / "Show-UEP-LocalKeycloakCredentials.ps1").read_text(encoding="utf-8")
    ),
    "Maven installation verifies the downloaded SHA-512": (
        "apache-maven-3.10.0-bin.zip" in launcher and "Get-FileHash" in launcher
        and "SHA512" in launcher
    ),
    "PostgreSQL local schema has separate migration/runtime roles": all(name in launcher for name in ("uep_local_migrator", "uep_local_runtime")),
    "database migration runner is compiled before execution": (
        "compile org.codehaus.mojo:exec-maven-plugin:3.5.0:java" in launcher
    ),
    "database migrations use the explicit runner": (
        "org.codehaus.mojo:exec-maven-plugin:3.5.0:java" in launcher
        and all(name in launcher for name in (
            "UEP_DATABASE_MIGRATION_JDBC_URL",
            "UEP_DATABASE_MIGRATION_USERNAME",
            "UEP_DATABASE_MIGRATION_PASSWORD",
            "UEP_DATABASE_RUNTIME_USERNAME",
        ))
        and "DatabaseMigrationRunner" in migration
    ),
    "runtime backend disables auto-Flyway after explicit migration": "set SPRING_FLYWAY_ENABLED=false" in launcher,
    "production-secret guard is opt-out only in non-production local mode": "set PLATFORM_DEV_MODE=true" in launcher,
    "the local owner membership and Organization Owner role are persisted by backend bootstrap": (
        "uep-local-demo-owner" in (ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "identity" / "LocalDevelopmentIdentityBootstrapper.java").read_text(encoding="utf-8")
        and "SystemRoleKey.ORGANIZATION_OWNER" in (ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "identity" / "LocalDevelopmentIdentityBootstrapper.java").read_text(encoding="utf-8")
    ),
    "requirement inventory runs before installers and checks backend prerequisites only outside Demo mode": (
        "function Show-RequirementInventory" in launcher
        and "Show-RequirementInventory" in launcher
        and launcher.index("Show-RequirementInventory") < launcher.index("Ensure-Node")
        and "Frontend lockfile" in launcher
        and "if ($Mode -ne 'Demo')" in launcher[launcher.index("function Show-RequirementInventory"):launcher.index("function Write-Section")]
        and "Backend Maven project" in launcher
        and "Database migration runner" in launcher
        and "PostgreSQL service" in launcher
        and "SQLite local profile" in launcher
    ),
    "local-native launcher does not seed OIDC test personas or bypass the persisted owner bootstrap": (
        "function Ensure-LocalTestAccounts" not in launcher
        and "function Ensure-RealIdentity" not in launcher
        and "Test-LocalApiProxy" in launcher
        and "uep-local-demo-owner" in launcher
    ),
    "backend marks the persisted local tenant as local development": (
        'setDeploymentPlatform("local")' in local_tenant_bootstrap
        and 'setDeploymentStatus("active")' in local_tenant_bootstrap
    ),
    "SQL bootstrap script is written without a UTF-8 BOM": (
        "$roleSql | Set-Content -LiteralPath $rolesFile -Encoding ASCII" in launcher
    ),
    "launcher displays backend, database, local identity and frontend health": (
        "Live service status" in launcher and all(token in launcher for token in (
            "Write-Status 'Database'", "Write-Status 'Backend'", "Write-Status 'Identity'", "Write-Status 'Frontend'"
        ))
    ),
    "process cleanup does not use unsupported Select-Object Reverse": (
        "[array]::Reverse($entries)" in launcher and "Select-Object -Reverse" not in launcher
    ),
    "temporary database passwords are not committed to the repository": (
        ".uep-local/" in (ROOT / ".gitignore").read_text(encoding="utf-8")
    ),
    "root launcher delegates all supported options to the canonical launcher": (
        "scripts\\Start-UEP.ps1" in wrapper
        and "& $launcher -Mode $Mode -Database $Database -IdentityProvider $IdentityProvider -NoBrowser:$NoBrowser -SkipAccountSeeding:$SkipAccountSeeding" in wrapper
        and "C:\\Users\\siddh" not in wrapper
    ),
    "root launcher cannot start retired Keycloak services or inject default admin credentials": all(
        marker not in wrapper for marker in (
            "WithKeycloak", "KEYCLOAK_ADMIN", "KEYCLOAK_ADMIN_PASSWORD",
            "kc.bat", "start-dev", "127.0.0.1', 8081", "education-realm.json"
        )
    ),
    "backend Maven command retains explicit application main class": (
        "<mainClass>com.universalplatform.PlatformServerApplication</mainClass>" in pom
    ),
}

# Regression guards for defects found during native launcher source review.
checks.update({
    "root and native launchers default to paired Real plus Demo presentation": (
        "[string]$Mode = 'Presentation'" in launcher
        and "[string]$Mode = 'Presentation'" in wrapper
        and "ValidateSet('Demo', 'Real', 'Both', 'Presentation')" in wrapper
    ),
    "readiness requires the managed process to remain alive, not just a responding port": (
        "Get-Process -Id $managedEntry.ProcessId" in launcher
        and "ProcessName = ''" in launcher
        and "Wait-ForHttp 'http://127.0.0.1:5173/api/v1/platform/version' 90 'Vite API proxy' 'Real frontend'" in launcher
        and "Wait-ForHttp 'http://127.0.0.1:8080/swagger-ui/index.html' 60 'Backend Swagger UI' 'Backend'" in launcher
    ),
    "live database status is based on a successful authenticated identity read through the real API": (
        "Invoke-RestMethod -Uri 'http://127.0.0.1:5173/api/v1/me' -TimeoutSec 4" in launcher
        and "UP — persisted owner/tenant identity read through the API" in launcher
        and "Get-Item -LiteralPath $State.SQLiteDatabasePath).Length -gt 0" not in launcher
    ),
    "local PostgreSQL provisions only the migration and restricted runtime roles": (
        "__MIGRATION_USER__" in launcher
        and "__RUNTIME_USER__" in launcher
        and "__KEYCLOAK_USER__" not in launcher
        and "uep_local_keycloak" not in launcher
        and "CREATE SCHEMA keycloak" not in launcher
    ),
    "anonymous Swagger and OpenAPI access is local-native only": (
        'auth.requestMatchers("/actuator/health", "/api/v1/platform/version", "/api/v1/credentials/verify/**").permitAll();' in
        (ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "security" / "SecurityConfiguration.java").read_text(encoding="utf-8")
        and 'if (localAuthEnabled)' in
        (ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "security" / "SecurityConfiguration.java").read_text(encoding="utf-8")
        and '"/v3/api-docs", "/v3/api-docs/**"' in
        (ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "security" / "SecurityConfiguration.java").read_text(encoding="utf-8")
    ),
    "Swagger UI and OpenAPI are local-native only and covered by integration tests": (
        "springdoc-openapi-starter-webmvc-ui" in pom
        and "PLATFORM_API_DOCS_ENABLED:false" in (ROOT / "apps" / "platform-server" / "src" / "main" / "resources" / "application.yaml").read_text(encoding="utf-8")
        and "swagger-ui/index.html" in launcher
        and "v3/api-docs" in launcher
        and "localSwaggerUiAndOpenApiDescriptionAreAvailableWithoutAnApiSession" in (ROOT / "apps" / "platform-server" / "src" / "test" / "java" / "com" / "universalplatform" / "security" / "LocalDevelopmentAuthenticationIntegrationTest.java").read_text(encoding="utf-8")
    ),
    "local auth is loopback-only, bound to localhost, and restricted to API routes": (
        "isLoopback(request.getRemoteAddr())" in (ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "security" / "LocalDevelopmentAuthenticationFilter.java").read_text(encoding="utf-8")
        and "getRequestURI().startsWith(\"/api/\")" in (ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "security" / "LocalDevelopmentAuthenticationFilter.java").read_text(encoding="utf-8")
        and "address: 127.0.0.1" in local_native_profile
    ),
    "local-native does not attempt external OIDC issuer discovery": (
        "@Profile(\"local-native\")" in (ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "security" / "LocalNativeJwtDecoderConfiguration.java").read_text(encoding="utf-8")
        and "OIDC bearer tokens are disabled" in (ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "security" / "LocalNativeJwtDecoderConfiguration.java").read_text(encoding="utf-8")
    ),
    "local identity profiles are mutually exclusive and forbidden under production": (
        "local-native and local-keycloak are mutually exclusive identity profiles" in
        (ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "security" / "ProductionSecretGuard.java").read_text(encoding="utf-8")
        and "a local identity profile cannot be combined with the prod/production Spring profile" in
        (ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "security" / "ProductionSecretGuard.java").read_text(encoding="utf-8")
        and "localIdentityProfilesCannotBeCombined" in
        (ROOT / "apps" / "platform-server" / "src" / "test" / "java" / "com" / "universalplatform" / "security" / "ProductionSecretGuardTest.java").read_text(encoding="utf-8")
        and "localKeycloakProfileCannotBeCombinedWithProductionProfiles" in
        (ROOT / "apps" / "platform-server" / "src" / "test" / "java" / "com" / "universalplatform" / "security" / "ProductionSecretGuardTest.java").read_text(encoding="utf-8")
    ),
    "Keycloak profile has loopback OIDC issuer/JWKS configuration and its own SQLite identity bootstrap": (
        "address: 127.0.0.1" in (ROOT / "apps" / "platform-server" / "src" / "main" / "resources" / "application-local-keycloak.yaml").read_text(encoding="utf-8")
        and "OIDC_ISSUER_URI:http://localhost:8081/realms/education" in
        (ROOT / "apps" / "platform-server" / "src" / "main" / "resources" / "application-local-keycloak.yaml").read_text(encoding="utf-8")
        and '@Profile("local-keycloak")' in
        (ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "identity" / "LocalKeycloakIdentityBootstrapper.java").read_text(encoding="utf-8")
        and "localKeycloakProfileBootstrapsTheRealmOwnerIntoTheSameTenantAndRoleModel" in
        (ROOT / "apps" / "platform-server" / "src" / "test" / "java" / "com" / "universalplatform" / "identity" / "LocalKeycloakIdentityBootstrapperIntegrationTest.java").read_text(encoding="utf-8")
    ),
    "Real launcher verifies server-side proxy authentication, backend auth boundary and persisted identity": (
        "set SPRING_PROFILES_ACTIVE=local-sqlite,local-native" in launcher
        and "set VITE_LOCAL_API_MODE=true" in launcher
        and "Wait-ForHttp 'http://127.0.0.1:5173/api/v1/platform/version'" in launcher
        and "Test-LocalApiProxy" in launcher
        and "set UEP_LOCAL_AUTH_TOKEN=" in launcher
        and "Invoke-RestMethod -Method Get -Uri 'http://127.0.0.1:8080/api/v1/me'" in launcher
        and "direct unauthenticated API returned HTTP 401" in launcher
    ),
    "SQLite LocalNative and local Keycloak launch profiles disable background workers in the actual Spring Boot process": (
        launcher.count("set PLATFORM_BACKGROUND_WORKERS_ENABLED=false") >= 2
        and "'set SPRING_PROFILES_ACTIVE=local-sqlite,local-keycloak'" in launcher
        and "'set SPRING_PROFILES_ACTIVE=local-sqlite,local-native'" in launcher
        and "'set SPRING_PROFILES_ACTIVE=local-keycloak'" in launcher
    ),
    "launcher validates the persisted owner, role and tenant through the Vite proxy before saving local state": (
        "function Test-LocalApiProxy" in launcher
        and "$identity.oidcSubject -ne 'uep-local-demo-owner'" in launcher
        and "$identity.membershipStatus -ne 'ACTIVE'" in launcher
        and "@($identity.roles) -contains 'Organization Owner'" in launcher
        and "$State.TenantId = [string]$identity.tenantId" in launcher
    ),
    "local authentication is API-only, loopback-only, time-limited and rejects mixed credentials": (
        'getRequestURI().startsWith("/api/")' in
        (ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "security" / "LocalDevelopmentAuthenticationFilter.java").read_text(encoding="utf-8")
        and 'isLoopback(request.getRemoteAddr())' in
        (ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "security" / "LocalDevelopmentAuthenticationFilter.java").read_text(encoding="utf-8")
        and 'MessageDigest.isEqual(expectedToken, suppliedBytes)' in
        (ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "security" / "LocalDevelopmentAuthenticationFilter.java").read_text(encoding="utf-8")
        and 'sessionExpiresAt' in
        (ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "security" / "LocalDevelopmentAuthenticationFilter.java").read_text(encoding="utf-8")
        and 'Use only one authentication mechanism per request.' in
        (ROOT / "apps" / "platform-server" / "src" / "main" / "java" / "com" / "universalplatform" / "security" / "LocalDevelopmentAuthenticationFilter.java").read_text(encoding="utf-8")
    ),
    "backend integration tests reject invalid tokens and non-loopback requests without issuer discovery": (
        "oidcBearerIsRejectedWithoutExternalIssuerDiscovery" in
        (ROOT / "apps" / "platform-server" / "src" / "test" / "java" / "com" / "universalplatform" / "security" / "LocalDevelopmentAuthenticationIntegrationTest.java").read_text(encoding="utf-8")
        and "missingOrInvalidLocalTokenDoesNotAuthenticate" in
        (ROOT / "apps" / "platform-server" / "src" / "test" / "java" / "com" / "universalplatform" / "security" / "LocalDevelopmentAuthenticationIntegrationTest.java").read_text(encoding="utf-8")
        and "localTokenIsRejectedForNonLoopbackRequests" in
        (ROOT / "apps" / "platform-server" / "src" / "test" / "java" / "com" / "universalplatform" / "security" / "LocalDevelopmentAuthenticationIntegrationTest.java").read_text(encoding="utf-8")
    ),
    "launcher avoids shadowing PowerShell automatic HOME and args variables": (
        not re.search(r"(?im)^\s*\$(?:home|args)\s*=", launcher)
        and "$RepoRoot = (Resolve-Path" in launcher
    ),
    "launcher defines each process/readiness helper exactly once": all(
        len(re.findall(rf"(?m)^function\s+{name}\s*\(", launcher)) == 1
        for name in ("Start-ManagedProcess", "Write-CommandFile", "Wait-ForHttp")
    ),
    "service readiness requires a successful 2xx response": (
        "$response.StatusCode -ge 200 -and $response.StatusCode -lt 300" in launcher
        and "$response.StatusCode -lt 500" not in launcher
    ),
    "PostgreSQL discovery selects supported majors numerically": (
        "major -notin @(17, 18)" in launcher
        and "Sort-Object -Property Major -Descending" in launcher
        and "Get-PostgresService" in launcher
        and "Sort-Object Name -Descending" not in launcher
    ),
    "launcher-issued tokens are written only to ACL-protected command files and never VITE_ client variables": (
        "function Protect-File" in launcher
        and "Protect-File $StateFile" in launcher
        and "function Write-CommandFile" in launcher
        and "Protect-File $path" in launcher
        and "set UEP_LOCAL_AUTH_TOKEN=" in launcher
        and "VITE_LOCAL_API_AUTH_TOKEN" not in launcher
        and "VITE_LOCAL_API_AUTH_TOKEN" not in (ROOT / "apps" / "web" / "src" / "platform" / "api-core.ts").read_text(encoding="utf-8")
    ),
    "Windows setup requires a full JDK and supports dependency upgrades/fallbacks": (
        "javac.exe" in launcher
        and "EclipseAdoptium.Temurin.21.JDK" in launcher
        and "nodejs.org/en/download" in launcher
        and "winget.exe upgrade --id 'OpenJS.NodeJS.LTS'" in launcher
        and "System Maven is too old or invalid" in launcher
        and "Maven 3.9+ could not be located" in launcher
    ),
    "all scheduled background worker beans are gated by the local worker opt-in": all(
        '@ConditionalOnProperty(prefix = "platform.background-workers", name = "enabled", havingValue = "true", matchIfMissing = true)' in
        (ROOT / worker_path).read_text(encoding="utf-8")
        for worker_path in scheduled_worker_paths
    ),
    "database provider changes or a missing SQLite file trigger non-destructive tenant rebootstrap": (
        "$providerChanged = -not [string]::Equals($previousProvider, $Database" in launcher
        and "$sqliteIdentityMustBeRecreated = ($Database -eq 'SQLite' -and $sqliteMissingOrEmpty)" in launcher
        and "$State.TenantId = ''" in launcher
        and "$State.LocalAdminUserId = ''" in launcher
        and "preserving local credentials and database files" in launcher
    ),
    "missing JDK is rejected before running java or javac diagnostics": (
        launcher.find("if (-not $java) { throw 'A full JDK 21 (") >= 0
        and launcher.find("if (-not $java) { throw 'A full JDK 21 (") < launcher.find("$javaRuntimeText = (& $java -version")
        and launcher.find("if (-not $java) { throw 'A full JDK 21 (") < launcher.find("$javaCompilerText = (& $javaCompiler -version")
    ),
    "Keycloak uses an independent JDK 25+ without changing the backend Java 21 preview toolchain": (
        "function Ensure-KeycloakJava" in launcher
        and "Find-JavaAtLeast 25" in launcher
        and "JAVA_HOME_25_X64" in launcher
        and "$script:KeycloakJavaHome" in launcher
        and "[Environment]::SetEnvironmentVariable('JAVA_HOME', $script:KeycloakJavaHome, 'Process')" in launcher
        and "[Environment]::SetEnvironmentVariable('JAVA_HOME', $previousJavaHome, 'Process')" in launcher
        and "-Dmaven.compiler.release=21 clean compile" in launcher
    ),
    "backend preview compilation selects a full JDK 21 and rejects newer JDKs": (
        "JAVA_HOME_21_X64" in launcher
        and "if ($javaMajor -ne 21 -or $javaMajor -ne $javacMajor)" in launcher
        and "--release 21 --enable-preview" in launcher
        and "newer JDKs are not compatible" in launcher
        and "JAVA_HOME_25_X64" in launcher
    ),
    "managed backend readiness fails fast on Maven compilation or application startup errors": (
        "BUILD FAILURE" in launcher
        and "COMPILATION ERROR" in launcher
        and "APPLICATION FAILED TO START" in launcher
        and "reported a build/startup failure" in launcher
    ),
    "Windows backend launch pins matching JDK tools and performs a clean Java 21 compile": (
        "set \"JAVA_HOME=" in launcher
        and "set \"PATH=" in launcher
        and "java -version" in launcher
        and "javac -version" in launcher
        and "Maven runtime" in launcher
        and "$MavenCmd" in launcher
        and "-Dmaven.compiler.release=21 clean compile" in launcher
        and "verify-java-class-version.ps1" in launcher
        and "-ExpectedMajor 65" in launcher
        and "-Dmaven.compiler.release=21 spring-boot:run" in launcher
        and "<maven.compiler.release>21</maven.compiler.release>" in pom
        and "set-default: false" in workflow[workflow.find("java-version: '25'") - 200:workflow.find("java-version: '25'") + 200]
    ),
    "Java class-version verifier validates grading package-info and all generated classes": (
        "com\\universalplatform\\grading\\package-info.class" in class_version_verifier
        and "Get-ClassMajorVersion" in class_version_verifier
        and "$major -gt $ExpectedMajor" in class_version_verifier
        and "all {0} backend class files are compatible" in class_version_verifier
    ),
    "SQLite schema update uses individually extracted Hibernate metadata instead of grouped compound SELECT": (
        "jdbc_metadata_extraction_strategy: individually" in sqlite_profile
        and "hibernate.hbm2ddl.jdbc_metadata_extraction_strategy" in sqlite_test
        and "existingSqliteSchemaSupportsPerTableColumnMetadataExtraction" in sqlite_test
        and "existingSqliteDatabaseCanStartASecondRealApplicationContext" in sqlite_test
        and "new SpringApplicationBuilder(PlatformServerApplication.class)" in sqlite_test
        and '"spring.jpa.hibernate.ddl-auto"' in sqlite_test
        and '.isEqualTo("update")' in sqlite_test
        and "metadata.getColumns(null, null, tableName, null)" in sqlite_test
    ),
    "SQLite backend integration test asserts scheduler and worker suppression": (
        "localSqliteProfileDisablesSchedulingAndEveryBackgroundWorker" in sqlite_test
        and "storageQuotaReconciliationWorker" in sqlite_test
        and '"platform.background-workers.enabled=false"' in sqlite_test
    ),
    "Windows SQLite presentation runs Playwright before process cleanup in the same step": (
        (launch_start := workflow.find("- name: Start Real + Demo SQLite and run the native local-auth-to-SQLite browser test")) >= 0
        and (cleanup_start := workflow.find("- name: Ensure launcher processes are stopped", launch_start)) > launch_start
        and (playwright_install := workflow.find("npm --prefix apps/web exec -- playwright install chromium", launch_start)) > launch_start
        and (browser_test := workflow.find("npm --prefix apps/web run test:e2e:native", playwright_install)) > playwright_install
        and browser_test < cleanup_start
        and "finally {" in workflow[launch_start:cleanup_start]
        and "taskkill.exe /PID $launcher.Id /T /F" in workflow[launch_start:cleanup_start]
        and "if: always()" in workflow[cleanup_start:]
        and "- name: Install Playwright Chromium" not in workflow
        and "- name: Verify actual Windows OIDC-to-SQLite browser write/readback" not in workflow
    ),
})

failed = [name for name, passed in checks.items() if not passed]
for name, passed in checks.items():
    print(f"{'PASS' if passed else 'FAIL'}: {name}")
if failed:
    print(f"Native launcher contract failed ({len(failed)} checks).", file=sys.stderr)
    raise SystemExit(1)
print(f"Native launcher contract passed ({len(checks)} checks).")
