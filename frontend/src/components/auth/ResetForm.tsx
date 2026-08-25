import { useState, type FormEvent } from "react";
import { Button } from "../common/Button";
import { AuthError } from "./AuthError";

interface ResetFormProps {
  onSubmit: (email: string) => Promise<void>;
  onBackToSignIn: () => void;
}

export function ResetForm({ onSubmit, onBackToSignIn }: ResetFormProps) {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitted, setSubmitted] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await onSubmit(email);
      setSubmitted(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  // Same confirmation regardless of whether the address exists -- never
  // reveal which emails are registered.
  if (submitted) {
    return (
      <div className="card-surface p-6">
        <h2 className="text-heading-section font-bold text-ink">Check your email</h2>
        <p className="mt-2 text-body text-ink-2">
          If an account exists for {email}, we've sent a link to reset the password.
        </p>
        <Button variant="secondary" className="mt-4 self-start" onClick={onBackToSignIn}>
          Back to sign in
        </Button>
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
      <div>
        <label htmlFor="reset-email" className="mb-1 block text-small text-ink-2">
          Email
        </label>
        <input
          id="reset-email"
          type="email"
          required
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="w-full rounded-control border border-line bg-surface p-3 text-body text-ink focus:border-sig focus:outline-none focus:ring-2 focus:ring-sig/30"
        />
      </div>

      {error && <AuthError message={error} />}

      <Button type="submit" disabled={submitting} className="self-start">
        {submitting ? "Working…" : "Send reset link"}
      </Button>
      <Button type="button" variant="ghost" className="self-start" onClick={onBackToSignIn}>
        Back to sign in
      </Button>
    </form>
  );
}
