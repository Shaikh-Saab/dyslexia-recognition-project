import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { usePrefersReducedMotion } from "../../hooks/usePrefersReducedMotion";
import { cn } from "../../lib/utils";

const PAGE_LABELS: Record<string, string> = {
  "/dashboard": "Overview",
  "/dashboard/screenings": "Screenings",
  "/dashboard/staff": "Staff accounts",
  "/dashboard/settings": "Settings",
};

function getInitials(name: string): string {
  return name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]!.toUpperCase())
    .join("");
}

export function TopBar() {
  const location = useLocation();
  const { user, profile, signOut } = useAuth();
  const navigate = useNavigate();
  const prefersReducedMotion = usePrefersReducedMotion();
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!menuOpen) return;
    const handleClick = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, [menuOpen]);

  const pageLabel = PAGE_LABELS[location.pathname] ?? "Overview";
  const displayName = profile?.fullName || profile?.username || "";

  const handleSignOut = async () => {
    await signOut();
    navigate("/sign-in");
  };

  return (
    <header className="sticky top-0 z-10 flex h-[60px] shrink-0 items-center justify-between border-b border-line-soft bg-base/70 px-6 backdrop-blur-[14px]">
      <div className="flex items-center gap-3">
        <p className="text-small text-ink-3">
          Screening / <span className="text-ink">{pageLabel}</span>
        </p>
        <span className="flex items-center gap-1.5">
          <span
            className={cn("size-1.5 rounded-full bg-pulse", !prefersReducedMotion && "animate-pulse")}
            aria-hidden="true"
          />
          <span className="eyebrow">model ready</span>
        </span>
      </div>

      <div className="relative" ref={menuRef}>
        <button
          type="button"
          onClick={() => setMenuOpen((open) => !open)}
          aria-expanded={menuOpen}
          aria-haspopup="menu"
          className="flex items-center gap-2 rounded-control px-2 py-1.5 text-small text-ink-2 transition-colors hover:bg-raised/60 hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sig"
        >
          <span className="flex size-6 items-center justify-center rounded-full bg-sig-dim font-mono text-[10px] text-ink">
            {getInitials(displayName)}
          </span>
          {displayName}
        </button>

        {menuOpen && (
          <div role="menu" className="card-surface absolute right-0 top-full mt-2 w-56 p-2 shadow-lg">
            <p className="truncate px-2 py-1.5 text-hint text-ink-3">{user?.email}</p>
            <Link
              to="/dashboard/settings"
              role="menuitem"
              onClick={() => setMenuOpen(false)}
              className="block rounded-control px-2 py-1.5 text-small text-ink-2 hover:bg-raised"
            >
              Settings
            </Link>
            <button
              type="button"
              role="menuitem"
              onClick={handleSignOut}
              className="block w-full rounded-control px-2 py-1.5 text-left text-small text-ink-2 hover:bg-raised"
            >
              Sign out
            </button>
          </div>
        )}
      </div>
    </header>
  );
}
