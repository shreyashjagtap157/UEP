package com.universalplatform.security;

import com.universalplatform.security.ScopedCredentialPrincipal;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.util.Map;
import java.util.UUID;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.web.filter.OncePerRequestFilter;

final class JwtTenantContextFilter extends OncePerRequestFilter {
    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        try {
            Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
            Object principal = authentication == null ? null : authentication.getPrincipal();
            if (principal instanceof ScopedCredentialPrincipal api) {
                RequestTenantContext.set(api.tenantId());
            } else if (authentication instanceof JwtAuthenticationToken token) {
                Map<String, Object> claims = token.getToken().getClaims();
                // A JWT without tenant_id may still represent a platform-scoped
                // administrator. Tenant-scoped operations remain fail-closed:
                // TenantContext.requireTenantId() raises the structured 403
                // response unless a valid tenant claim was established here.
                if (claims.containsKey("tenant_id")) {
                    UUID tenantId;
                    try {
                        tenantId = parseTenantIdClaim(claims.get("tenant_id"));
                    } catch (IllegalArgumentException invalidTenantClaim) {
                        response.setStatus(HttpServletResponse.SC_FORBIDDEN);
                        response.setCharacterEncoding("UTF-8");
                        response.setContentType("application/json");
                        response.getWriter().write(
                                "{\"code\":\"TENANT_CONTEXT_REQUIRED\","
                                        + "\"message\":\"Authenticated tenant context is invalid\"}");
                        return;
                    }
                    RequestTenantContext.set(tenantId);
                }
            }
            chain.doFilter(request, response);
        } finally {
            RequestTenantContext.clear();
        }
    }

    private static UUID parseTenantIdClaim(Object claim) {
        if (!(claim instanceof String tenantId) || tenantId.isBlank()) {
            throw new IllegalArgumentException("JWT tenant_id claim must be a nonblank UUID string.");
        }
        UUID parsed = UUID.fromString(tenantId);
        if (!parsed.toString().equalsIgnoreCase(tenantId)) {
            throw new IllegalArgumentException("JWT tenant_id claim must use canonical UUID format.");
        }
        return parsed;
    }
}
