import { Outlet } from "react-router-dom";
import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";

export function DashboardShell() {
  return (
    <div className="flex min-h-screen w-full bg-base">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar />
        <main className="mx-auto w-full max-w-[1200px] flex-1 px-[26px] pb-[72px] pt-[30px]">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
