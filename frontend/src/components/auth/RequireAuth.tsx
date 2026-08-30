import type { ReactNode } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import type { StaffRole } from "../../context/AuthContext";
import { useAuth } from "../../context/AuthContext";
import { useTimedOut } from "../../hooks/useTimedOut";
import { isSupabaseConfigured } from "../../lib/supabaseClient";
import { PendingApprovalPage } from "../../pages/PendingApprovalPage";
import { Button } from "../common/Button";
import { ErrorBanner } from "../common/ErrorBanner";
import { Spinner } from "../common/Spinner";

// A hang here means the network call itself never resolved -- a spinner
// with no way out is a dead end for the user, not just an inconvenience.
const STUCK_TIMEOUT_MS = 6000;

function CenteredSpinner() {
  return (
    <div className="flex flex-1 items-center justify-center py-24">
      <Spinner />
    </div>
  );
}

function StuckState({ message }: { message: string }) {
  const { signOut } = useAuth();
  const navigate = useNavigate();

  const handleSignOut = async () => {
    await signOut();
    navigate("/sign-in");
  };

  return (
    <div className="mx-auto w-full max-w-lg px-6 py-12">
      <ErrorBanner message={message} onRetry={() => window.location.reload()} />
      <Button variant="secondary" className="mt-4" onClick={handleSignOut}>
        Sign out
      </Button>
    </div>
  );
}

export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  const timedOut = useTimedOut(loading, STUCK_TIMEOUT_MS);

  if (!isSupabaseConfigured) {
    return (
      <div className="mx-auto w-full max-w-lg px-6 py-12">
        <ErrorBanner message="Authentication isn't configured yet. Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in frontend/.env to access this page." />
      </div>
    );
  }

  // getSession() is async even for a valid cached session, so without this
  // gate an already-logged-in user refreshing a protected page would
  // flash-redirect to /sign-in before their session resolves.
  if (loading) {
    if (timedOut) {
      return <StuckState message="This is taking longer than expected. Your session couldn't be confirmed." />;
    }
    return <CenteredSpinner />;
  }

  if (!user) {
    return <Navigate to="/sign-in" replace state={{ from: location }} />;
  }

  return <>{children}</>;
}

export function RedirectIfAuthenticated({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const timedOut = useTimedOut(isSupabaseConfigured && loading, STUCK_TIMEOUT_MS);

  if (isSupabaseConfigured && loading) {
    if (timedOut) {
      return <StuckState message="This is taking longer than expected. Your session couldn't be confirmed." />;
    }
    return <CenteredSpinner />;
  }

  if (user) {
    // Not "/" -- this fires the instant AuthContext's user becomes truthy,
    // which races the in-page navigate() inside SignInPage's own
    // handleSignIn (both are triggered by the same signIn() call). Whichever
    // one wins used to matter, landing the user on "/" instead of the
    // dashboard they just signed in for; pointing both at the same
    // destination makes the race harmless instead of trying to eliminate it.
    // RequireActiveAccount still branches correctly from here for a pending/
    // disabled account.
    return <Navigate to="/dashboard" replace />;
  }

  return <>{children}</>;
}

// Guards everything under /dashboard, AND /input, /analysis, /results --
// every route that can either read school data or submit a real assessment
// to a third-party AI service needs an approved (active) account, not just
// a session. RequireAuth alone is deliberately kept weaker than this: it's
// also used by /reset-password, which must work regardless of account
// status (a locked-out pending/disabled account still needs to be able to
// reset their password), so the active-status check can't just live there.
//
// This used to be dashboard-only ("RequireDashboard") on the theory that
// /input/analysis/results only needed a session -- that was wrong. A
// pending or disabled account could reach the full assessment flow and
// submit a real child's handwriting sample to Gemini, because nothing
// below RequireAuth ever checked profile.status outside of /dashboard.
// Route protection is enforced here (client-side, since this project is a
// Vite SPA with no server middleware) with RLS as the real security
// boundary underneath -- this component is a UX gate, not the access-
// control layer itself. (RLS already independently blocks a pending/
// disabled account's screenings insert via current_user_is_active() -- this
// fixes the UX-level hole that let them reach the point of trying.)
export function RequireActiveAccount({ children }: { children: ReactNode }) {
  const { user, profile, loading } = useAuth();
  const location = useLocation();
  const sessionTimedOut = useTimedOut(loading, STUCK_TIMEOUT_MS);
  const profileTimedOut = useTimedOut(Boolean(user) && !profile, STUCK_TIMEOUT_MS);

  if (!isSupabaseConfigured) {
    return (
      <div className="mx-auto w-full max-w-lg px-6 py-12">
        <ErrorBanner message="Authentication isn't configured yet. Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in frontend/.env to access this page." />
      </div>
    );
  }

  if (loading) {
    if (sessionTimedOut) {
      return <StuckState message="This is taking longer than expected. Your session couldn't be confirmed." />;
    }
    return <CenteredSpinner />;
  }

  if (!user) {
    return <Navigate to="/sign-in" replace state={{ from: location }} />;
  }

  // profile can be briefly null right after sign-in (its fetch is a separate
  // async chain from signIn() itself) as well as while genuinely unresolved
  // -- either way, not a decision state, so wait rather than guess. But
  // waiting forever isn't acceptable either -- if this never resolves,
  // give the user a way out instead of a permanent spinner.
  if (!profile) {
    if (profileTimedOut) {
      return <StuckState message="We couldn't load your account. This may be a temporary issue." />;
    }
    return <CenteredSpinner />;
  }

  if (profile.status === "pending" || profile.status === "disabled") {
    return <PendingApprovalPage status={profile.status} />;
  }

  return <>{children}</>;
}

// Nest inside RequireActiveAccount, which already guarantees an active
// account by the time this runs: <RequireActiveAccount><RequireRole role="Administrator">.
// Guarding in the router is necessary but not sufficient on its own -- RLS
// is what actually stops a Counsellor from reading Staff-only data even if
// this check were bypassed or the nav item just hidden.
export function RequireRole({ role, children }: { role: StaffRole; children: ReactNode }) {
  const { profile } = useAuth();

  if (profile?.role !== role) {
    return <Navigate to="/dashboard" replace />;
  }

  return <>{children}</>;
}
