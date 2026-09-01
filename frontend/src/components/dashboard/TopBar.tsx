import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ClipboardList, LayoutDashboard, Users } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useMediaQuery } from "../../hooks/useMediaQuery";
import { usePrefersReducedMotion } from "../../hooks/usePrefersReducedMotion";
import { cn, getInitials } from "../../lib/utils";

const PAGE_LABELS: Record<string, string> = {
  "/dashboard": "Overview",
  "/dashboard/screenings": "Screenings",
  "/dashboard/staff": "Staff accounts",
  "/dashboard/settings": "Settings",
};

export function TopBar() {
  const location = useLocation();
  const { user, profile, signOut } = useAuth();
  const navigate = useNavigate();
  const prefersReducedMotion = usePrefersReducedMotion();
  // Below 980px the Sidebar (Overview/Screenings/Staff/Settings) is hidden
  // entirely with no other nav in its place -- this is what makes this
  // menu the *only* way to reach Screenings or Staff on a phone, not just
  // a shortcut alongside the Sidebar the way it is at >=980px. Same
  // breakpoint and same hook the Sidebar itself keys off (see its own
  // min-[980px]:flex), so the two never disagree about where the line is.
  const isNarrow = useMediaQuery("(max-width: 979px)");
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!menuOpen) return;
    const handleClick = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    };
    // Escape closes and returns focus to the trigger -- standard
    // disclosure-menu behaviour (ARIA APG menu-button pattern), and not
    // optional now that this menu is the only way to navigate the app
    // below 980px: closing it shouldn't strand focus on whatever menu
    // item last had it, or leave a keyboard user unsure the menu is even
    // gone. Tab past the last item is deliberately left untrapped -- this
    // is a non-modal disclosure menu, not a dialog, so Tab exiting into
    // the rest of the page on either side is the correct pattern (unlike
    // ScreeningDrawer's modal trap, which is a different widget type for
    // exactly this reason).
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMenuOpen(false);
        triggerRef.current?.focus();
      }
    };
    document.addEventListener("mousedown", handleClick);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleClick);
      document.removeEventListener("keydown", handleKey);
    };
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
          ref={triggerRef}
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
            {/* Below 980px, this is the only way to reach these three --
                the Sidebar carrying them normally is hidden entirely at
                this width. Deliberately no active-page highlighting and no
                unreviewed/total counts here (both real Sidebar features,
                both would need data-fetching this component doesn't
                otherwise have) -- the breadcrumb on the left of this same
                bar already names the current page, confirmed visible
                alongside this menu down to 390px width. Hidden at >=980px
                so desktop's menu (Settings/Sign out only) is unchanged --
                the Sidebar already covers these there. */}
            {isNarrow && (
              <>
                <Link
                  to="/dashboard"
                  role="menuitem"
                  onClick={() => setMenuOpen(false)}
                  className="flex items-center gap-2 rounded-control px-2 py-1.5 text-small text-ink-2 hover:bg-raised"
                >
                  <LayoutDashboard className="size-4 text-ink-3" aria-hidden="true" />
                  Overview
                </Link>
                <Link
                  to="/dashboard/screenings"
                  role="menuitem"
                  onClick={() => setMenuOpen(false)}
                  className="flex items-center gap-2 rounded-control px-2 py-1.5 text-small text-ink-2 hover:bg-raised"
                >
                  <ClipboardList className="size-4 text-ink-3" aria-hidden="true" />
                  Screenings
                </Link>
                {/* Hidden, not disabled, for non-Administrators -- same
                    caveat as Sidebar's own identical gate: the route itself
                    is the real access control (RequireRole in App.tsx), a
                    hidden link here is only UX. */}
                {profile?.role === "Administrator" && (
                  <Link
                    to="/dashboard/staff"
                    role="menuitem"
                    onClick={() => setMenuOpen(false)}
                    className="flex items-center gap-2 rounded-control px-2 py-1.5 text-small text-ink-2 hover:bg-raised"
                  >
                    <Users className="size-4 text-ink-3" aria-hidden="true" />
                    Staff accounts
                  </Link>
                )}
                <div role="separator" className="my-1 border-t border-line-soft" />
              </>
            )}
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
