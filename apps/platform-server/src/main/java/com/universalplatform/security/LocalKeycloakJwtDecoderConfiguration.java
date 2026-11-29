package com.universalplatform.security;

import com.universalplatform.tenancy.LocalKeycloakTenantBootstrapService;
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
 * Restricts local Keycloak access tokens to the UEP API and the reserved local tenant.
 * Production identity validation is configured independently.
 */
@Configuration
@Profile("local-keycloak")
class LocalKeycloakJwtDecoderConfiguration {
    @Bean
    JwtDecoder localKeycloakJwtDecoder(
            @Value("${spring.security.oauth2.resourceserver.jwt.issuer-uri}") String issuerUri,
            @Value("${spring.security.oauth2.resourceserver.jwt.jwk-set-uri}") String jwkSetUri,
            @Value("${platform.security.oidc.audience}") String expectedAudience) {
        NimbusJwtDecoder decoder = NimbusJwtDecoder.withJwkSetUri(jwkSetUri).build();
        decoder.setJwtValidator(validators(issuerUri, expectedAudience));
        return decoder;
    }

    static OAuth2TokenValidator<Jwt> validators(String issuerUri, String expectedAudience) {
        OAuth2TokenValidator<Jwt> issuerAndTime = JwtValidators.createDefaultWithIssuer(issuerUri);
        String expectedTenantId = LocalKeycloakTenantBootstrapService.TENANT_ID.toString();
        OAuth2TokenValidator<Jwt> audience = jwt -> jwt.getAudience().contains(expectedAudience)
                ? OAuth2TokenValidatorResult.success()
                : invalid("Access token is not intended for the UEP API.");
        OAuth2TokenValidator<Jwt> tenant = jwt -> expectedTenantId.equals(jwt.getClaimAsString("tenant_id"))
                ? OAuth2TokenValidatorResult.success()
                : invalid("Access token does not belong to the reserved local UEP tenant.");
        return new DelegatingOAuth2TokenValidator<>(issuerAndTime, audience, tenant);
    }

    private static OAuth2TokenValidatorResult invalid(String description) {
        return OAuth2TokenValidatorResult.failure(
                new OAuth2Error(OAuth2ErrorCodes.INVALID_TOKEN, description, null));
    }
}
