import { useEffect, useMemo } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { AsyncCombobox } from "@/components/ui/async-combobox";
import {
  CronBackfillCreate,
  type CronBackfillCreateInput,
  type CronMergeModeT,
  type CronSourceScopeT,
} from "@/lib/api/types";
import { useCreateCronBackfill } from "@/lib/hooks/use-cron-backfill";
import {
  usePuskesmas,
  usePuskesmasOptions,
} from "@/lib/hooks/use-puskesmas";
import { applyApiErrorToForm } from "@/lib/api/form-errors";

const KNOWN_FIELDS = [
  "puskesmas_id",
  "date_from",
  "date_to",
  "merge_mode",
  "source_scope",
  "mandiri_only",
  "sync_mode",
  "create_new",
] as const;

function yesterdayJakartaISO(): string {
  const todayJakarta = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Jakarta",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
  const d = new Date(`${todayJakarta}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() - 1);
  return d.toISOString().slice(0, 10);
}

export function CronBackfillFormDialog({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
}) {
  const create = useCreateCronBackfill();
  const defaultDate = useMemo(() => yesterdayJakartaISO(), []);

  const form = useForm<CronBackfillCreateInput>({
    resolver: zodResolver(CronBackfillCreate),
    defaultValues: {
      puskesmas_id: "",
      date_from: defaultDate,
      date_to: defaultDate,
      merge_mode: "normal",
      source_scope: "both",
      mandiri_only: false,
      sync_mode: "off",
      create_new: false,
    },
  });

  const puskesmasId = form.watch("puskesmas_id");
  const pkDetail = usePuskesmas(puskesmasId || undefined);
  const mandiriOnly = form.watch("mandiri_only") ?? false;
  const isNone = form.watch("source_scope") === "none";
  const syncMode = form.watch("sync_mode") ?? "off";
  const createNew = form.watch("create_new") ?? false;

  useEffect(() => {
    if (open) {
      form.reset({
        puskesmas_id: "",
        date_from: defaultDate,
        date_to: defaultDate,
        merge_mode: "normal",
        source_scope: "both",
        mandiri_only: false,
        sync_mode: "off",
        create_new: false,
      });
    }
  }, [open, defaultDate, form]);

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      await create.mutateAsync(values);
      toast.success("Backfill dimulai");
      onOpenChange(false);
    } catch (err) {
      applyApiErrorToForm(err, form.setError, KNOWN_FIELDS);
    }
  });

  const pending = create.isPending;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Jalankan untuk rentang tanggal</DialogTitle>
          <DialogDescription>
            Membaca sumber yang dipilih lalu menggabungkan data untuk setiap
            tanggal dalam rentang, maju satu hari demi satu hari. Jika
            dibatalkan, data tanggal yang sudah selesai tetap tersimpan.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={onSubmit} className="space-y-4">
          <div className="space-y-2">
            <Label>Puskesmas</Label>
            <AsyncCombobox
              value={puskesmasId || undefined}
              onChange={(v) =>
                form.setValue("puskesmas_id", v ?? "", {
                  shouldDirty: true,
                  shouldValidate: true,
                })
              }
              useOptions={usePuskesmasOptions}
              selectedLabel={pkDetail.data?.name}
              placeholder="Pilih puskesmas…"
            />
            {form.formState.errors.puskesmas_id && (
              <p className="text-xs text-[var(--destructive)]">
                {form.formState.errors.puskesmas_id.message}
              </p>
            )}
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div className="space-y-2">
              <Label htmlFor="bf-from">Dari tanggal</Label>
              <Input
                id="bf-from"
                type="date"
                {...form.register("date_from")}
              />
              {form.formState.errors.date_from && (
                <p className="text-xs text-[var(--destructive)]">
                  {form.formState.errors.date_from.message}
                </p>
              )}
            </div>
            <div className="space-y-2">
              <Label htmlFor="bf-to">Sampai tanggal</Label>
              <Input id="bf-to" type="date" {...form.register("date_to")} />
              {form.formState.errors.date_to && (
                <p className="text-xs text-[var(--destructive)]">
                  {form.formState.errors.date_to.message}
                </p>
              )}
            </div>
          </div>

          <div className="flex items-start justify-between gap-4 rounded-xl bg-[var(--muted)]/60 p-4">
            <div className="space-y-1">
              <Label htmlFor="bf-mandiri">Pemeriksaan Mandiri saja</Label>
              <p className="text-xs text-[var(--muted-foreground)]">
                Hanya membaca form Pemeriksaan Mandiri untuk pasien yang sudah
                ada di CKG Bot tetapi belum memilikinya — Nakes/Tatalaksana tidak
                disentuh. Sumber otomatis ASIK.
              </p>
            </div>
            <Switch
              id="bf-mandiri"
              checked={mandiriOnly}
              disabled={isNone}
              onCheckedChange={(v) => {
                form.setValue("mandiri_only", v, { shouldDirty: true });
                if (v) {
                  form.setValue("source_scope", "asik_only", {
                    shouldDirty: true,
                  });
                  if (form.getValues("merge_mode") === "normal") {
                    form.setValue("merge_mode", "force_remerge", {
                      shouldDirty: true,
                    });
                  }
                }
              }}
            />
          </div>

          <div className="space-y-2">
            <Label>Sumber</Label>
            <Select
              value={form.watch("source_scope")}
              onValueChange={(v) => {
                const scope = v as CronSourceScopeT;
                form.setValue("source_scope", scope, { shouldDirty: true });
                if (scope === "none") {
                  // Sync-only: needs sync on, can't be no_merge, can't be mandiri.
                  if ((form.getValues("sync_mode") ?? "off") === "off") {
                    form.setValue("sync_mode", "normal", { shouldDirty: true });
                  }
                  if (form.getValues("merge_mode") === "no_merge") {
                    form.setValue("merge_mode", "normal", { shouldDirty: true });
                  }
                  if (form.getValues("mandiri_only")) {
                    form.setValue("mandiri_only", false, { shouldDirty: true });
                  }
                }
              }}
              disabled={mandiriOnly}
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="both">Keduanya (SIMPUS + ASIK)</SelectItem>
                <SelectItem value="epus_only">SIMPUS saja</SelectItem>
                <SelectItem value="asik_only">ASIK saja</SelectItem>
                <SelectItem value="none">Tanpa baca ulang (isi ASIK saja)</SelectItem>
              </SelectContent>
            </Select>
            <p className="text-xs text-[var(--muted-foreground)]">
              {mandiriOnly
                ? "Dikunci ke ASIK untuk backfill Pemeriksaan Mandiri."
                : isNone
                  ? "Tanpa baca ulang: menggabungkan pasien cocok yang belum digabung dari data yang ada, lalu mengisi ASIK. Wajib dengan isi ASIK aktif; berjalan sendiri (tidak boleh ada backfill lain untuk puskesmas ini)."
                  : "Pilih satu sumber untuk membacanya saja (mis. tarik ulang SIMPUS, lalu gabungkan). Backfill SIMPUS saja dan ASIK saja boleh berjalan bersamaan untuk satu puskesmas. Agar keduanya tidak bertabrakan pada tanggal yang sama, setel salah satunya ke “Tanpa penggabungan” (atau pakai rentang yang tidak bertumpuk)."}
            </p>
          </div>

          <div className="space-y-2">
            <Label>Mode penggabungan</Label>
            <Select
              value={form.watch("merge_mode")}
              onValueChange={(v) =>
                form.setValue("merge_mode", v as CronMergeModeT, {
                  shouldDirty: true,
                })
              }
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="normal">Normal (gabungkan pasien baru)</SelectItem>
                <SelectItem value="force_remerge">
                  Gabung ulang semua
                </SelectItem>
                {!isNone && (
                  <SelectItem value="no_merge">
                    Tanpa penggabungan (baca data saja)
                  </SelectItem>
                )}
              </SelectContent>
            </Select>
            <p className="text-xs text-[var(--muted-foreground)]">
              Gabung ulang semua memproses lagi pasien yang sudah digabung (mis.
              setelah konverter berubah). Tanpa penggabungan hanya membaca data;
              penggabungan bisa dijalankan nanti.
              {isNone ? " Tanpa penggabungan tidak tersedia untuk backfill tanpa baca ulang." : ""}
            </p>
          </div>

          {/* ASIK: fill toggle (sync_mode) + create toggle (create_new).
              Source = None (sync-only) makes sync mandatory, so "fill exam"
              is forced on there. Force sub-option maps
              normal↔force_resync. */}
          <div className="space-y-2 rounded-xl bg-[var(--muted)]/60 p-4">
            <div className="flex items-start justify-between gap-4">
              <div className="space-y-1">
                <Label htmlFor="bf-create-missing">
                  Isi juga pemeriksaan ASIK untuk pasien yang sudah ada di ASIK
                </Label>
                <p className="text-xs text-[var(--muted-foreground)]">
                  Setelah penggabungan tiap tanggal, isi pemeriksaan ASIK untuk
                  pasien yang sudah ada di ASIK (NIK cocok di SIMPUS + ASIK).
                  Diabaikan bila mode penggabungan Tanpa penggabungan.
                  {isNone ? " Wajib (tidak bisa dimatikan) untuk backfill tanpa baca ulang." : ""}
                </p>
              </div>
              <Switch
                id="bf-create-missing"
                checked={syncMode !== "off"}
                disabled={isNone}
                onCheckedChange={(v) => {
                  if (v) {
                    form.setValue("sync_mode", "normal", { shouldDirty: true });
                  } else {
                    // Off clears the force sub-option and create-new — both
                    // require sync on (the backend rejects create_new + sync off).
                    form.setValue("sync_mode", "off", { shouldDirty: true });
                    form.setValue("create_new", false, { shouldDirty: true });
                  }
                }}
              />
            </div>
            {syncMode !== "off" && (
              <div className="ml-1 flex items-center gap-2">
                <input
                  id="bf-sync-force"
                  type="checkbox"
                  className="h-4 w-4 accent-[var(--primary)]"
                  checked={syncMode === "force_resync"}
                  onChange={(e) =>
                    form.setValue(
                      "sync_mode",
                      e.target.checked ? "force_resync" : "normal",
                      { shouldDirty: true },
                    )
                  }
                />
                <Label
                  htmlFor="bf-sync-force"
                  className="cursor-pointer text-sm"
                >
                  Isi ulang pasien yang sudah pernah diisi (paksa isi ulang)
                </Label>
              </div>
            )}
          </div>

          <div className="flex items-start justify-between gap-4 rounded-xl bg-[var(--muted)]/60 p-4">
            <div className="space-y-1">
              <Label htmlFor="bf-create-new">
                Daftarkan juga pasien baru di ASIK
              </Label>
              <p className="text-xs text-[var(--muted-foreground)]">
                Setelah pengisian tiap tanggal, daftarkan pasien SIMPUS bertanda
                Tandai-CKG yang belum ada di ASIK, lalu isi pemeriksaannya. Perlu
                &ldquo;isi pemeriksaan&rdquo; aktif dan alamat default puskesmas
                sudah diisi.
              </p>
              {form.formState.errors.create_new && (
                <p className="text-xs text-[var(--destructive)]">
                  {form.formState.errors.create_new.message}
                </p>
              )}
            </div>
            <Switch
              id="bf-create-new"
              checked={createNew}
              disabled={syncMode === "off"}
              onCheckedChange={(v) =>
                form.setValue("create_new", v, { shouldDirty: true })
              }
            />
          </div>

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
              disabled={pending}
            >
              Batal
            </Button>
            <Button type="submit" disabled={pending}>
              {pending ? "Memulai…" : "Mulai"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
