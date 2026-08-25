import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { AuthError } from "../components/auth/AuthError";
import { PasswordInput } from "../components/auth/PasswordInput";
import { PasswordStrengthMeter } from "../components/auth/PasswordStrengthMeter";
import { Button } from "../components/common/Button";
import { useAuth } from "../context/AuthContext";
import { scorePassword } from "../lib/passwordStrength";

const MIN_PASSWORD_SCORE = 3;

interface FieldErrors {
  password?: string;
  confirmPassword?: string;
}

// Landing page for the link resetPasswordForEmail() sends -- see the
// comment on requestReset() in AuthContext.tsx for why this route has to
// exist at all: the SDK auto-establishes a session from the emailed link's
// URL fragment, and without a form here to act on it, that session just
// goes nowhere. Gated by RequireAuth in App.tsx (needs *a* session, not an
// active/approved one -- password reset must work regardless of account
// status).
export function UpdatePasswordPage() {
  const { updatePassword } = useAuth();
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const validate = (): FieldErrors => {
    const errors: FieldErrors = {};
    if (password.length < 6 || scorePassword(password) < MIN_PASSWORD_SCORE) {
      errors.password = "Choose a stronger password.";
    }
    if (confirmPassword !== password) {
      errors.confirmPassword = "Passwords do not match.";
    }
    return errors;
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const errors = validate();
    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors);
      return;
    }

    setSubmitting(true);
    setError(null);
    setFieldErrors({});
    try {
      await updatePassword(password);
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen w-full items-center justify-center bg-void px-6">
      <div className="w-full max-w-sm">
        <p className="eyebrow">Practitioner console</p>
        <h1 className="mt-3 text-heading-page font-bold text-ink">Choose a new password</h1>

        <form onSubmit={handleSubmit} noValidate className="mt-6 flex flex-col gap-4">
          <div>
            <label htmlFor="new-password" className="mb-1 block text-small text-ink-2">
              New password
            </label>
            <PasswordInput
              id="new-password"
              minLength={6}
              autoComplete="new-password"
              value={password}
              onChange={setPassword}
              ariaInvalid={Boolean(fieldErrors.password)}
              ariaDescribedBy={fieldErrors.password ? "new-password-error" : undefined}
            />
            <PasswordStrengthMeter password={password} />
            {fieldErrors.password && (
              <p id="new-password-error" className="mt-1 text-hint text-flag">
                {fieldErrors.password}
              </p>
            )}
          </div>

          <div>
            <label htmlFor="confirm-new-password" className="mb-1 block text-small text-ink-2">
              Confirm new password
            </label>
            <PasswordInput
              id="confirm-new-password"
              minLength={6}
              autoComplete="new-password"
              value={confirmPassword}
              onChange={setConfirmPassword}
              ariaInvalid={Boolean(fieldErrors.confirmPassword)}
              ariaDescribedBy={fieldErrors.confirmPassword ? "confirm-new-password-error" : undefined}
            />
            {fieldErrors.confirmPassword && (
              <p id="confirm-new-password-error" className="mt-1 text-hint text-flag">
                {fieldErrors.confirmPassword}
              </p>
            )}
          </div>

          {error && <AuthError message={error} />}

          <Button type="submit" disabled={submitting} className="self-start">
            {submitting ? "Working…" : "Update password"}
          </Button>
        </form>
      </div>
    </div>
  );
}
