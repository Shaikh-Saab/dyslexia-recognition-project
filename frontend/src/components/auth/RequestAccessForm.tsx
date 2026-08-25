import { useState, type FormEvent } from "react";
import type { SignUpInput, StaffRole } from "../../context/AuthContext";
import { useAuth } from "../../context/AuthContext";
import { Button } from "../common/Button";
import { AuthError } from "./AuthError";
import { scorePassword } from "../../lib/passwordStrength";
import { PasswordInput } from "./PasswordInput";
import { PasswordStrengthMeter } from "./PasswordStrengthMeter";
import { RoleRequestSelector } from "./RoleRequestSelector";

interface RequestAccessFormProps {
  onSubmit: (input: SignUpInput) => Promise<void>;
}

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const USERNAME_PATTERN = /^[a-zA-Z0-9_-]{3,32}$/;
const MIN_PASSWORD_SCORE = 3;

interface FieldErrors {
  fullName?: string;
  username?: string;
  email?: string;
  password?: string;
  confirmPassword?: string;
  consent?: string;
}

// This is the request-access state of /sign-in, not the old standalone
// /signup page/form. Keeps the existing username field (real, working
// uniqueness check against profiles.username) and adds full name, since
// the spec wants a name field but nothing here was meant to replace an
// already-functioning mechanic.
export function RequestAccessForm({ onSubmit }: RequestAccessFormProps) {
  const { checkUsernameAvailable } = useAuth();
  const [fullName, setFullName] = useState("");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [requestedRole, setRequestedRole] = useState<StaffRole>("Teacher");
  const [consent, setConsent] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const validate = (): FieldErrors => {
    const errors: FieldErrors = {};
    if (fullName.trim().length === 0) {
      errors.fullName = "Enter your full name.";
    }
    if (!USERNAME_PATTERN.test(username)) {
      errors.username = "Username must be 3-32 characters (letters, numbers, _ or -).";
    }
    if (!EMAIL_PATTERN.test(email)) {
      errors.email = "Enter a valid email address.";
    }
    if (password.length < 6 || scorePassword(password) < MIN_PASSWORD_SCORE) {
      errors.password = "Choose a stronger password.";
    }
    if (confirmPassword !== password) {
      errors.confirmPassword = "Passwords do not match.";
    }
    if (!consent) {
      errors.consent = "You must acknowledge this before requesting access.";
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
      const available = await checkUsernameAvailable(username);
      if (!available) {
        setFieldErrors({ username: "That username is already taken." });
        return;
      }
      await onSubmit({ email, password, username, fullName, requestedRole });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
      <div>
        <label htmlFor="ra-full-name" className="mb-1 block text-small text-ink-2">
          Full name
        </label>
        <input
          id="ra-full-name"
          type="text"
          required
          autoComplete="name"
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
          aria-invalid={Boolean(fieldErrors.fullName)}
          aria-describedby={fieldErrors.fullName ? "ra-full-name-error" : undefined}
          className="w-full rounded-control border border-line bg-surface p-3 text-body text-ink focus:border-sig focus:outline-none focus:ring-2 focus:ring-sig/30"
        />
        {fieldErrors.fullName && (
          <p id="ra-full-name-error" className="mt-1 text-hint text-flag">
            {fieldErrors.fullName}
          </p>
        )}
      </div>

      <div>
        <label htmlFor="ra-username" className="mb-1 block text-small text-ink-2">
          Username
        </label>
        <input
          id="ra-username"
          type="text"
          required
          autoComplete="username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          aria-invalid={Boolean(fieldErrors.username)}
          aria-describedby={fieldErrors.username ? "ra-username-error" : undefined}
          className="w-full rounded-control border border-line bg-surface p-3 text-body text-ink focus:border-sig focus:outline-none focus:ring-2 focus:ring-sig/30"
        />
        {fieldErrors.username && (
          <p id="ra-username-error" className="mt-1 text-hint text-flag">
            {fieldErrors.username}
          </p>
        )}
      </div>

      <div>
        <label htmlFor="ra-email" className="mb-1 block text-small text-ink-2">
          Email
        </label>
        <input
          id="ra-email"
          type="email"
          required
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          aria-invalid={Boolean(fieldErrors.email)}
          aria-describedby={fieldErrors.email ? "ra-email-error" : undefined}
          className="w-full rounded-control border border-line bg-surface p-3 text-body text-ink focus:border-sig focus:outline-none focus:ring-2 focus:ring-sig/30"
        />
        {fieldErrors.email && (
          <p id="ra-email-error" className="mt-1 text-hint text-flag">
            {fieldErrors.email}
          </p>
        )}
      </div>

      <div>
        <label htmlFor="ra-password" className="mb-1 block text-small text-ink-2">
          Password
        </label>
        <PasswordInput
          id="ra-password"
          minLength={6}
          autoComplete="new-password"
          value={password}
          onChange={setPassword}
          ariaInvalid={Boolean(fieldErrors.password)}
          ariaDescribedBy={fieldErrors.password ? "ra-password-error" : undefined}
        />
        <PasswordStrengthMeter password={password} />
        {fieldErrors.password && (
          <p id="ra-password-error" className="mt-1 text-hint text-flag">
            {fieldErrors.password}
          </p>
        )}
      </div>

      <div>
        <label htmlFor="ra-confirm-password" className="mb-1 block text-small text-ink-2">
          Confirm password
        </label>
        <PasswordInput
          id="ra-confirm-password"
          minLength={6}
          autoComplete="new-password"
          value={confirmPassword}
          onChange={setConfirmPassword}
          ariaInvalid={Boolean(fieldErrors.confirmPassword)}
          ariaDescribedBy={fieldErrors.confirmPassword ? "ra-confirm-password-error" : undefined}
        />
        {fieldErrors.confirmPassword && (
          <p id="ra-confirm-password-error" className="mt-1 text-hint text-flag">
            {fieldErrors.confirmPassword}
          </p>
        )}
      </div>

      <RoleRequestSelector value={requestedRole} onChange={setRequestedRole} />

      <label className="flex items-start gap-2 text-small text-ink-2">
        <input
          type="checkbox"
          checked={consent}
          onChange={(e) => setConsent(e.target.checked)}
          aria-invalid={Boolean(fieldErrors.consent)}
          className="mt-1 h-5 w-5 rounded border-line bg-surface text-sig focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sig"
        />
        I understand results are preliminary screening signals, not diagnoses, and that samples are handled under
        the school's data policy.
      </label>
      {fieldErrors.consent && <p className="text-hint text-flag">{fieldErrors.consent}</p>}

      {error && <AuthError message={error} />}

      <Button type="submit" disabled={submitting} className="self-start">
        {submitting ? "Working…" : "Request access"}
      </Button>
    </form>
  );
}
