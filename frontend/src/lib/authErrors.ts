import type { AuthError } from "@supabase/supabase-js";

// Never surface a raw Supabase/GoTrue error message to the user. Codes are
// the real values from @supabase/auth-js's ErrorCode type (checked against
// the installed package, not guessed) -- anything not explicitly mapped
// here falls back to the generic message rather than leaking SDK text.
const GENERIC_MESSAGE = "Something went wrong. Please try again.";

const MESSAGES_BY_CODE: Partial<Record<string, string>> = {
  invalid_credentials: "That email and password do not match an account.",
  email_not_confirmed: "Confirm your email address before signing in.",
  email_exists: "An account with that email already exists.",
  user_already_exists: "An account with that email already exists.",
  weak_password: "Choose a stronger password.",
  same_password: "That's your current password -- choose a different one.",
  over_email_send_rate_limit: "Too many attempts. Wait a moment and try again.",
  over_request_rate_limit: "Too many attempts. Wait a moment and try again.",
  signup_disabled: "Sign-ups are currently disabled.",
  email_address_invalid: "Enter a valid email address.",
  user_banned: "This account has been disabled.",
};

export function mapAuthError(error: AuthError): string {
  return (error.code && MESSAGES_BY_CODE[error.code]) || GENERIC_MESSAGE;
}
