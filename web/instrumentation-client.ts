import * as Sentry from "@sentry/nextjs";

// browser errors, off without a DSN
if (process.env.NEXT_PUBLIC_SENTRY_DSN) {
  Sentry.init({
    dsn: process.env.NEXT_PUBLIC_SENTRY_DSN,
    tracesSampleRate: 0.1,
    // keep visitors' questions and IP addresses out of Sentry
    dataCollection: { userInfo: false, httpBodies: [] },
  });
}

export const onRouterTransitionStart = Sentry.captureRouterTransitionStart;