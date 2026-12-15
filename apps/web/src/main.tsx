import { createRoot } from 'react-dom/client'
import * as Sentry from "@sentry/react";
import App from './App.tsx'
import { installPreloadErrorReload } from './utils/chunkReload'
import './index.css'

// Initialize Sentry only if DSN is provided
const sentryDsn = import.meta.env.VITE_SENTRY_DSN;

if (sentryDsn) {
  Sentry.init({
    dsn: sentryDsn,
    // Replay is added lazily below, once the page has loaded.
    integrations: [Sentry.browserTracingIntegration()],
    // Performance Monitoring
    tracesSampleRate: 1.0, // Capture 100% of the transactions
    // Set 'tracePropagationTargets' to control for which URLs distributed tracing should be enabled
    tracePropagationTargets: ["localhost", /^https:\/\/api\.focusdive\.app\//, /^https:\/\/.*\.focusdive\.app\//],
    // Session Replay
    replaysSessionSampleRate: 0.1, // This sets the sample rate at 10%. You may want to change it to 100% while in development and then sample at a lower rate in production.
    replaysOnErrorSampleRate: 1.0, // If you're not already sampling the entire session, change the sample rate to 100% when sampling sessions where errors occur.
    // Sentry 11 collects more data by default when `dataCollection` is unset
    // (it replaced `sendDefaultPii`). Send no user info, cookies or bodies, and
    // keep the Slack OAuth `code`/`state` query params out of URLs (sensitive
    // keys such as tokens are always filtered by Sentry).
    dataCollection: {
      userInfo: false,
      cookies: false,
      httpBodies: [],
      urlQueryParams: { deny: ["code", "state"] },
    },
  });

  const addReplay = () =>
    import("./sentryReplay")
      .then(({ createReplay }) => Sentry.addIntegration(createReplay()))
      .catch((err) => console.warn("Sentry Replay could not be loaded", err));
  if (document.readyState === "complete") void addReplay();
  else window.addEventListener("load", () => void addReplay(), { once: true });
} else {
  console.warn('Sentry DSN not provided - error monitoring disabled');
}

installPreloadErrorReload();

// React 19 root error hooks. Render errors inside the tree are already
// reported by <SentryErrorBoundary>, so only uncaught/recoverable ones here.
createRoot(document.getElementById("root")!, {
  onUncaughtError: Sentry.reactErrorHandler(),
  onRecoverableError: Sentry.reactErrorHandler(),
}).render(<App />);
