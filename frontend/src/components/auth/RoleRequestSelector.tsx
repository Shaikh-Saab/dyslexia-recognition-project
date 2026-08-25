import type { StaffRole } from "../../context/AuthContext";

const ROLES: StaffRole[] = ["Teacher", "Counsellor", "Administrator"];

// Relabeled deliberately: this sets `requested_role`, a hint shown to the
// approving Administrator, not the account's real role. handle_new_user()
// never reads this -- every new account is created Teacher regardless of
// what's selected here. Letting an applicant's own choice grant a role
// would mean anyone could request Administrator and have a reviewer read
// it as already legitimate.
export function RoleRequestSelector({ value, onChange }: { value: StaffRole; onChange: (role: StaffRole) => void }) {
  return (
    <div>
      <span className="eyebrow">Requested role</span>
      <div className="mt-2 grid grid-cols-3 gap-2">
        {ROLES.map((role) => (
          <button
            key={role}
            type="button"
            onClick={() => onChange(role)}
            aria-pressed={value === role}
            className={`rounded-control border px-3 py-2 text-small transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sig ${
              value === role
                ? "border-sig bg-sig-dim text-ink"
                : "border-line bg-raised text-ink-2 hover:bg-raised/70"
            }`}
          >
            {role}
          </button>
        ))}
      </div>
      <p className="mt-2 text-hint text-ink-3">
        Let the reviewing administrator know which role fits your work. They will confirm this -- or assign a
        different one -- when approving your account.
      </p>
    </div>
  );
}
