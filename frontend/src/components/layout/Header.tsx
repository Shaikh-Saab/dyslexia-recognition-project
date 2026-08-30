import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";

export function Header() {
  const navigate = useNavigate();
  const { user, profile, signOut } = useAuth();

  const handleSignOut = async () => {
    await signOut();
    navigate("/sign-in");
  };

  // Same target for both -- RequireActiveAccount is what actually branches to
  // the holding screen for a pending/disabled account, so the link doesn't
  // need to know that itself. profile can be briefly null right after
  // sign-in (see AuthContext); hide the link rather than guess its label
  // until it resolves.
  const dashboardLinkLabel = profile?.status === "active" ? "Dashboard" : "Account status";

  return (
    <header className="relative z-20 w-full border-b border-border bg-surface px-6 py-4">
      <div className="mx-auto flex max-w-4xl items-center justify-between gap-4">
        <Link
          to="/"
          className="flex flex-col rounded no-underline transition-opacity hover:opacity-80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          <span className="font-semibold text-text-primary">Early Risk Assessment System</span>
          <span className="text-xs text-text-muted">for Learning Disabilities &middot; SDG 4</span>
        </Link>
        <nav className="flex items-center gap-4 text-sm">
          {user ? (
            <>
              {profile && (
                <Link
                  to="/dashboard"
                  className="font-medium text-text-secondary hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent rounded"
                >
                  {dashboardLinkLabel}
                </Link>
              )}
              <button
                onClick={handleSignOut}
                className="font-medium text-text-secondary hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent rounded"
              >
                Log out
              </button>
            </>
          ) : (
            <>
              <Link
                to="/sign-in"
                className="font-medium text-accent hover:text-accent/80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent rounded"
              >
                Practitioner sign in
              </Link>
            </>
          )}
        </nav>
      </div>
    </header>
  );
}
