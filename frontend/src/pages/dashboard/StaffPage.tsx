import { useEffect, useState } from "react";
import { Button } from "../../components/common/Button";
import { Chip, type ChipTone } from "../../components/shared/Chip";
import { useAuth, type AccountStatus, type StaffRole } from "../../context/AuthContext";
import { getStaff, updateStaffMember, type StaffMember } from "../../lib/dashboardData";
import { getInitials } from "../../lib/utils";

const ROLES: StaffRole[] = ["Teacher", "Counsellor", "Administrator"];

// pulse used to stand in for "active" -- its actual colour (a teal that
// reads as green at chip size) made ACTIVE look like a "good" verdict next
// to PENDING/DISABLED, which is exactly the traffic-light reading colour
// is never allowed to carry on this project (see docs/progress.md). Only
// pending gets an accent colour now: it's the one status that genuinely
// needs an administrator's attention. active and disabled are both
// colourless, told apart by weight instead of hue.
const STATUS_TONE: Record<AccountStatus, ChipTone> = { pending: "sig", active: "neutral", disabled: "ghost" };

function formatLastActive(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

// Editing role+status for an already-active account. admin_update_staff()
// takes both together, not a partial patch (see dashboardData.ts) -- this
// dialog always submits both, defaulted to the member's current values.
function StaffManageDialog({
  member,
  onClose,
  onSaved,
}: {
  member: StaffMember;
  onClose: () => void;
  onSaved: (updated: StaffMember) => void;
}) {
  const [role, setRole] = useState<StaffRole>(member.role);
  const [status, setStatus] = useState<Exclude<AccountStatus, "pending">>(
    member.status === "pending" ? "active" : member.status,
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", handleKey);
    return () => document.removeEventListener("keydown", handleKey);
  }, [onClose]);

  const dirty = role !== member.role || status !== member.status;

  const handleSave = async () => {
    setSaving(true);
    setError(null);
    const result = await updateStaffMember(member.id, { role, status });
    setSaving(false);
    if (!result) {
      setError("Couldn't save that change. Try again.");
      return;
    }
    onSaved({ ...member, role: result.role, status: result.status });
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-base/70 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Manage ${member.fullName || member.username}`}
        onClick={(e) => e.stopPropagation()}
        className="card-surface w-full max-w-md p-6"
      >
        <h2 className="text-heading-section font-bold text-ink">Manage {member.fullName || member.username}</h2>
        <p className="mt-1 text-hint text-ink-3">{member.email}</p>

        <div className="mt-5">
          <span className="eyebrow">Role</span>
          <div className="mt-2 grid grid-cols-3 gap-2">
            {ROLES.map((r) => (
              <button
                key={r}
                type="button"
                aria-pressed={role === r}
                onClick={() => setRole(r)}
                className={`rounded-control border px-3 py-2 text-small transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sig ${
                  role === r ? "border-sig bg-sig-dim text-ink" : "border-line bg-raised text-ink-2 hover:bg-raised/70"
                }`}
              >
                {r}
              </button>
            ))}
          </div>
        </div>

        <div className="mt-5">
          <span className="eyebrow">Status</span>
          <div className="mt-2 grid grid-cols-2 gap-2">
            {(["active", "disabled"] as const).map((s) => (
              <button
                key={s}
                type="button"
                aria-pressed={status === s}
                onClick={() => setStatus(s)}
                className={`rounded-control border px-3 py-2 text-small capitalize transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sig ${
                  status === s ? "border-sig bg-sig-dim text-ink" : "border-line bg-raised text-ink-2 hover:bg-raised/70"
                }`}
              >
                {s}
              </button>
            ))}
          </div>
        </div>

        {error && <p className="mt-4 text-hint text-flag">{error}</p>}

        <div className="mt-6 flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button onClick={handleSave} disabled={!dirty || saving}>
            {saving ? "Saving…" : "Save"}
          </Button>
        </div>
      </div>
    </div>
  );
}

export function StaffPage() {
  const { profile } = useAuth();
  const [staff, setStaff] = useState<StaffMember[] | null>(null);
  const [error, setError] = useState(false);
  const [reloadToken, setReloadToken] = useState(0);
  const [managingId, setManagingId] = useState<string | null>(null);
  const [approvingId, setApprovingId] = useState<string | null>(null);
  // 2026-08-31: handleApprove used to do `if (!result) return;` here --
  // exactly the swallowed-error shape flagged project-wide this same day.
  // A failed approve looked identical to a slow-but-successful one: the
  // button just stopped saying "Approving…" and went back to "Approve",
  // with nothing telling the admin it hadn't worked.
  const [approveError, setApproveError] = useState<{ memberId: string; message: string } | null>(null);

  useEffect(() => {
    // Aborts the in-flight request on cleanup instead of merely ignoring
    // its result -- StrictMode's dev-only mount->cleanup->remount cycle (and
    // any genuine remount before this resolves) would otherwise each leave
    // their own real, uncancelled network call running. This is the fix for
    // get_staff() firing repeatedly on a single page load.
    const controller = new AbortController();
    setError(false);
    getStaff(controller.signal)
      .then((rows) => setStaff(rows))
      .catch((err) => {
        if (err?.name === "AbortError") return;
        setError(true);
      });
    return () => controller.abort();
  }, [reloadToken]);

  const handleApprove = async (member: StaffMember) => {
    setApprovingId(member.id);
    setApproveError(null);
    const result = await updateStaffMember(member.id, {
      role: member.requestedRole ?? "Teacher",
      status: "active",
    });
    setApprovingId(null);
    if (!result) {
      setApproveError({ memberId: member.id, message: "Couldn't approve. Try again." });
      return;
    }
    setStaff((prev) =>
      prev ? prev.map((m) => (m.id === member.id ? { ...m, role: result.role, status: result.status } : m)) : prev,
    );
  };

  const managingMember = staff?.find((m) => m.id === managingId) ?? null;

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-heading-page font-bold text-ink">Staff accounts</h1>

      <div className="card-surface p-5">
        {error ? (
          <div className="flex flex-col items-center justify-center gap-2 py-10 text-center">
            <p className="text-body text-ink-2">Couldn't load this.</p>
            <Button variant="ghost" onClick={() => setReloadToken((t) => t + 1)}>
              Try again
            </Button>
          </div>
        ) : !staff ? (
          <div className="flex flex-col gap-2" aria-hidden="true">
            {Array.from({ length: 4 }, (_, i) => (
              <div key={i} className="h-14 w-full animate-pulse rounded-[2px] bg-raised" />
            ))}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-small">
              <thead>
                <tr className="border-b border-line-soft text-hint text-ink-3">
                  <th className="pb-2 font-normal">Staff</th>
                  <th className="pb-2 font-normal">Role</th>
                  <th className="pb-2 font-normal">Status</th>
                  <th className="pb-2 font-normal">Last active</th>
                  <th className="pb-2 font-normal text-right">&nbsp;</th>
                </tr>
              </thead>
              <tbody>
                {staff.map((member) => {
                  const isSelf = member.id === profile?.id;
                  const displayName = member.fullName || member.username;
                  return (
                    <tr key={member.id} className="border-b border-line-soft last:border-b-0">
                      <td className="py-3">
                        <div className="flex items-center gap-2.5">
                          <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-sig-dim font-mono text-small text-ink">
                            {getInitials(displayName)}
                          </span>
                          <div className="flex flex-col">
                            <span className="text-ink">{displayName}</span>
                            <span className="text-hint text-ink-3">{member.email}</span>
                          </div>
                        </div>
                      </td>
                      <td className="py-3 text-ink-2">{member.role}</td>
                      <td className="py-3">
                        <Chip tone={STATUS_TONE[member.status]}>{member.status}</Chip>
                      </td>
                      <td className="py-3 font-mono text-ink-2">{formatLastActive(member.lastActiveAt)}</td>
                      <td className="py-3 text-right">
                        {isSelf ? (
                          <span
                            className="text-hint text-ink-3"
                            title="Use a different Administrator account to change your own role or status."
                          >
                            You
                          </span>
                        ) : member.status === "pending" ? (
                          <div className="flex flex-col items-end gap-1">
                            <Button
                              variant="ghost"
                              onClick={() => handleApprove(member)}
                              disabled={approvingId === member.id}
                            >
                              {approvingId === member.id ? "Approving…" : "Approve"}
                            </Button>
                            {approveError?.memberId === member.id && (
                              <p className="text-hint text-flag">{approveError.message}</p>
                            )}
                          </div>
                        ) : (
                          <Button variant="ghost" onClick={() => setManagingId(member.id)}>
                            Manage
                          </Button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <p className="text-hint text-ink-3">
        Signed in as {profile?.fullName || profile?.username}. Only administrators can approve accounts or change
        roles.
      </p>

      {managingMember && (
        <StaffManageDialog
          member={managingMember}
          onClose={() => setManagingId(null)}
          onSaved={(updated) => {
            setStaff((prev) => (prev ? prev.map((m) => (m.id === updated.id ? updated : m)) : prev));
            setManagingId(null);
          }}
        />
      )}
    </div>
  );
}
