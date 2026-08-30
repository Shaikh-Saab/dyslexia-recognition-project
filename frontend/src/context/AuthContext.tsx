import type { Session, User } from "@supabase/supabase-js";
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { mapAuthError } from "../lib/authErrors";
import { isSupabaseConfigured, supabase } from "../lib/supabaseClient";

export type StaffRole = "Teacher" | "Counsellor" | "Administrator";
export type AccountStatus = "pending" | "active" | "disabled";

export interface Profile {
  id: string;
  username: string;
  fullName: string | null;
  role: StaffRole;
  status: AccountStatus;
  schoolId: string;
}

interface AuthState {
  session: Session | null;
  user: User | null;
  profile: Profile | null;
  loading: boolean;
}

interface SignUpResult {
  status: "signed_in" | "confirmation_required" | "email_already_registered";
}

export interface SignUpInput {
  email: string;
  password: string;
  username: string;
  fullName: string;
  // A hint shown to the approving Administrator only -- handle_new_user()
  // never reads this, so it cannot grant a role. See requested_role on
  // profiles.
  requestedRole: StaffRole;
}

interface AuthContextValue extends AuthState {
  signUp: (input: SignUpInput) => Promise<SignUpResult>;
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  requestReset: (email: string) => Promise<void>;
  updatePassword: (password: string) => Promise<void>;
  checkUsernameAvailable: (username: string) => Promise<boolean>;
}

const NOT_CONFIGURED_MESSAGE =
  "Login/sign up isn't configured yet. Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in frontend/.env.";

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

function toProfile(row: {
  id: string;
  username: string;
  full_name: string | null;
  role: StaffRole;
  status: AccountStatus;
  school_id: string;
}): Profile {
  return {
    id: row.id,
    username: row.username,
    fullName: row.full_name,
    role: row.role,
    status: row.status,
    schoolId: row.school_id,
  };
}

async function fetchProfile(userId: string): Promise<Profile | null> {
  if (!supabase) return null;
  const { data, error } = await supabase
    .from("profiles")
    .select("id, username, full_name, role, status, school_id")
    .eq("id", userId)
    .maybeSingle();
  // A signed-in user with no profile row would be a real bug (handle_new_user()
  // runs in the same transaction as the auth.users insert, so this should be
  // unreachable) -- fail closed to null rather than throw, since callers
  // already treat null profile as "not yet resolved / not usable".
  if (error || !data) return null;
  return toProfile(data);
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loading, setLoading] = useState(isSupabaseConfigured);
  // getSession() below and onAuthStateChange's own immediate "INITIAL_SESSION"
  // event both resolve for the SAME signed-in user on every page load -- two
  // independent code paths, each unconditionally calling fetchProfile() and
  // then setProfile() with a brand-new object. Under StrictMode's
  // mount->cleanup->remount dev cycle that alone is up to 4 real network
  // requests before anything else even runs, and every downstream component
  // whose effect depends on `profile` re-fires once per one of those object
  // swaps rather than once per actual sign-in. This ref makes a refetch for
  // the same user id a no-op; it survives StrictMode's synthetic remount
  // (refs aren't reset by it), so that cycle becomes a real no-op instead of
  // a real duplicate request.
  const fetchedForUserId = useRef<string | null>(null);

  useEffect(() => {
    if (!supabase) return;
    let cancelled = false;

    const resolveProfile = async (userId: string | null) => {
      if (userId === null) {
        fetchedForUserId.current = null;
        setProfile(null);
        return;
      }
      if (fetchedForUserId.current === userId) return;
      fetchedForUserId.current = userId;
      const nextProfile = await fetchProfile(userId);
      if (cancelled) return;
      setProfile(nextProfile);
    };

    supabase.auth.getSession().then(async ({ data }) => {
      setSession(data.session);
      await resolveProfile(data.session?.user.id ?? null);
      if (cancelled) return;
      setLoading(false);
    });

    const { data: subscription } = supabase.auth.onAuthStateChange((event, newSession) => {
      setSession(newSession);
      // TOKEN_REFRESHED keeps the same user -- profile can't have changed,
      // so skip the round-trip rather than refetch on every silent refresh.
      if (event === "TOKEN_REFRESHED") return;
      resolveProfile(newSession?.user.id ?? null);
    });

    return () => {
      cancelled = true;
      subscription.subscription.unsubscribe();
    };
  }, []);

  const signUp = async ({ email, password, username, fullName, requestedRole }: SignUpInput): Promise<SignUpResult> => {
    if (!supabase) throw new Error(NOT_CONFIGURED_MESSAGE);
    const { data, error } = await supabase.auth.signUp({
      email,
      password,
      options: {
        // requested_role is read by the capture_requested_role() trigger and
        // written to profiles.requested_role -- a display-only hint for
        // whoever approves the account. It has no bearing on the real role,
        // which handle_new_user() always sets to 'Teacher' regardless of
        // what's sent here.
        data: { username, full_name: fullName, requested_role: requestedRole },
        // Without this, the confirmation email redirects to whatever "Site
        // URL" is configured in the Supabase dashboard (defaults to a
        // placeholder that doesn't match this app), which is why the link
        // was unreachable. window.location.origin adapts automatically
        // whether the app is opened via localhost or a LAN IP.
        emailRedirectTo: `${window.location.origin}/`,
      },
    });
    if (error) throw new Error(mapAuthError(error));
    // Supabase returns a fake-success response (a user with no identities)
    // instead of an error when the email already belongs to an existing
    // account and email confirmation is required -- this avoids leaking
    // which emails are registered. Detect that case explicitly.
    if (data.user?.identities?.length === 0) {
      return { status: "email_already_registered" };
    }
    if (!data.session) {
      return { status: "confirmation_required" };
    }
    return { status: "signed_in" };
  };

  const checkUsernameAvailable = async (username: string): Promise<boolean> => {
    if (!supabase) return true;
    const { data, error } = await supabase.rpc("is_username_available", { check_username: username });
    // Fail open on check errors -- this is just a pre-submit UX hint, real
    // uniqueness is still enforced server-side by the profiles table.
    if (error) return true;
    return Boolean(data);
  };

  const signIn = async (email: string, password: string): Promise<void> => {
    if (!supabase) throw new Error(NOT_CONFIGURED_MESSAGE);
    const { error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) throw new Error(mapAuthError(error));
  };

  const signOut = async (): Promise<void> => {
    if (!supabase) throw new Error(NOT_CONFIGURED_MESSAGE);
    const { error } = await supabase.auth.signOut();
    if (error) throw new Error(mapAuthError(error));
  };

  const requestReset = async (email: string): Promise<void> => {
    if (!supabase) throw new Error(NOT_CONFIGURED_MESSAGE);
    // Points at /reset-password (UpdatePasswordPage), not "/" -- the SDK's
    // default flowType ('implicit') plus detectSessionInUrl (on by default,
    // confirmed against the installed package rather than assumed) means
    // clicking the emailed link auto-establishes a real session from the
    // URL fragment and fires onAuthStateChange('PASSWORD_RECOVERY', ...).
    // Landing that on the public homepage with no form to act on it would
    // silently sign the user in and leave the actual password unchanged.
    const { error } = await supabase.auth.resetPasswordForEmail(email, {
      redirectTo: `${window.location.origin}/reset-password`,
    });
    // Deliberately not special-cased on error: the reset form shows the same
    // confirmation regardless of whether the address exists (see the copy
    // deck's reset-flow requirement), so a real failure here (rate limit,
    // misconfiguration) is the only thing that should ever throw.
    if (error) throw new Error(mapAuthError(error));
  };

  const updatePassword = async (password: string): Promise<void> => {
    if (!supabase) throw new Error(NOT_CONFIGURED_MESSAGE);
    // Requires an active session -- either a normal signed-in session (this
    // doubles as a general "change my password" call) or the recovery
    // session established by the redirect above.
    const { error } = await supabase.auth.updateUser({ password });
    if (error) throw new Error(mapAuthError(error));
  };

  const value: AuthContextValue = {
    session,
    user: session?.user ?? null,
    profile,
    loading,
    signUp,
    signIn,
    signOut,
    requestReset,
    updatePassword,
    checkUsernameAvailable,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within an AuthProvider");
  return ctx;
}
