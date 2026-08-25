import { createClient, type SupabaseClient } from "@supabase/supabase-js";

const supabaseUrl = import.meta.env.VITE_SUPABASE_URL;
const supabaseAnonKey = import.meta.env.VITE_SUPABASE_ANON_KEY;

export const isSupabaseConfigured = Boolean(supabaseUrl && supabaseAnonKey);

// The landing page and login/signup pages must keep working even if these
// env vars aren't set yet, so we avoid throwing here. The protected
// assessment routes instead show a clear "not configured" message (see
// RequireAuth) rather than a login form that could never succeed.
export const supabase: SupabaseClient | null = isSupabaseConfigured
  ? createClient(supabaseUrl, supabaseAnonKey)
  : null;

if (!isSupabaseConfigured) {
  console.warn(
    "VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY are not set -- login/sign up will be unavailable until frontend/.env is configured.",
  );
}
