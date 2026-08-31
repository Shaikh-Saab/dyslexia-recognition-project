import { lazy, Suspense, useState } from "react";
import { useLocation, useNavigate, type Location } from "react-router-dom";
import { Network } from "lucide-react";
import { RequestAccessForm } from "../components/auth/RequestAccessForm";
import { ResetForm } from "../components/auth/ResetForm";
import { SignInForm } from "../components/auth/SignInForm";
import type { SignUpInput } from "../context/AuthContext";
import { useAuth } from "../context/AuthContext";
import { useMotionPreference } from "../context/MotionPreferenceContext";
import { usePrefersReducedMotion } from "../hooks/usePrefersReducedMotion";

const HeroBackdrop = lazy(() => import("../components/ui/hero/HeroBackdrop"));

type Mode = "sign-in" | "request-access" | "reset";
type SignUpOutcome = "confirmation_required" | "email_already_registered";

// Full viewport, no app chrome -- this route is rendered as a sibling of
// AppShell in App.tsx, not inside it, so there's no Header/Footer/
// DisclaimerBanner here by design. Step 14: full-intensity HeroBackdrop,
// same as LandingPage -- fixed behind both panels; the left panel's own
// bg-void is gone (it used to be the whole background, now it's just the
// Suspense-fallback colour while the backdrop itself lazy-loads), and the
// right panel's existing bg-base/55 + backdrop-blur-[20px] already reads
// the same backdrop through it, softened, exactly like the translucent
// panels on the public site.
export function SignInPage() {
  const { signIn, signUp, requestReset } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const { motionEnabled } = useMotionPreference();
  const prefersReducedMotion = usePrefersReducedMotion();
  const [mode, setMode] = useState<Mode>("sign-in");
  const [outcome, setOutcome] = useState<SignUpOutcome | null>(null);

  const handleSignIn = async (email: string, password: string) => {
    await signIn(email, password);
    // Send the user back to whichever protected page redirected them here
    // (see RequireAuth/RequireActiveAccount). This only works because password
    // sign-in never navigates away from the page -- a redirect-based method
    // (OAuth, magic link) would remount the app and lose this in-memory
    // round trip.
    const from = (location.state as { from?: Location } | null)?.from;
    const redirectTo = from ? from.pathname + from.search : "/dashboard";
    navigate(redirectTo, { replace: true });
  };

  const handleRequestAccess = async (input: SignUpInput) => {
    const { status } = await signUp(input);
    if (status === "signed_in") {
      // New accounts are 'pending' -- RequireActiveAccount shows the holding
      // screen automatically, no special-casing needed here.
      navigate("/dashboard", { replace: true });
    } else {
      setOutcome(status);
    }
  };

  const switchMode = (next: Mode) => {
    setOutcome(null);
    setMode(next);
  };

  return (
    <div className="relative flex min-h-screen w-full bg-void">
      <Suspense fallback={null}>
        <HeroBackdrop intensity="full" motionEnabled={motionEnabled} className="fixed inset-0 z-0 h-full w-full" />
      </Suspense>

      <div className="relative z-10 hidden min-[980px]:flex min-[980px]:w-[54%] flex-col justify-between px-16 py-14">
        <div className="flex items-center gap-2">
          <Network className="size-5 text-sig" aria-hidden="true" />
          <div className="flex flex-col">
            <span className="text-body font-bold text-ink">Early Risk Assessment System</span>
            <span className="eyebrow mt-1">Practitioner console</span>
          </div>
        </div>

        <div className="max-w-[380px]">
          <h1 className="text-heading-page font-bold text-ink">A signal, not a verdict.</h1>
          <p className="mt-4 text-body text-ink-2">
            Results are preliminary indicators drawn from handwriting and writing samples. Each one exists to start a
            conversation with a qualified educational psychologist -- never to replace it.
          </p>
          <div className="mt-6 flex items-center gap-2">
            <span
              className={`size-2 rounded-full bg-pulse ${prefersReducedMotion ? "" : "animate-pulse"}`}
              aria-hidden="true"
            />
            <span className="eyebrow">Model idle · gemini-3.5-flash</span>
          </div>
        </div>

        <p className="eyebrow">Aligned with UN SDG 4 · Quality Education</p>
      </div>

      <div className="relative z-10 flex w-full min-[980px]:w-[46%] items-center justify-center bg-base/55 px-6 py-12 backdrop-blur-[20px]">
        <div className="w-full max-w-[376px]">
          {mode !== "reset" && (
            <div className="mb-8 flex rounded-control border border-line bg-raised p-1" role="tablist">
              <button
                type="button"
                role="tab"
                onClick={() => switchMode("sign-in")}
                aria-selected={mode === "sign-in"}
                className={`flex-1 rounded-[6px] px-3 py-2 text-small font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sig ${
                  mode === "sign-in" ? "bg-sig-dim text-ink" : "text-ink-2 hover:text-ink"
                }`}
              >
                Sign in
              </button>
              <button
                type="button"
                role="tab"
                onClick={() => switchMode("request-access")}
                aria-selected={mode === "request-access"}
                className={`flex-1 rounded-[6px] px-3 py-2 text-small font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sig ${
                  mode === "request-access" ? "bg-sig-dim text-ink" : "text-ink-2 hover:text-ink"
                }`}
              >
                Request access
              </button>
            </div>
          )}

          {mode === "sign-in" && <SignInForm onSubmit={handleSignIn} onForgotPassword={() => switchMode("reset")} />}

          {mode === "request-access" && outcome === null && <RequestAccessForm onSubmit={handleRequestAccess} />}

          {mode === "request-access" && outcome === "confirmation_required" && (
            <div className="card-surface p-6">
              <h2 className="text-heading-section font-bold text-ink">Check your email</h2>
              <p className="mt-2 text-body text-ink-2">
                We've sent a confirmation link to your email address. Follow it to finish creating your account, then
                sign in.
              </p>
              <button
                type="button"
                onClick={() => switchMode("sign-in")}
                className="mt-4 text-small text-sig hover:underline"
              >
                Back to sign in
              </button>
            </div>
          )}

          {mode === "request-access" && outcome === "email_already_registered" && (
            <div className="card-surface p-6">
              <h2 className="text-heading-section font-bold text-ink">Account already exists</h2>
              <p className="mt-2 text-body text-ink-2">
                An account with this email address already exists. Try signing in instead, or use a different email
                to request access.
              </p>
              <button
                type="button"
                onClick={() => switchMode("sign-in")}
                className="mt-4 text-small text-sig hover:underline"
              >
                Go to sign in
              </button>
            </div>
          )}

          {mode === "reset" && <ResetForm onSubmit={requestReset} onBackToSignIn={() => switchMode("sign-in")} />}
        </div>
      </div>
    </div>
  );
}
