import { useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import { AlertTriangle, ArrowLeft, KeyRound, PlayCircle } from "lucide-react";
import { format, parseISO } from "date-fns";
import { toast } from "sonner";
import { PageHeader } from "@/components/common/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Pagination } from "@/components/common/pagination";
import { ErrorState } from "@/components/common/error-state";
import { EmptyState } from "@/components/common/empty-state";
import { CredentialsDialog } from "@/components/puskesmas/credentials-dialog";
import { StartScrapeDialog } from "@/components/scrape/start-scrape-dialog";
import { ScrapeStatusBadge } from "@/components/scrape/scrape-status-badge";
import { CronConfigCard } from "@/components/cron/cron-config-card";
import { usePuskesmas, useResumeAsikLogin } from "@/lib/hooks/use-puskesmas";
import { useCanManage } from "@/lib/hooks/use-is-admin";
import { asApiError } from "@/lib/api/client";
import { useScrapeJobList } from "@/lib/hooks/use-scrape";
import type { CredKind } from "@/lib/api/puskesmas";

export default function PuskesmasDetailPage() {
  const { id } = useParams() as { id: string };
  const [credKind, setCredKind] = useState<CredKind | null>(null);
  const [scrapeOpen, setScrapeOpen] = useState(false);
  const [page, setPage] = useState(1);

  const detail = usePuskesmas(id);
  const canManage = useCanManage();
  const resume = useResumeAsikLogin();
  const jobsQuery = useMemo(
    () => ({ page, size: 10, puskesmas_id: id }),
    [page, id],
  );
  const jobs = useScrapeJobList(jobsQuery);

  if (detail.error) return <ErrorState error={detail.error} />;

  const handleResume = async () => {
    try {
      await resume.mutateAsync(id);
      toast.success("Login ASIK dilanjutkan");
    } catch (err) {
      toast.error(asApiError(err).message);
    }
  };

  return (
    <div className="space-y-6">
      <Button variant="ghost" size="sm" asChild className="-mb-2 -ml-2 h-8 px-2 text-[var(--primary)]">
        <Link to="/puskesmas">
          <ArrowLeft className="h-4 w-4" />
          Kembali
        </Link>
      </Button>

      <PageHeader
        title={detail.data?.name ?? "Memuat…"}
        description="Kelola kredensial dan jalankan Baca ASIK."
        actions={
          <Button onClick={() => setScrapeOpen(true)} disabled={!detail.data}>
            <PlayCircle className="h-4 w-4" />
            Mulai Baca ASIK
          </Button>
        }
      />

      {detail.data && (
        <p className="-mt-4 text-[13px] text-[var(--muted-foreground)]">
          {detail.data.simpus_puskesmas_id != null ? (
            <>
              ID SIMPUS:{" "}
              <span className="font-mono tabular-nums text-[var(--foreground)]">
                {detail.data.simpus_puskesmas_id}
              </span>
            </>
          ) : (
            "Belum terhubung ke SIMPUS"
          )}
        </p>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {(["asik"] as const).map((kind) => {
          const isCredSet = detail.data?.is_asik_cred_set;
          return (
            <Card key={kind}>
              <CardHeader>
                <div className="flex items-center gap-2">
                  <CardTitle>{kind.toUpperCase()}</CardTitle>
                  {isCredSet !== undefined && (
                    <Badge variant={isCredSet ? "success" : "secondary"}>
                      {isCredSet ? "Terisi" : "Belum diisi"}
                    </Badge>
                  )}
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                {detail.data?.asik_cred_updated_at && (
                  <p className="text-xs text-[var(--muted-foreground)]">
                    Terakhir diubah{" "}
                    {format(parseISO(detail.data.asik_cred_updated_at), "yyyy-MM-dd HH:mm")}
                    {detail.data.asik_cred_updated_by
                      ? ` oleh ${detail.data.asik_cred_updated_by}`
                      : ""}
                  </p>
                )}
                {detail.data?.asik_login_paused_at && (
                  <div
                    role="alert"
                    className="space-y-2 rounded-xl bg-[var(--destructive-soft)] px-4 py-3 text-sm"
                  >
                    <p className="flex items-center gap-2 font-semibold text-[var(--foreground)]">
                      <AlertTriangle className="h-4 w-4 shrink-0 text-[var(--destructive)]" />
                      Login ASIK dijeda sejak{" "}
                      {format(parseISO(detail.data.asik_login_paused_at), "yyyy-MM-dd HH:mm")}
                    </p>
                    {detail.data.asik_login_pause_reason && (
                      <p className="pl-6 text-[var(--muted-foreground)]">{detail.data.asik_login_pause_reason}</p>
                    )}
                    {canManage && (
                      <Button
                        size="sm"
                        variant="outline"
                        className="ml-6"
                        onClick={handleResume}
                        disabled={resume.isPending}
                      >
                        {resume.isPending ? "Memproses…" : "Lanjutkan login ASIK"}
                      </Button>
                    )}
                  </div>
                )}
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setCredKind(kind)}
                >
                  <KeyRound className="h-4 w-4" />
                  Kredensial
                </Button>
              </CardContent>
            </Card>
          );
        })}
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <CronConfigCard puskesmasId={id} />
      </div>

      <div className="space-y-3">
        <h2 className="text-[20px] font-semibold tracking-[-0.022em]">Baca ASIK terbaru</h2>
        {jobs.error && <ErrorState error={jobs.error} />}
        <Card className="overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Tanggal</TableHead>
                <TableHead>Jenis</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Jumlah</TableHead>
                <TableHead>Dimulai</TableHead>
                <TableHead></TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {jobs.data?.items.map((j) => (
                <TableRow key={j.id}>
                  <TableCell className="font-medium tabular-nums">{j.date_filter}</TableCell>
                  <TableCell className="uppercase">{j.kind}</TableCell>
                  <TableCell>
                    <ScrapeStatusBadge status={j.status} />
                  </TableCell>
                  <TableCell className="text-xs tabular-nums text-[var(--muted-foreground)]">
                    {j.scraped_count != null
                      ? `${j.scraped_count} terbaca • ${j.inserted_count ?? 0}+/${j.updated_count ?? 0}~`
                      : "—"}
                  </TableCell>
                  <TableCell className="text-xs tabular-nums text-[var(--muted-foreground)]">
                    {j.started_at
                      ? format(parseISO(j.started_at), "yyyy-MM-dd HH:mm")
                      : "—"}
                  </TableCell>
                  <TableCell>
                    <Button variant="ghost" size="sm" asChild>
                      <Link to={`/scrape-jobs/${j.id}`}>
                        Buka
                      </Link>
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          {jobs.data && jobs.data.items.length === 0 && (
            <div className="p-6">
              <EmptyState title="Belum ada Baca ASIK" />
            </div>
          )}
        </Card>
        {jobs.data && jobs.data.items.length > 0 && (
          <Pagination
            page={jobs.data.page}
            pages={jobs.data.pages}
            total={jobs.data.total}
            onPageChange={setPage}
          />
        )}
      </div>

      {credKind && (
        <CredentialsDialog
          open={!!credKind}
          onOpenChange={(v) => !v && setCredKind(null)}
          puskesmasId={id}
          kind={credKind}
          isCredSet={detail.data?.is_asik_cred_set ?? false}
        />
      )}
      <StartScrapeDialog
        open={scrapeOpen}
        onOpenChange={setScrapeOpen}
        puskesmasId={id}
      />
    </div>
  );
}
