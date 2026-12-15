import { Suspense, useEffect, type ReactNode } from "react";
import { Toaster } from "@/components/ui/toaster";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Routes, Route, useLocation } from "react-router";
import { ThemeProvider } from "./contexts/ThemeProvider";
import SentryErrorBoundary from "./components/SentryErrorBoundary";
import ChunkErrorBoundary from "./components/ChunkErrorBoundary";
import { lazyWithReload as lazy } from "./utils/chunkReload";
import Index from "./pages/Index";
// Every route except "/" is code-split; they load on first navigation.
const Preferences = lazy(() => import("./pages/Preferences/PreferencesPage"));
const Integrations = lazy(() => import("./pages/Integrations"));
const SlackConnect = lazy(() => import("./pages/SlackConnect"));
const Login = lazy(() => import("./pages/Login"));
const NotFound = lazy(() => import("./pages/NotFound"));
const PrivacyPolicy = lazy(() => import("./pages/PrivacyPolicy"));
const Support = lazy(() => import("./pages/Support"));
const TermsOfService = lazy(() => import("./pages/TermsOfService"));
const SubProcessors = lazy(() => import("./pages/SubProcessors"));
const AboutPomodoro = lazy(() => import("./pages/AboutPomodoro"));
import { usePreferencesTimerBridge } from "@/hooks/usePreferencesTimerBridge";
import { useTimerFinishedAlarm } from "@/hooks/useTimerFinishedAlarm";
import { useOnTimerFinished } from "@/hooks/useOnTimerFinished";
import { useDocumentTitleTimer } from "@/hooks/useDocumentTitleTimer";
import { useTimerElapsedDetector, useTimerRealtime } from "@focusdive/timer";
import { initAuth } from "@focusdive/auth";

function AuthEffects() {
  useEffect(() => {
    void initAuth();
  }, []);
  return null;
}

function TimerEffects() {
  useTimerRealtime();
  useTimerElapsedDetector();
  useOnTimerFinished();
  usePreferencesTimerBridge();
  useTimerFinishedAlarm();
  useDocumentTitleTimer();
  return null;
}

function RouteChunkBoundary({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  return <ChunkErrorBoundary resetKey={pathname}>{children}</ChunkErrorBoundary>;
}

const queryClient = new QueryClient();

const App = () => (
  <SentryErrorBoundary>
    <ThemeProvider defaultTheme="system" storageKey="focus-dive-theme">
      <QueryClientProvider client={queryClient}>
        <TooltipProvider>
          <AuthEffects />
          <TimerEffects />
          <Toaster />
          <Sonner />
          <BrowserRouter>
            <RouteChunkBoundary>
              <Suspense fallback={null}>
                <Routes>
                  <Route path="/login" element={<Login />} />
                  <Route path="/" element={<Index />} />
                  <Route path="/about-pomodoro" element={<AboutPomodoro />} />
                  <Route path="/preferences" element={<Preferences />} />
                  <Route path="/integrations" element={<Integrations />} />
                  <Route path="/integrations/slack" element={<Integrations />} />
                  <Route path="/slack/connect" element={<SlackConnect />} />
                  <Route path="/privacy-policy" element={<PrivacyPolicy />} />
                  <Route path="/support" element={<Support />} />
                  <Route path="/terms-of-service" element={<TermsOfService />} />
                  <Route path="/sub-processors" element={<SubProcessors />} />
                  {/* ADD ALL CUSTOM ROUTES ABOVE THE CATCH-ALL "*" ROUTE */}
                  <Route path="*" element={<NotFound />} />
                </Routes>
              </Suspense>
            </RouteChunkBoundary>
          </BrowserRouter>
        </TooltipProvider>
      </QueryClientProvider>
    </ThemeProvider>
  </SentryErrorBoundary>
);

export default App;
