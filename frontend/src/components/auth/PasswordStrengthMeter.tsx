import { scorePassword } from "../../lib/passwordStrength";

const LABELS = ["Too short to be useful.", "Add mixed case or a number.", "Acceptable.", "Strong."];

export function PasswordStrengthMeter({ password }: { password: string }) {
  const score = scorePassword(password);
  const labelIndex = score <= 1 ? 0 : score - 1;

  return (
    <div className="mt-2" aria-hidden={password.length === 0}>
      <div className="flex gap-1">
        {[0, 1, 2, 3].map((segment) => (
          <div
            key={segment}
            className={`h-1 flex-1 rounded-full transition-colors ${segment < score ? "bg-sig" : "bg-line"}`}
          />
        ))}
      </div>
      {password.length > 0 && <p className="mt-1 text-hint text-ink-3">{LABELS[labelIndex]}</p>}
    </div>
  );
}
