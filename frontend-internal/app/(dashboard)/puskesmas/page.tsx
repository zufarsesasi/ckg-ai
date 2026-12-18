import { Link } from "react-router";
import { useMemo, useState } from "react";
import { usePuskesmasListStore } from "@/lib/stores/puskesmas-list-store";
import { ExternalLink, Pencil, Plus, Search, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/common/page-header";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Pagination } from "@/components/common/pagination";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { PuskesmasFormDialog } from "@/components/puskesmas/puskesmas-form-dialog";
import { ConfirmDialog } from "@/components/common/confirm-dialog";
import {
  useDeletePuskesmas,
  usePuskesmasList,
} from "@/lib/hooks/use-puskesmas";
import { useDebouncedValue } from "@/lib/hooks/use-debounced-value";
import { asApiError } from "@/lib/api/client";
import type { Puskesmas } from "@/lib/api/types";

export default function PuskesmasPage() {
  const page = usePuskesmasListStore((s) => s.page);
  const name = usePuskesmasListStore((s) => s.name);
  const setPage = usePuskesmasListStore((s) => s.setPage);
  const setName = usePuskesmasListStore((s) => s.setName);
  const [createOpen, setCreateOpen] = useState(false);
  const [editing, setEditing] = useState<Puskesmas | null>(null);
  const [deleting, setDeleting] = useState<Puskesmas | null>(null);

  const debouncedName = useDebouncedValue(name);
  const query = useMemo(
    () => ({ page, size: 20, name: debouncedName.trim() || undefined }),
    [page, debouncedName],
  );
  const list = usePuskesmasList(query);
  const del = useDeletePuskesmas();

  const handleDelete = async () => {
    if (!deleting) return;
    try {
      await del.mutateAsync(deleting.id);
      toast.success("Puskesmas dihapus");
      setDeleting(null);
    } catch (err) {
      toast.error(asApiError(err).message);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Puskesmas"
        description="Puskesmas peserta CKG Bot dan kredensial Baca ASIK-nya."
        actions={
          <Button onClick={() => setCreateOpen(true)}>
            <Plus className="h-4 w-4" />
            Puskesmas Baru
          </Button>
        }
      />

      <div className="relative w-full max-w-sm">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--muted-foreground)]" />
        <Input
          placeholder="Cari berdasarkan nama…"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="h-9 pl-9"
        />
      </div>

      {list.error && <ErrorState error={list.error} />}

      <Card className="overflow-hidden">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Nama</TableHead>
              <TableHead className="w-[120px]">Aksi</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {list.data?.items.map((p) => (
              <TableRow key={p.id}>
                <TableCell className="font-medium">
                  <Link
                    to={`/puskesmas/${p.id}`}
                    className="hover:underline"
                  >
                    {p.name}
                  </Link>
                </TableCell>
                <TableCell>
                  <div className="flex items-center gap-1">
                    <Button
                      variant="ghost"
                      size="icon"
                      asChild
                      className="h-8 w-8"
                      aria-label={`Buka detail ${p.name}`}
                    >
                      <Link to={`/puskesmas/${p.id}`}>
                        <ExternalLink className="h-4 w-4" />
                      </Link>
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => setEditing(p)}
                      className="h-8 w-8"
                      aria-label={`Ubah ${p.name}`}
                    >
                      <Pencil className="h-4 w-4" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => setDeleting(p)}
                      className="h-8 w-8 text-[var(--destructive)]"
                      aria-label={`Hapus ${p.name}`}
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {list.data && list.data.items.length === 0 && (
          <div className="p-6">
            <EmptyState
              title="Belum ada puskesmas"
              description={
                name
                  ? "Tidak ada yang cocok. Coba kata kunci lain."
                  : "Buat puskesmas pertama untuk memulai."
              }
            />
          </div>
        )}
      </Card>

      {list.data && (
        <Pagination
          page={list.data.page}
          pages={list.data.pages}
          total={list.data.total}
          onPageChange={setPage}
        />
      )}

      <PuskesmasFormDialog
        open={createOpen || !!editing}
        onOpenChange={(v) => {
          if (!v) {
            setCreateOpen(false);
            setEditing(null);
          }
        }}
        puskesmas={editing ?? undefined}
      />

      <ConfirmDialog
        open={!!deleting}
        onOpenChange={(v) => !v && setDeleting(null)}
        title="Hapus puskesmas?"
        description={
          deleting
            ? `"${deleting.name}" dihapus dari daftar dan petugasnya tidak bisa lagi masuk lewat SIMPUS. Ini permanen: tidak ada cara memulihkannya dari aplikasi, dan login SIMPUS berikutnya tidak membuatnya ulang.`
            : undefined
        }
        confirmLabel="Hapus"
        destructive
        loading={del.isPending}
        onConfirm={handleDelete}
      />
    </div>
  );
}
