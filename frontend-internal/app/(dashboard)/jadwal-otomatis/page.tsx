import { useEffect, useState } from "react";
import { Link } from "react-router";
import { Controller, useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { AlertTriangle } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/common/page-header";
import { ErrorState } from "@/components/common/error-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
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
import { AlamatCascade } from "@/components/puskesmas/alamat-cascade";
import {
  JadwalIn,
  type Jadwal,
  type JadwalInput,
  type ProsesTerakhir,
} from "@/lib/api/jadwal";
import type { AlamatDefault } from "@/lib/api/alamat-default";
import type { AsikAlamatLevel, AsikDefaultAlamat } from "@/lib/api/types";
import { asApiError } from "@/lib/api/client";
import { applyApiErrorToForm } from "@/lib/api/form-errors";
import { useMyJadwal, useSetMyJadwal } from "@/lib/hooks/use-jadwal";
import {
  useMyAlamatDefault,
  useSetMyAlamatDefault,
} from "@/lib/hooks/use-alamat-default";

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

const dateFmt = new Intl.DateTimeFormat("id-ID", {
  day: "numeric",
  month: "long",
  year: "numeric",
});

// "2026-12-15" (a visit date, no time zone) → "15 Desember 2026".
function formatTanggal(ymd: string): string {
  const [y, m, d] = ymd.split("-").map(Number);
  return dateFmt.format(new Date(y, m - 1, d));
}

function prosesLabel(p: ProsesTerakhir): string {
  const mulai = p.mulai ? ` · ${formatWib(p.mulai)}` : "";
  switch (p.status) {
    case "berjalan":
      return `Sedang berjalan${mulai}`;
    case "berhasil":
      return `Berhasil${mulai}`;
    case "dibatalkan":
      return `Dihentikan${mulai}`;
    case "gagal": {
      const langkah = p.langkah_gagal ? ` di langkah ${p.langkah_gagal}` : "";
      const tgl = p.tanggal_gagal ? ` (kunjungan ${formatTanggal(p.tanggal_gagal)})` : "";
      return `Gagal${langkah}${tgl}`;
    }
  }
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

const ALAMAT_LEVELS = ["provinsi", "kota", "kecamatan", "kelurahan"] as const;
type AlamatPrefix = Partial<Record<(typeof ALAMAT_LEVELS)[number], AsikAlamatLevel>>;

// Saved address, else the leading levels of the SIMPUS-based suggestion
// (stops at the first level the backend could not match).
function initialAlamat(d: AlamatDefault): AlamatPrefix {
  if (d.alamat) return d.alamat;
  const out: AlamatPrefix = {};
  for (const level of ALAMAT_LEVELS) {
    const v = d.saran?.[level];
    if (!v) break;
    out[level] = v;
  }
  return out;
}

function isFull(a: AlamatPrefix): a is AsikDefaultAlamat {
  return ALAMAT_LEVELS.every((l) => a[l]);
}

function sameAlamat(a: AsikDefaultAlamat | null, b: AsikDefaultAlamat | null) {
  if (!a || !b) return a === b;
  return ALAMAT_LEVELS.every((l) => a[l].code === b[l].code);
}

function AlamatDefaultForm({ data }: { data: AlamatDefault }) {
  const save = useSetMyAlamatDefault();
  const [initial] = useState(() => initialAlamat(data));
  const [value, setValue] = useState<AsikDefaultAlamat | null>(() =>
    isFull(initial) ? initial : null,
  );
  const fromSaran = !data.alamat && Object.keys(initial).length > 0;

  const onSave = async () => {
    if (!value) return;
    try {
      await save.mutateAsync(value);
      toast.success("Alamat default disimpan");
    } catch (err) {
      toast.error(asApiError(err).message);
    }
  };

  return (
    <div className="space-y-4">
      {fromSaran && (
        <p className="text-[13px] text-[var(--muted-foreground)]">
          Isian di bawah adalah saran dari wilayah puskesmas di SIMPUS dan belum
          disimpan. Periksa, lengkapi bila ada yang kosong, lalu simpan.
        </p>
      )}
      <AlamatCascade initialValue={initial} onChange={setValue} />
      {!value && (
        <p className="text-[13px] text-[var(--muted-foreground)]">
          Pilih keempat tingkat (provinsi sampai kelurahan/desa) untuk bisa menyimpan.
        </p>
      )}
      <div className="flex items-center justify-between gap-4">
        <p className="text-[13px] text-[var(--muted-foreground)]">
          {data.diubah_pada
            ? `Terakhir diubah ${formatWib(data.diubah_pada)}${
                data.diubah_oleh ? ` oleh ${data.diubah_oleh}` : ""
              }`
            : data.alamat
              ? ""
              : "Belum pernah disimpan."}
        </p>
        <Button
          type="button"
          onClick={onSave}
          disabled={!value || save.isPending || sameAlamat(value, data.alamat)}
        >
          {save.isPending ? "Menyimpan…" : "Simpan alamat"}
        </Button>
      </div>
    </div>
  );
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
  const alamat = useMyAlamatDefault();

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
            Pendaftaran pasien baru akan dilewati sampai alamat default pasien
            baru diisi — lengkapi di kartu &ldquo;Alamat default pasien
            baru&rdquo; di bawah. Pengisian pasien yang sudah ada di ASIK tetap
            berjalan.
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
                        // Radix Select may emit "" when the form resets; Number("") would be 0.
                        onValueChange={(v) => v !== "" && field.onChange(Number(v))}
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
                        // Radix Select may emit "" when the form resets; Number("") would be 0.
                        onValueChange={(v) => v !== "" && field.onChange(Number(v))}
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
                <p className="text-[13px] text-[var(--muted-foreground)]">
                  Pilih jam di luar jam pelayanan. ASIK hanya mengizinkan satu sesi
                  per akun: selama CKG Bot berjalan, petugas yang membuka ASIK
                  dengan akun puskesmas yang sama akan keluar (logout), dan CKG Bot
                  terhenti bila petugas login.
                </p>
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

              {((data?.aktif && data?.next_run_at) ||
                data?.last_fired_at ||
                data?.proses_terakhir) && (
                <dl className="grid gap-x-6 gap-y-3 rounded-xl bg-[var(--muted)]/60 px-4 py-3 sm:grid-cols-2">
                  {data.next_run_at && data.aktif && (
                    <div>
                      <dt className="text-[13px] text-[var(--muted-foreground)]">
                        Berjalan berikutnya
                      </dt>
                      <dd className="text-sm">{formatWib(data.next_run_at)}</dd>
                    </div>
                  )}
                  {data.last_fired_at && (
                    <div>
                      {/* A fire skipped because another run was active still
                          advances last_fired_at, so this is "scheduled", not "ran". */}
                      <dt className="text-[13px] text-[var(--muted-foreground)]">
                        Terakhir dijadwalkan
                      </dt>
                      <dd className="text-sm">{formatWib(data.last_fired_at)}</dd>
                    </div>
                  )}
                  {data.proses_terakhir && (
                    <div className="sm:col-span-2">
                      <dt className="text-[13px] text-[var(--muted-foreground)]">
                        Proses terakhir
                      </dt>
                      <dd className="text-sm">{prosesLabel(data.proses_terakhir)}</dd>
                      {data.proses_terakhir.status === "dibatalkan" &&
                        data.proses_terakhir.alasan && (
                          <dd className="text-[13px] text-[var(--muted-foreground)]">
                            {data.proses_terakhir.alasan}
                          </dd>
                        )}
                    </div>
                  )}
                </dl>
              )}

              {data?.proses_terakhir?.status === "gagal" &&
                data.proses_terakhir.alasan && (
                  <Banner tone="destructive">
                    <p>{data.proses_terakhir.alasan}</p>
                  </Banner>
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
          <CardTitle>Alamat default pasien baru</CardTitle>
          <CardDescription>
            Dipakai saat CKG Bot mendaftarkan pasien baru ke ASIK. Diisi otomatis
            dari wilayah puskesmas di SIMPUS bila cocok — periksa dan lengkapi.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {alamat.error ? (
            <ErrorState error={alamat.error} />
          ) : alamat.data ? (
            <AlamatDefaultForm
              // Re-init the cascade after each save (new audit timestamp).
              key={alamat.data.diubah_pada ?? "kosong"}
              data={alamat.data}
            />
          ) : (
            <div className="space-y-2">
              <Skeleton className="h-9 w-full" />
              <Skeleton className="h-9 w-full" />
              <Skeleton className="h-9 w-full" />
              <Skeleton className="h-9 w-full" />
            </div>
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
