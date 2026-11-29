package com.universalplatform.security;

import static org.assertj.core.api.Assertions.assertThat;

import com.universalplatform.tenancy.LocalKeycloakTenantBootstrapService;
import java.time.Instant;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.security.oauth2.core.OAuth2TokenValidator;
import org.springframework.security.oauth2.jwt.Jwt;

class LocalKeycloakJwtDecoderConfigurationTest {
    private static final String ISSUER = "http://localhost:8081/realms/education";
    private static final String AUDIENCE = "uep-api";
    private static final String TENANT_ID = LocalKeycloakTenantBootstrapService.TENANT_ID.toString();

    @Test
    void acceptsTokensForTheExpectedApiAudienceAndLocalTenant() {
        assertThat(validate(token(ISSUER, List.of(AUDIENCE), TENANT_ID))).isFalse();
    }

    @Test
    void rejectsTokensForAnotherAudience() {
        assertThat(validate(token(ISSUER, List.of("platform-web"), TENANT_ID))).isTrue();
    }

    @Test
    void rejectsTokensForAnotherTenant() {
        assertThat(validate(token(ISSUER, List.of(AUDIENCE), "f63b6b1d-2a38-4b84-9e3c-b81c2a6db75d"))).isTrue();
    }

    @Test
    void rejectsTokensFromAnotherIssuer() {
        assertThat(validate(token("https://untrusted.example/realms/education",
                List.of(AUDIENCE), TENANT_ID))).isTrue();
    }

    private static boolean validate(Jwt token) {
        OAuth2TokenValidator<Jwt> validator =
                LocalKeycloakJwtDecoderConfiguration.validators(ISSUER, AUDIENCE);
        return validator.validate(token).hasErrors();
    }

    private static Jwt token(String issuer, List<String> audience, String tenantId) {
        Instant now = Instant.now();
        return Jwt.withTokenValue("local-test-token")
                .header("alg", "RS256")
                .header("typ", "JWT")
                .subject("local-owner")
                .claim("iss", issuer)
                .claim("aud", audience)
                .claim("tenant_id", tenantId)
                .issuedAt(now.minusSeconds(30))
                .expiresAt(now.plusSeconds(300))
                .build();
    }
}
