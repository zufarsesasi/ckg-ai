import { useEffect, useRef } from "react";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { useScrapeStream, type StreamStatus } from "@/lib/hooks/use-scrape-stream";
import { useScrapeJobLog } from "@/lib/hooks/use-scrape";

const STATUS_VARIANT: Record<
  StreamStatus,
  "default" | "secondary" | "destructive" | "success" | "warning" | "info" | "outline"
> = {
  idle: "secondary",
  connecting: "secondary",
  streaming: "info",
  done: "success",
  failed: "destructive",
  cancelled: "secondary",
  error: "destructive",
};

const STATUS_LABEL: Record<StreamStatus, string> = {
  idle: "Diam",
  connecting: "Menghubungkan",
  streaming: "Berjalan",
  done: "Selesai",
  failed: "Gagal",
  cancelled: "Dibatalkan",
  error: "Terputus",
};

function LogBox({
  lines,
  emptyText,
  autoScroll,
}: {
  lines: string[];
  emptyText: string;
  autoScroll: boolean;
}) {
  const scrollRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (autoScroll && scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [lines.length, autoScroll]);
  return (
    <div
      ref={scrollRef}
      className="h-96 overflow-auto rounded-xl bg-[var(--muted)] p-4 font-mono text-xs leading-relaxed text-[var(--foreground)]"
    >
      {lines.length === 0 ? (
        <p className="text-[var(--muted-foreground)]">{emptyText}</p>
      ) : (
        lines.map((l, i) => (
          <div
            key={i}
            className="whitespace-pre-wrap break-all"
            style={{ contentVisibility: "auto", containIntrinsicSize: "0 16px" }}
          >
            {l}
          </div>
        ))
      )}
    </div>
  );
}

export function ScrapeLogStream({
  jobId,
  enabled,
}: {
  jobId: string;
  enabled: boolean;
}) {
  const { lines, status } = useScrapeStream(jobId, enabled);
  return (
    <Card className="space-y-4 p-5 sm:p-6">
      <div className="flex items-center justify-between">
        <h2 className="text-[17px] font-semibold tracking-[-0.022em]">Log langsung</h2>
        <Badge variant={STATUS_VARIANT[status]}>{STATUS_LABEL[status]}</Badge>
      </div>
      <LogBox lines={lines} emptyText="Menunggu keluaran…" autoScroll />
    </Card>
  );
}

export function ScrapeLogHistory({ jobId }: { jobId: string }) {
  const q = useScrapeJobLog(jobId);
  const lines = q.data?.lines ?? [];
  return (
    <Card className="space-y-4 p-5 sm:p-6">
      <div className="flex items-center justify-between">
        <h2 className="text-[17px] font-semibold tracking-[-0.022em]">Log</h2>
        <Badge variant="secondary">
          {q.isLoading ? "loading" : `${lines.length} lines`}
        </Badge>
      </div>
      <LogBox
        lines={lines}
        emptyText={q.isLoading ? "Memuat…" : "Belum ada baris log"}
        autoScroll={false}
      />
    </Card>
  );
}
