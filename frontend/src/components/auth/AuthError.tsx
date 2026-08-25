import { AlertCircle } from "lucide-react";

// Deliberately not the boxed ErrorBanner used elsewhere -- the auth-screen
// spec calls for "a single amber line beneath the form with a small alert
// icon", not a bordered banner.
export function AuthError({ message }: { message: string }) {
  return (
    <p role="alert" className="flex items-center gap-2 text-sm text-flag">
      <AlertCircle className="size-4 shrink-0" aria-hidden="true" />
      {message}
    </p>
  );
}
