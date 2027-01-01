# NexSearch architecture notes

## Request flow

```text
Browser
  |
  +--> Cloudflare Worker proxy
  |       |
  |       +--> destination website
  |
  +--> Worker search endpoints
          |
          +--> restricted search relay
                    |
                    +--> supported search / suggestion hosts
```

The browser-facing Worker is responsible for routing requests through the relay and rewriting supported page resources. A separate relay is used for search services that do not accept requests from Cloudflare Worker addresses. Cross-origin reads are allowed only from the production NexSearch origin and the documented local preview origins; additional preview origins must be explicitly configured with the `APP_ORIGINS` Worker variable.

## Key decisions

### ADR-001: Keep browser preferences local

Shortcuts, recent searches, and visited-site history are stored in browser local storage. This avoids requiring an account or application database for those preferences.

**Trade-off:** Preferences do not automatically synchronize across devices and can be cleared by the browser.

### ADR-002: Separate the search relay

The search relay is a separate Node service with a shared secret and a restricted set of upstream hosts.

**Trade-off:** This introduces another service to deploy and monitor. Secret rotation, availability, and strict host allowlisting are operational responsibilities.

### ADR-003: Fail closed when a page cannot be safely rewritten

The project describes blocking requests that cannot be rewritten rather than silently allowing a direct navigation path.

**Trade-off:** Some sites may not work correctly through the relay. Compatibility and privacy behavior must be tested per site.

## Security and privacy boundaries

- Treat remote page content as untrusted.
- Keep relay credentials server-side.
- Do not expose wildcard CORS on the proxy. Allow browser reads only from explicitly trusted NexSearch origins.
- Keep the default origin list synchronized with the deployed frontend; use `APP_ORIGINS` only for known preview or custom domains.
- Maintain a strict upstream host allowlist.
- Review redirects and rewritten resource URLs for possible direct-network escape paths.
- Do not describe the relay as providing complete anonymity. Browser fingerprinting, account sign-in, endpoint behavior, and other signals are outside the narrow claim that a destination sees the relay address instead of the visitor's direct IP.

## Validation still needed

Documented limits include a default maximum upstream response size. Before making scale claims, measure concurrent requests, response sizes, timeout behavior, error rates, and Worker/relay resource limits. No load-test results or coverage percentage are claimed in this document.
