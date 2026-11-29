package com.universalplatform.security;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import org.junit.jupiter.api.Test;
import org.springframework.mock.env.MockEnvironment;

class ProductionSecretGuardTest {
    @Test
    void rejectsMissingAndBlankProductionSecrets() {
        MockEnvironment environment = validProductionEnvironment()
                .withProperty("spring.datasource.password", " ")
                .withProperty("platform.recording.playback-secret", "")
                .withProperty("platform.integrations.secret-key", "integration-secret-that-is-long-enough")
                .withProperty("platform.live-learning.livekit.api-key", "livekit-production-key-123")
                .withProperty("platform.live-learning.livekit.api-secret",
                        "livekit-production-secret-which-is-long-enough");

        assertThatThrownBy(() -> ProductionSecretGuard.validateProductionSecrets(environment))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("SUPABASE_DB_PASS")
                .hasMessageContaining("PLATFORM_RECORDING_PLAYBACK_SECRET")
                .satisfies(exception -> assertThat(exception.getMessage())
                        .doesNotContain("integration-secret-that-is-long-enough"));
    }

    @Test
    void rejectsDevelopmentDefaultsAndTooShortSecrets() {
        MockEnvironment environment = validProductionEnvironment()
                .withProperty("spring.datasource.password", "education")
                .withProperty("platform.recording.playback-secret", "short")
                .withProperty("platform.integrations.secret-key", "change-me-in-production")
                .withProperty("platform.live-learning.livekit.api-key", "devkey")
                .withProperty("platform.live-learning.livekit.api-secret", "secret");

        assertThatThrownBy(() -> ProductionSecretGuard.validateProductionSecrets(environment))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("uses the development default")
                .hasMessageContaining("must contain at least 32 characters")
                .hasMessageContaining("PLATFORM_INTEGRATION_SECRET_KEY")
                .hasMessageContaining("LIVEKIT_API_KEY");
    }

    @Test
    void productionProfileRejectsMissingOrInsecureDatabaseAndOidcConfiguration() {
        MockEnvironment environment = validProductionEnvironment()
                .withProperty("spring.datasource.url", "jdbc:postgresql://db.example.supabase.co:5432/postgres")
                .withProperty("spring.security.oauth2.resourceserver.jwt.issuer-uri",
                        "http://identity.example.test/realms/education")
                .withProperty("spring.security.oauth2.resourceserver.jwt.jwk-set-uri",
                        "https://user:password@identity.example.test/realms/education/certs")
                .withProperty("platform.live-learning.livekit.url", "ws://localhost:7880")
                .withProperty("platform.live-learning.livekit.api-url", "http://localhost:7880");

        assertThatThrownBy(() -> ProductionSecretGuard.validateProductionSecrets(environment))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("SUPABASE_DB_URL")
                .hasMessageContaining("OIDC_ISSUER_URI")
                .hasMessageContaining("OIDC_JWK_SET_URI")
                .hasMessageContaining("LIVEKIT_URL")
                .hasMessageContaining("LIVEKIT_API_URL")
                .satisfies(exception -> assertThat(exception.getMessage())
                        .doesNotContain("user:password"));
    }

    @Test
    void developmentModeCannotBypassChecksUnderProductionProfile() {
        MockEnvironment environment = new MockEnvironment()
                .withProperty(ProductionSecretGuard.DEV_MODE_PROPERTY, "true");
        environment.setActiveProfiles("production");
        ProductionSecretGuard guard = new ProductionSecretGuard(environment);

        assertThatThrownBy(guard::rejectDevelopmentDefaults)
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("cannot be enabled with the prod/production Spring profile");
    }

    @Test
    void localNativeProfileCannotBeCombinedWithProductionProfiles() {
        MockEnvironment environment = new MockEnvironment();
        environment.setActiveProfiles("local-native", "production");
        ProductionSecretGuard guard = new ProductionSecretGuard(environment);

        assertThatThrownBy(guard::rejectDevelopmentDefaults)
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("a local identity profile cannot be combined with the prod/production Spring profile");
    }

    @Test
    void localIdentityProfilesCannotBeCombined() {
        MockEnvironment environment = new MockEnvironment();
        environment.setActiveProfiles("local-native", "local-keycloak");
        ProductionSecretGuard guard = new ProductionSecretGuard(environment);

        assertThatThrownBy(guard::rejectDevelopmentDefaults)
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("local-native and local-keycloak are mutually exclusive");
    }

    @Test
    void localKeycloakProfileCannotBeCombinedWithProductionProfiles() {
        MockEnvironment environment = new MockEnvironment();
        environment.setActiveProfiles("local-keycloak", "production");
        ProductionSecretGuard guard = new ProductionSecretGuard(environment);

        assertThatThrownBy(guard::rejectDevelopmentDefaults)
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("a local identity profile cannot be combined with the prod/production Spring profile");
    }

    @Test
    void productionOidcConfigurationRequiresANonblankApiAudience() {
        MockEnvironment environment = validProductionEnvironment()
                .withProperty("platform.security.oidc.audience", " ");

        assertThatThrownBy(() -> ProductionSecretGuard.validateProductionOidcConfiguration(environment))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("OIDC_AUDIENCE");
    }

    @Test
    void acceptsStrongSecretsAndSecureProductionConnectionSettings() {
        MockEnvironment environment = validProductionEnvironment();

        ProductionSecretGuard.validateProductionSecrets(environment);
        ProductionSecretGuard.validateProductionOidcConfiguration(environment);
        assertThat(environment.getProperty("spring.datasource.password")).isNotBlank();
    }

    private static MockEnvironment validProductionEnvironment() {
        MockEnvironment environment = new MockEnvironment()
                .withProperty("spring.datasource.url",
                        "jdbc:postgresql://db.example.supabase.co:5432/postgres?sslmode=require")
                .withProperty("spring.datasource.username", "postgres")
                .withProperty("spring.datasource.password", "S3cure-database-password-2026")
                .withProperty("spring.security.oauth2.resourceserver.jwt.issuer-uri",
                        "https://identity.example.test/realms/education")
                .withProperty("spring.security.oauth2.resourceserver.jwt.jwk-set-uri",
                        "https://identity.example.test/realms/education/protocol/openid-connect/certs")
                .withProperty("platform.security.oidc.audience", "uep-api")
                .withProperty("platform.live-learning.livekit.url", "wss://livekit.example.test")
                .withProperty("platform.live-learning.livekit.api-url", "https://livekit.example.test")
                .withProperty("platform.recording.playback-secret", "playback-key-2026-0123456789abcdef")
                .withProperty("platform.integrations.secret-key", "integration-key-2026-0123456789abcdef")
                .withProperty("platform.live-learning.livekit.api-key", "livekit-production-key-2026")
                .withProperty("platform.live-learning.livekit.api-secret",
                        "livekit-secret-2026-0123456789abcdef");
        environment.setActiveProfiles("production");
        return environment;
    }
}
