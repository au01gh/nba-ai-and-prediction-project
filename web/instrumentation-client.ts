import * as Sentry from "@sentry/nextjs";

// Errors in visitors' browsers (Step 8d). Off when the DSN is not set, as in local runs.
if (process.env.NEXT_PUBLIC_SENTRY_DSN) {
  Sentry.init({
    dsn: process.env.NEXT_PUBLIC_SENTRY_DSN,
    tracesSampleRate: 0.1,
    // Keep visitors' questions (sent in the /chat request body) and IP addresses out of Sentry.
    dataCollection: { userInfo: false, httpBodies: [] },
  });
}

export const onRouterTransitionStart = Sentry.captureRouterTransitionStart;
