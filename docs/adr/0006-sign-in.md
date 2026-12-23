# 0006: Sign-in is a provider's signed token; Hani checks it and keeps only the user id

Status: accepted

## Decision
- The learner signs in with an identity provider (any OIDC one: Clerk, Supabase, Auth0, Google). The app sends its token as `Authorization: Bearer <token>`; the API never sees a password.
- The API checks the signature against the provider's public keys (JWKS, fetched once and cached, refetched for an unknown key id), and the issuer, audience, expiry (30 s leeway) and subject. Only RS256 and ES256: a shared-secret or unsigned token is refused.
- The token's subject is the user id. The first request creates the `users` row; email is kept when the token has one, so `users.email` is now optional (migration `10d1265141c1`).
- Which provider is configuration only: `AUTH_ISSUER`, `AUTH_AUDIENCE`, optional `AUTH_JWKS_URL`.
- `X-User-Id` stays for local development and is accepted only when `ENVIRONMENT=development`.

## Evidence
- `tests/test_auth.py`: a valid token passes; wrong key, expired, wrong issuer, wrong audience, no subject, a subject too long for an id, a shared-secret token and an unsigned token are all refused.
- End to end with a local JWKS server and the real API: good token 201 and a user row with its email; forged token 401; no credentials 401; in production the dev header is 401 and a good token 201.

## Not yet
- Choosing the provider and testing with its real tokens. A learner deleting their account (and their memory) with it.
