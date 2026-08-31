import { Link, NavLink } from "react-router-dom";
import { ClipboardList, LayoutDashboard, Network, Settings, Users, type LucideIcon } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useDashboardResource } from "../../hooks/useDashboardResource";
import { getOverviewStats, getScreeningsCount } from "../../lib/dashboardData";
import { cn, getInitials } from "../../lib/utils";

interface CountDisplay {
  text: string;
  // Styled distinctly from both the loading dashes and a real number --
  // "00" and "a count that failed to load" must not look identical. No
  // retry affordance here (unlike LoadFailure elsewhere): there's no room
  // for a button next to a nav item's count, so the failed state is purely
  // informational -- navigating away and back retries it naturally.
  failed?: boolean;
}

function formatCount(data: number | null, error: boolean): CountDisplay {
  if (error) return { text: "—", failed: true };
  if (data === null) return { text: "--" };
  return { text: String(data).padStart(2, "0") };
}

interface NavItemProps {
  to: string;
  end?: boolean;
  icon: LucideIcon;
  label: string;
  count?: CountDisplay;
}

function NavItem({ to, end, icon: Icon, label, count }: NavItemProps) {
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) =>
        cn(
          "relative flex items-center gap-2.5 rounded-control px-4 py-2.5 text-small transition-all hover:translate-x-0.5",
          isActive ? "bg-sig-dim text-ink" : "text-ink-2 hover:bg-raised/60",
        )
      }
    >
      {({ isActive }) => (
        <>
          {isActive && <span className="absolute inset-y-0 left-0 w-[2px] bg-sig" aria-hidden="true" />}
          <Icon className={cn("size-4", isActive ? "text-sig" : "text-ink-3")} aria-hidden="true" />
          <span className="flex-1">{label}</span>
          {count && (
            <span
              className={cn("font-mono text-[11px]", count.failed ? "text-flag" : "text-ink-3")}
              title={count.failed ? "Couldn't load this count" : undefined}
            >
              {count.text}
            </span>
          )}
        </>
      )}
    </NavLink>
  );
}

// Sidebar counts are fetched here, not passed as constants: Overview shows
// the unreviewed backlog (getOverviewStats().awaitingReview), Screenings
// shows the all-time total (getScreeningsCount()) -- both real queries
// through the data layer, both RLS-scoped to the caller's school, and both
// independent of OverviewPage's own separate calls to the same functions
// (a failure here doesn't imply one there, or vice versa). Staff and
// Settings have no count per spec.
//
// Below 980px this is hidden entirely (see the min-[980px]:flex below) --
// a mobile nav is out of scope for this task.
export function Sidebar() {
  const { profile } = useAuth();
  const { data: stats, error: statsError } = useDashboardResource(getOverviewStats);
  const { data: totalCount, error: totalCountError } = useDashboardResource(getScreeningsCount);

  const displayName = profile?.fullName || profile?.username || "";

  return (
    <aside className="sticky top-0 hidden h-screen w-[240px] shrink-0 flex-col border-r border-line-soft bg-surface/82 backdrop-blur-[14px] min-[980px]:flex">
      <Link
        to="/dashboard"
        className="flex items-center gap-2 rounded-control border-b border-line-soft px-[18px] py-[21px] no-underline transition-colors hover:bg-raised/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sig"
      >
        <Network className="size-5 text-sig" aria-hidden="true" />
        <div className="flex flex-col">
          <span className="text-body font-bold text-ink">ERAS</span>
          <span className="eyebrow">Practitioner console</span>
        </div>
      </Link>

      <nav className="flex flex-1 flex-col gap-1 p-3">
        <NavItem
          to="/dashboard"
          end
          icon={LayoutDashboard}
          label="Overview"
          count={formatCount(stats?.awaitingReview ?? null, statsError)}
        />
        <NavItem
          to="/dashboard/screenings"
          icon={ClipboardList}
          label="Screenings"
          count={formatCount(totalCount, totalCountError)}
        />
        {/* Hidden, not disabled, for non-Administrators -- route itself is
            also guarded (RequireRole in App.tsx), a hidden link alone is
            not access control. */}
        {profile?.role === "Administrator" && <NavItem to="/dashboard/staff" icon={Users} label="Staff accounts" />}
        <NavItem to="/dashboard/settings" icon={Settings} label="Settings" />
      </nav>

      <div className="flex items-center gap-2.5 border-t border-line-soft px-[18px] py-[14px]">
        <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-sig-dim font-mono text-small text-ink">
          {getInitials(displayName)}
        </span>
        <div className="flex min-w-0 flex-col">
          <span className="truncate text-small text-ink">{displayName}</span>
          <span className="text-hint text-ink-3">{profile?.role}</span>
        </div>
      </div>
    </aside>
  );
}
