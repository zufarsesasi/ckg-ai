import { useEffect } from "react";
import {
  createBrowserRouter,
  Outlet,
  ScrollRestoration,
  useParams,
  useRouteError,
} from "react-router";
import type { RouteObject } from "react-router";
import { Providers } from "@/app/providers";
import DashboardLayout from "@/app/(dashboard)/layout";
import { BASE_PATH } from "@/lib/env";

// One route table for the SPA. Pages stay under app/ as plain components and
// are code-split per route via `lazy`. Pages are keyed by `:id` so moving from
// one detail page to another (e.g. /cron-runs/a -> /cron-runs/b) remounts with
// fresh local state, as the Next.js App Router did.
type PageModule = { default: React.ComponentType };
const page = (load: () => Promise<PageModule>): Pick<RouteObject, "lazy"> => ({
  lazy: async () => {
    const Page = (await load()).default;
    function KeyedPage() {
      const { id } = useParams();
      return <Page key={id} />;
    }
    return { Component: KeyedPage };
  },
});

function Root() {
  // Root only mounts after the initial route (and its chunk) loaded, so this
  // re-arms the one-shot chunk reload in RouteError for the next deploy.
  useEffect(() => {
    sessionStorage.removeItem(CHUNK_RELOAD_KEY);
  }, []);
  return (
    <Providers>
      <Outlet />
      <ScrollRestoration />
    </Providers>
  );
}

// A tab left open across a deploy asks for route chunks that no longer exist.
// Reload once to pick up the new index.html; a guard in sessionStorage stops a
// reload loop if the chunk is genuinely missing. Anything else: a plain card.
const CHUNK_RELOAD_KEY = "ckg.chunk-reload";

function RouteError() {
  const error = useRouteError();
  const message = error instanceof Error ? error.message : String(error);
  const isChunkError =
    /Failed to fetch dynamically imported module|Importing a module script failed|error loading dynamically imported module/i.test(
      message,
    );
  if (isChunkError && !sessionStorage.getItem(CHUNK_RELOAD_KEY)) {
    sessionStorage.setItem(CHUNK_RELOAD_KEY, "1");
    window.location.reload();
    return null;
  }
  return (
    <div className="flex h-screen items-center justify-center p-6">
      <div className="max-w-md rounded-lg border p-6 text-sm">
        <p className="font-medium">Terjadi kesalahan saat memuat halaman.</p>
        <p className="mt-1 text-[var(--muted-foreground)]">
          Muat ulang halaman. Jika masih terjadi, hubungi admin.
        </p>
        <button
          type="button"
          className="mt-4 rounded-md border px-3 py-1.5"
          onClick={() => {
            sessionStorage.removeItem(CHUNK_RELOAD_KEY);
            window.location.reload();
          }}
        >
          Muat ulang
        </button>
      </div>
    </div>
  );
}

function Loading() {
  return (
    <div className="flex h-screen items-center justify-center text-sm text-[var(--muted-foreground)]">
      Loading…
    </div>
  );
}

export const router = createBrowserRouter(
  [
    {
      path: "/",
      Component: Root,
      HydrateFallback: Loading,
      ErrorBoundary: RouteError,
      children: [
        { index: true, ...page(() => import("@/app/page")) },
        { path: "login", ...page(() => import("@/app/login/page")) },
        { path: "admin/login", ...page(() => import("@/app/admin/login/page")) },
        { path: "sso", ...page(() => import("@/app/sso/page")) },
        {
          Component: DashboardLayout,
          children: [
            { path: "dashboard", ...page(() => import("@/app/(dashboard)/dashboard/page")) },
            { path: "calculator", ...page(() => import("@/app/(dashboard)/calculator/page")) },
            { path: "cron-runs", ...page(() => import("@/app/(dashboard)/cron-runs/page")) },
            { path: "cron-runs/:id", ...page(() => import("@/app/(dashboard)/cron-runs/[id]/page")) },
            { path: "jadwal-otomatis", ...page(() => import("@/app/(dashboard)/jadwal-otomatis/page")) },
            { path: "kredensial-asik", ...page(() => import("@/app/(dashboard)/kredensial-asik/page")) },
            { path: "llm-configs", ...page(() => import("@/app/(dashboard)/llm-configs/page")) },
            { path: "llm-logs", ...page(() => import("@/app/(dashboard)/llm-logs/page")) },
            { path: "merge-conflicts", ...page(() => import("@/app/(dashboard)/merge-conflicts/page")) },
            { path: "merge-with-ai", ...page(() => import("@/app/(dashboard)/merge-with-ai/page")) },
            { path: "merge-with-ai/:id", ...page(() => import("@/app/(dashboard)/merge-with-ai/[id]/page")) },
            { path: "patients", ...page(() => import("@/app/(dashboard)/patients/page")) },
            { path: "patients/:id", ...page(() => import("@/app/(dashboard)/patients/[id]/page")) },
            { path: "puskesmas", ...page(() => import("@/app/(dashboard)/puskesmas/page")) },
            { path: "puskesmas/:id", ...page(() => import("@/app/(dashboard)/puskesmas/[id]/page")) },
            { path: "scrape-jobs", ...page(() => import("@/app/(dashboard)/scrape-jobs/page")) },
            { path: "scrape-jobs/:id", ...page(() => import("@/app/(dashboard)/scrape-jobs/[id]/page")) },
            { path: "sync-jobs", ...page(() => import("@/app/(dashboard)/sync-jobs/page")) },
            { path: "sync-jobs/:id", ...page(() => import("@/app/(dashboard)/sync-jobs/[id]/page")) },
            { path: "users", ...page(() => import("@/app/(dashboard)/users/page")) },
          ],
        },
        { path: "*", ...page(() => import("@/app/not-found")) },
      ],
    },
  ],
  { basename: BASE_PATH || "/" },
);
