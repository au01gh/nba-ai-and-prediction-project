import * as Sentry from "@sentry/nextjs";

// browser errors, off without a dsn
if (process.env.NEXT_PUBLIC_SENTRY_DSN) {
  Sentry.init({
    dsn: process.env.NEXT_PUBLIC_SENTRY_DSN,
    tracesSampleRate: 0.1,
    // keep visitors' questions and ip addresses out of sentry
    dataCollection: { userInfo: false, httpBodies: [] }
  });
}

export const onRouterTransitionStart = Sentry.captureRouterTransitionStart;