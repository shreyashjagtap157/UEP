package com.universalplatform.security;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Profile;
import org.springframework.security.oauth2.core.DelegatingOAuth2TokenValidator;
import org.springframework.security.oauth2.core.OAuth2Error;
import org.springframework.security.oauth2.core.OAuth2ErrorCodes;
import org.springframework.security.oauth2.core.OAuth2TokenValidator;
import org.springframework.security.oauth2.core.OAuth2TokenValidatorResult;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtValidators;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;

/**
 * Applies issuer, timestamp and API-audience validation to the standard OIDC resource server.
 * Local-native and local-keycloak have their own deliberately isolated decoder configurations.
 */
@Configuration
@Profile("!local-native & !local-keycloak")
class OidcJwtDecoderConfiguration {
    @Bean
    JwtDecoder oidcJwtDecoder(
            @Value("${spring.security.oauth2.resourceserver.jwt.issuer-uri}") String issuerUri,
            @Value("${spring.security.oauth2.resourceserver.jwt.jwk-set-uri}") String jwkSetUri,
            @Value("${platform.security.oidc.audience}") String expectedAudience) {
        if (expectedAudience == null || expectedAudience.isBlank() || !expectedAudience.equals(expectedAudience.trim())) {
            throw new IllegalStateException("OIDC API audience must be configured through OIDC_AUDIENCE.");
        }
        NimbusJwtDecoder decoder = NimbusJwtDecoder.withJwkSetUri(jwkSetUri).build();
        decoder.setJwtValidator(validators(issuerUri, expectedAudience));
        return decoder;
    }

    static OAuth2TokenValidator<Jwt> validators(String issuerUri, String expectedAudience) {
        OAuth2TokenValidator<Jwt> issuerAndTime = JwtValidators.createDefaultWithIssuer(issuerUri);
        OAuth2TokenValidator<Jwt> audience = jwt -> jwt.getAudience().contains(expectedAudience)
                ? OAuth2TokenValidatorResult.success()
                : OAuth2TokenValidatorResult.failure(
                        new OAuth2Error(OAuth2ErrorCodes.INVALID_TOKEN,
                                "Access token is not intended for the UEP API.", null));
        return new DelegatingOAuth2TokenValidator<>(issuerAndTime, audience);
    }
}
