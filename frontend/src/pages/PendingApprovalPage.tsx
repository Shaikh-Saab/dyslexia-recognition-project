import { useNavigate } from "react-router-dom";
import { Button } from "../components/common/Button";
import { useAuth } from "../context/AuthContext";
import type { AccountStatus } from "../context/AuthContext";

const COPY: Record<Extract<AccountStatus, "pending" | "disabled">, { heading: string; body: string }> = {
  pending: {
    heading: "Your account is waiting for approval",
    body: "An administrator at your school needs to approve your account before you can access the practitioner dashboard.",
  },
  disabled: {
    heading: "This account has been disabled",
    body: "Contact your school's administrator if you believe this is a mistake.",
  },
};

// No ambient backdrop yet -- that's Phase 7 (ORDER OF WORK step 15), applied
// to the auth screen first and here later. Plain background for now.
export function PendingApprovalPage({ status }: { status: "pending" | "disabled" }) {
  const { signOut } = useAuth();
  const navigate = useNavigate();
  const copy = COPY[status];

  const handleSignOut = async () => {
    await signOut();
    navigate("/sign-in");
  };

  return (
    <div className="mx-auto flex w-full max-w-md flex-1 flex-col items-center justify-center px-6 py-24 text-center">
      <p className="eyebrow">Practitioner console</p>
      <h1 className="mt-3 text-2xl font-bold text-ink">{copy.heading}</h1>
      <p className="mt-3 text-secondary text-ink-2">{copy.body}</p>
      <Button variant="secondary" className="mt-8" onClick={handleSignOut}>
        Sign out
      </Button>
    </div>
  );
}
