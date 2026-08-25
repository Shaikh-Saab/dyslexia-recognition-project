import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";

export function Header() {
  const navigate = useNavigate();
  const { user, signOut } = useAuth();

  const handleSignOut = async () => {
    await signOut();
    navigate("/");
  };

  return (
    <header className="relative z-20 w-full border-b border-border bg-surface px-6 py-4">
      <div className="mx-auto flex max-w-4xl items-center justify-between gap-4">
        <div className="flex flex-col">
          <span className="font-semibold text-text-primary">Early Risk Assessment System</span>
          <span className="text-xs text-text-muted">for Learning Disabilities &middot; SDG 4</span>
        </div>
        <nav className="flex items-center gap-4 text-sm">
          {user ? (
            <>
              <span className="hidden text-text-secondary sm:inline">{user.email}</span>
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
