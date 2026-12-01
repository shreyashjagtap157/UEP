package com.universalplatform.security;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;

class JwtTenantContextFilterTest {
    private static final UUID TENANT_ID = UUID.fromString("01901234-4444-7000-8000-000000000001");
    private final JwtTenantContextFilter filter = new JwtTenantContextFilter();
    private final RequestTenantContext tenantContext = new RequestTenantContext();

    @BeforeEach
    void clearPriorContext() {
        RequestTenantContext.clear();
        SecurityContextHolder.clearContext();
    }

    @AfterEach
    void clearThreadLocals() {
        RequestTenantContext.clear();
        SecurityContextHolder.clearContext();
    }

    @Test
    void establishesAndClearsTenantContextForValidJwt() throws Exception {
        authenticate(jwt(TENANT_ID.toString(), true));
        MockHttpServletResponse response = new MockHttpServletResponse();

        filter.doFilterInternal(request(), response, (req, res) ->
                assertThat(tenantContext.currentTenantId()).contains(TENANT_ID));

        assertThat(response.getStatus()).isEqualTo(200);
        assertThat(tenantContext.currentTenantId()).isEmpty();
    }

    @Test
    void allowsTenantlessJwtToReachPlatformScopedAuthorization() throws Exception {
        authenticate(jwt(null, false, true));
        MockHttpServletResponse response = new MockHttpServletResponse();
        boolean[] continued = {false};

        filter.doFilterInternal(request(), response, (req, res) -> {
            continued[0] = true;
            assertThat(tenantContext.currentTenantId()).isEmpty();
        });

        assertThat(response.getStatus()).isEqualTo(200);
        assertThat(continued[0]).isTrue();
        assertThat(tenantContext.currentTenantId()).isEmpty();
    }

    @Test
    void rejectsTenantlessJwtWithoutPlatformSuperAdminRole() throws Exception {
        authenticate(jwt(null, false));
        MockHttpServletResponse response = new MockHttpServletResponse();
        boolean[] continued = {false};

        filter.doFilterInternal(request(), response, (req, res) -> continued[0] = true);

        assertThat(response.getStatus()).isEqualTo(403);
        assertThat(response.getContentType()).startsWith("application/json");
        assertThat(response.getContentAsString())
                .contains("\"code\":\"TENANT_CONTEXT_REQUIRED\"");
        assertThat(continued[0]).isFalse();
        assertThat(tenantContext.currentTenantId()).isEmpty();
    }

    @Test
    void rejectsMalformedTenantClaimBeforeContinuingTheChain() throws Exception {
        authenticate(jwt("not-a-uuid", true));
        MockHttpServletResponse response = new MockHttpServletResponse();
        boolean[] continued = {false};

        filter.doFilterInternal(request(), response, (req, res) -> continued[0] = true);

        assertThat(response.getStatus()).isEqualTo(403);
        assertThat(response.getContentType()).startsWith("application/json");
        assertThat(response.getContentAsString())
                .contains("\"code\":\"TENANT_CONTEXT_REQUIRED\"")
                .contains("Authenticated tenant context is invalid");
        assertThat(continued[0]).isFalse();
        assertThat(tenantContext.currentTenantId()).isEmpty();
    }

    @Test
    void doesNotTranslateDownstreamIllegalArgumentIntoTenantFailure() {
        authenticate(jwt(TENANT_ID.toString(), true));
        MockHttpServletResponse response = new MockHttpServletResponse();

        assertThatThrownBy(() -> filter.doFilterInternal(request(), response, (req, res) -> {
            throw new IllegalArgumentException("downstream validation failure");
        })).isInstanceOf(IllegalArgumentException.class)
                .hasMessageContaining("downstream validation failure");

        assertThat(response.getStatus()).isEqualTo(200);
        assertThat(tenantContext.currentTenantId()).isEmpty();
    }

    @Test
    void resolvesTenantFromApiCredentialPrincipal() throws Exception {
        SecurityContextHolder.getContext().setAuthentication(new ApiCredentialAuthentication(
                new TestCredentialPrincipal(TENANT_ID), List.of()));
        MockHttpServletResponse response = new MockHttpServletResponse();

        filter.doFilterInternal(request(), response, (req, res) ->
                assertThat(tenantContext.currentTenantId()).contains(TENANT_ID));

        assertThat(response.getStatus()).isEqualTo(200);
        assertThat(tenantContext.currentTenantId()).isEmpty();
    }

    private static void authenticate(Jwt jwt) {
        SecurityContextHolder.getContext().setAuthentication(new JwtAuthenticationToken(jwt));
    }

    private static MockHttpServletRequest request() {
        return new MockHttpServletRequest("GET", "/api/v1/test");
    }

    private static Jwt jwt(String tenantId, boolean includeTenantClaim) {
        return jwt(tenantId, includeTenantClaim, false);
    }

    private static Jwt jwt(String tenantId, boolean includeTenantClaim, boolean platformSuperAdmin) {
        Instant now = Instant.now();
        Jwt.Builder builder = Jwt.withTokenValue("tenant-context-test")
                .header("alg", "RS256")
                .subject("tenant-context-user")
                .issuedAt(now.minusSeconds(30))
                .expiresAt(now.plusSeconds(300));
        if (includeTenantClaim) builder.claim("tenant_id", tenantId);
        if (platformSuperAdmin) {
            builder.claim("realm_access", Map.of("roles", List.of("platform_super_admin")));
        }
        return builder.build();
    }

    private record TestCredentialPrincipal(UUID credentialId, UUID tenantId, UUID membershipId, Set<String> scopes)
            implements ScopedCredentialPrincipal {
        TestCredentialPrincipal(UUID tenantId) {
            this(UUID.randomUUID(), tenantId, UUID.randomUUID(), Set.of("READ"));
        }
    }
}
