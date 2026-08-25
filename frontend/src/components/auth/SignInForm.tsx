import { useState, type FormEvent } from "react";
import { Button } from "../common/Button";
import { AuthError } from "./AuthError";
import { PasswordInput } from "./PasswordInput";

interface SignInFormProps {
  onSubmit: (email: string, password: string) => Promise<void>;
  onForgotPassword: () => void;
}

export function SignInForm({ onSubmit, onForgotPassword }: SignInFormProps) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await onSubmit(email, password);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
      <div>
        <label htmlFor="signin-email" className="mb-1 block text-small text-ink-2">
          Email
        </label>
        <input
          id="signin-email"
          type="email"
          required
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="w-full rounded-control border border-line bg-surface p-3 text-body text-ink focus:border-sig focus:outline-none focus:ring-2 focus:ring-sig/30"
        />
      </div>
      <div>
        <label htmlFor="signin-password" className="mb-1 block text-small text-ink-2">
          Password
        </label>
        <PasswordInput
          id="signin-password"
          minLength={6}
          autoComplete="current-password"
          value={password}
          onChange={setPassword}
        />
      </div>

      {error && <AuthError message={error} />}

      <Button type="submit" disabled={submitting} className="self-start">
        {submitting ? "Working…" : "Sign in"}
      </Button>
      <Button type="button" variant="ghost" className="self-start" onClick={onForgotPassword}>
        Forgot your password?
      </Button>
    </form>
  );
}
