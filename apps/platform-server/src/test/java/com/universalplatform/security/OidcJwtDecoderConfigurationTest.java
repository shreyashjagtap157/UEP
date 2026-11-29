package com.universalplatform.security;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.Instant;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.security.oauth2.core.OAuth2TokenValidator;
import org.springframework.security.oauth2.jwt.Jwt;

class OidcJwtDecoderConfigurationTest {
    private static final String ISSUER = "https://identity.example.test/realms/education";
    private static final String AUDIENCE = "uep-api";

    @Test
    void acceptsTokensForTheExpectedApiAudience() {
        assertThat(validate(token(ISSUER, List.of(AUDIENCE)))).isFalse();
    }

    @Test
    void rejectsTokensForAnotherAudience() {
        assertThat(validate(token(ISSUER, List.of("platform-web")))).isTrue();
    }

    @Test
    void rejectsTokensWithoutAnAudience() {
        assertThat(validate(token(ISSUER, List.of()))).isTrue();
    }

    @Test
    void rejectsTokensFromAnotherIssuer() {
        assertThat(validate(token("https://untrusted.example/realms/education", List.of(AUDIENCE)))).isTrue();
    }

    private static boolean validate(Jwt token) {
        OAuth2TokenValidator<Jwt> validator = OidcJwtDecoderConfiguration.validators(ISSUER, AUDIENCE);
        return validator.validate(token).hasErrors();
    }

    private static Jwt token(String issuer, List<String> audience) {
        Instant now = Instant.now();
        return Jwt.withTokenValue("local-test-token")
                .header("alg", "RS256")
                .header("typ", "JWT")
                .subject("test-user")
                .claim("iss", issuer)
                .claim("aud", audience)
                .issuedAt(now.minusSeconds(30))
                .expiresAt(now.plusSeconds(300))
                .build();
    }
}
