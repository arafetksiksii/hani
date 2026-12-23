import { Auth0Client } from "@auth0/nextjs-auth0/server";

/** Auth0 runs only when it is configured; otherwise the app falls back to the development sign-in. */
export const auth0Enabled = Boolean(process.env.AUTH0_DOMAIN && process.env.AUTH0_AUDIENCE);

export const auth0 = auth0Enabled
  ? new Auth0Client({
      authorizationParameters: {
        audience: process.env.AUTH0_AUDIENCE,
        scope: "openid profile email offline_access",
      },
    })
  : null;
