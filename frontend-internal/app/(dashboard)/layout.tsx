import { Outlet } from "react-router";
import { RequireAuth } from "@/components/auth/require-auth";
import { RoleGuard } from "@/components/auth/role-guard";
import { AppSidebar } from "@/components/sidebar/app-sidebar";
import { SidebarProvider } from "@/components/sidebar/sidebar-context";

export default function DashboardLayout() {
  return (
    <RequireAuth>
      <RoleGuard>
        <SidebarProvider>
          <div className="flex min-h-screen">
            <AppSidebar />
            <main className="min-w-0 flex-1 overflow-x-hidden">
              <div className="mx-auto max-w-7xl px-5 py-8 sm:px-8 lg:px-10"><Outlet /></div>
            </main>
          </div>
        </SidebarProvider>
      </RoleGuard>
    </RequireAuth>
  );
}
