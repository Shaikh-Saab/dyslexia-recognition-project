// Stub for step 8 (dashboard shell) -- heading only. The staff table and
// approve/manage actions land in step 11. Reachability is already gated
// two ways: hidden from the nav (Sidebar.tsx) and guarded on the route
// (RequireRole in App.tsx) for anyone who is not an Administrator.
export function StaffPage() {
  return <h1 className="text-heading-page font-bold text-ink">Staff accounts</h1>;
}
