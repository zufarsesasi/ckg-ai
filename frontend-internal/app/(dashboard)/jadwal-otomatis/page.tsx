import { useEffect } from "react";
import { Link } from "react-router";
import { Controller, useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { AlertTriangle } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/common/page-header";
import { ErrorState } from "@/components/common/error-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { JadwalIn, type Jadwal, type JadwalInput } from "@/lib/api/jadwal";
import { applyApiErrorToForm } from "@/lib/api/form-errors";
import { useMyJadwal, useSetMyJadwal } from "@/lib/hooks/use-jadwal";

const NOTES = [
  "Setiap hari pada jam yang dipilih, CKG Bot mengambil data kunjungan CKG hari itu dari SIMPUS.",
  "Data tersebut diisikan ke ASIK memakai akun ASIK puskesmas Anda (lihat menu Kredensial ASIK).",
  "Hasilnya dapat dilihat di menu “Progress Sync”.",
  "Mematikan pengisian otomatis menghentikan pengisian ke ASIK sampai dinyalakan lagi.",
] as const;

const KNOWN_FIELDS = [
  "aktif",
  "jam",
  "menit",
  "isi_asik",
  "daftarkan_pasien_baru",
] as const;

const HOURS = Array.from({ length: 24 }, (_, i) => i);
const QUARTERS = [0, 15, 30, 45] as const;

const pad = (n: number) => String(n).padStart(2, "0");

const dateTimeFmt = new Intl.DateTimeFormat("id-ID", {
  timeZone: "Asia/Jakarta",
  weekday: "long",
  day: "numeric",
  month: "long",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

function formatWib(iso: string): string {
  return `${dateTimeFmt.format(new Date(iso))} WIB`;
}

function toForm(j: Jadwal): JadwalInput {
  return {
    aktif: j.aktif,
    jam: j.jam,
    menit: j.menit,
    isi_asik: j.isi_asik,
    daftarkan_pasien_baru: j.daftarkan_pasien_baru,
  };
}

function Banner({
  tone,
  children,
}: {
  tone: "warning" | "destructive";
  children: React.ReactNode;
}) {
  return (
    <div
      role="alert"
      className={
        tone === "warning"
          ? "flex max-w-2xl gap-3 rounded-xl bg-[var(--warning-soft)] px-4 py-3 text-sm text-[var(--foreground)]"
          : "flex max-w-2xl gap-3 rounded-xl bg-[var(--destructive-soft)] px-4 py-3 text-sm text-[var(--foreground)]"
      }
    >
      <AlertTriangle
        className={
          tone === "warning"
            ? "mt-0.5 h-4 w-4 shrink-0 text-[var(--warning)]"
            : "mt-0.5 h-4 w-4 shrink-0 text-[var(--destructive)]"
        }
      />
      <div className="space-y-1">{children}</div>
    </div>
  );
}

export default function JadwalOtomatisPage() {
  const jadwal = useMyJadwal();
  const save = useSetMyJadwal();
  const data = jadwal.data;

  const form = useForm<JadwalInput>({
    resolver: zodResolver(JadwalIn),
    defaultValues: {
      aktif: false,
      jam: 20,
      menit: 0,
      isi_asik: false,
      daftarkan_pasien_baru: false,
    },
  });

  // Load server values into the form, but never clobber unsaved edits on a
  // background refetch.
  useEffect(() => {
    if (data && !form.formState.isDirty) form.reset(toForm(data));
  }, [data, form]);

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      const saved = await save.mutateAsync(values);
      form.reset(toForm(saved));
      toast.success("Jadwal disimpan");
    } catch (err) {
      applyApiErrorToForm(err, form.setError, KNOWN_FIELDS);
    }
  });

  const isiAsik = useWatch({ control: form.control, name: "isi_asik" });
  const daftarkan = useWatch({ control: form.control, name: "daftarkan_pasien_baru" });
  const menit = useWatch({ control: form.control, name: "menit" });
  const minuteOptions = (QUARTERS as readonly number[]).includes(menit)
    ? [...QUARTERS]
    : [...QUARTERS, menit].sort((a, b) => a - b);
  const errors = form.formState.errors;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Jadwal Otomatis"
        description="Atur kapan CKG Bot mengisi ASIK dari data kunjungan SIMPUS puskesmas Anda."
      />

      {jadwal.error && <ErrorState error={jadwal.error} />}

      {data && !data.kredensial_asik_terisi && (
        <Banner tone="warning">
          <p className="font-semibold">Kredensial ASIK belum diisi</p>
          <p>
            Pengisian otomatis belum bisa berjalan tanpa akun ASIK puskesmas.{" "}
            <Link to="/kredensial-asik" className="font-medium text-[var(--primary)] hover:underline">
              Isi kredensial ASIK
            </Link>
          </p>
        </Banner>
      )}

      {data?.login_asik_dijeda && (
        <Banner tone="destructive">
          <p className="font-semibold">Login ASIK dijeda</p>
          <p>
            Login ke ASIK gagal berulang kali, jadi pengisian otomatis berhenti
            sementara.{" "}
            <Link to="/kredensial-asik" className="font-medium text-[var(--primary)] hover:underline">
              Periksa kredensial ASIK
            </Link>
          </p>
        </Banner>
      )}

      {data && isiAsik && daftarkan && !data.alamat_default_terisi && (
        <Banner tone="warning">
          <p>
            Pendaftaran pasien baru akan dilewati sampai admin CKG Bot mengatur
            alamat default puskesmas Anda. Pengisian pasien yang sudah ada di
            ASIK tetap berjalan.
          </p>
        </Banner>
      )}

      <Card className="max-w-2xl">
        <CardHeader>
          <div className="flex items-center gap-2">
            <CardTitle>Jadwal</CardTitle>
            {data && (
              <Badge variant={data.aktif ? "success" : "secondary"}>
                {data.aktif ? "Aktif" : "Nonaktif"}
              </Badge>
            )}
          </div>
        </CardHeader>
        <CardContent>
          {jadwal.isLoading ? (
            <div className="space-y-3">
              <Skeleton className="h-5 w-64" />
              <Skeleton className="h-9 w-48" />
              <Skeleton className="h-5 w-72" />
            </div>
          ) : (
            <form onSubmit={onSubmit} className="space-y-6">
              <div className="flex items-center justify-between gap-4">
                <Label htmlFor="jadwal-aktif" className="cursor-pointer">
                  Pengisian otomatis aktif
                </Label>
                <Controller
                  control={form.control}
                  name="aktif"
                  render={({ field }) => (
                    <Switch
                      id="jadwal-aktif"
                      checked={field.value}
                      onCheckedChange={field.onChange}
                    />
                  )}
                />
              </div>

              <div className="space-y-2">
                <Label>Jam pengisian (WIB)</Label>
                <div className="flex items-center gap-2">
                  <Controller
                    control={form.control}
                    name="jam"
                    render={({ field }) => (
                      <Select
                        value={String(field.value)}
                        onValueChange={(v) => field.onChange(Number(v))}
                      >
                        <SelectTrigger className="w-24" aria-label="Jam">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          {HOURS.map((h) => (
                            <SelectItem key={h} value={String(h)}>
                              {pad(h)}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    )}
                  />
                  <span className="text-sm text-[var(--muted-foreground)]">:</span>
                  <Controller
                    control={form.control}
                    name="menit"
                    render={({ field }) => (
                      <Select
                        value={String(field.value)}
                        onValueChange={(v) => field.onChange(Number(v))}
                      >
                        <SelectTrigger className="w-24" aria-label="Menit">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          {minuteOptions.map((m) => (
                            <SelectItem key={m} value={String(m)}>
                              {pad(m)}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    )}
                  />
                </div>
                {(errors.jam || errors.menit) && (
                  <p className="text-xs text-[var(--destructive)]">
                    {errors.jam?.message ?? errors.menit?.message}
                  </p>
                )}
              </div>

              <div className="space-y-1">
                <div className="flex items-center justify-between gap-4">
                  <Label htmlFor="jadwal-isi-asik" className="cursor-pointer">
                    Isi formulir ASIK otomatis
                  </Label>
                  <Controller
                    control={form.control}
                    name="isi_asik"
                    render={({ field }) => (
                      <Switch
                        id="jadwal-isi-asik"
                        checked={field.value}
                        onCheckedChange={(v) => {
                          field.onChange(v);
                          // Registering new patients needs ASIK filling on.
                          if (!v)
                            form.setValue("daftarkan_pasien_baru", false, {
                              shouldDirty: true,
                            });
                        }}
                      />
                    )}
                  />
                </div>
                <p className="text-[13px] text-[var(--muted-foreground)]">
                  Data kunjungan dari SIMPUS diisikan ke formulir ASIK untuk
                  pasien yang sudah terdaftar di ASIK.
                </p>
              </div>

              <div className="space-y-1">
                <div className="flex items-center justify-between gap-4">
                  <Label
                    htmlFor="jadwal-daftarkan"
                    className={isiAsik ? "cursor-pointer" : "opacity-50"}
                  >
                    Daftarkan pasien yang belum ada di ASIK
                  </Label>
                  <Controller
                    control={form.control}
                    name="daftarkan_pasien_baru"
                    render={({ field }) => (
                      <Switch
                        id="jadwal-daftarkan"
                        checked={field.value}
                        onCheckedChange={field.onChange}
                        disabled={!isiAsik}
                      />
                    )}
                  />
                </div>
                <p className="text-[13px] text-[var(--muted-foreground)]">
                  Pasien dari SIMPUS yang belum ada di ASIK didaftarkan sebagai
                  pasien baru di ASIK, lalu formulirnya diisi. Hanya bisa
                  dinyalakan bila pengisian formulir ASIK aktif.
                </p>
                {errors.daftarkan_pasien_baru && (
                  <p className="text-xs text-[var(--destructive)]">
                    {errors.daftarkan_pasien_baru.message}
                  </p>
                )}
              </div>

              {(data?.next_run_at || data?.last_fired_at) && (
                <dl className="grid gap-x-6 gap-y-3 rounded-xl bg-[var(--muted)]/60 px-4 py-3 sm:grid-cols-2">
                  {data.next_run_at && (
                    <div>
                      <dt className="text-[13px] text-[var(--muted-foreground)]">
                        Berjalan berikutnya
                      </dt>
                      <dd className="text-sm">{formatWib(data.next_run_at)}</dd>
                    </div>
                  )}
                  {data.last_fired_at && (
                    <div>
                      <dt className="text-[13px] text-[var(--muted-foreground)]">
                        Terakhir berjalan
                      </dt>
                      <dd className="text-sm">{formatWib(data.last_fired_at)}</dd>
                    </div>
                  )}
                </dl>
              )}

              <div className="flex justify-end">
                <Button type="submit" disabled={!data || save.isPending}>
                  {save.isPending ? "Menyimpan…" : "Simpan"}
                </Button>
              </div>
            </form>
          )}
        </CardContent>
      </Card>

      <Card className="max-w-2xl">
        <CardHeader>
          <CardTitle>Cara kerja</CardTitle>
        </CardHeader>
        <CardContent>
          <ul className="list-disc space-y-2.5 pl-5 text-sm leading-relaxed marker:text-[var(--muted-foreground)]">
            {NOTES.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </div>
  );
}
