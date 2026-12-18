import { useState, useEffect } from "react";
import { useNavigate } from "react-router";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useStartScrape } from "@/lib/hooks/use-scrape";
import type { ScrapeKind } from "@/lib/api/types";
import { asApiError } from "@/lib/api/client";

const todayJakarta = () =>
  new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jakarta" }).format(new Date());

export function StartScrapeDialog({
  open,
  onOpenChange,
  puskesmasId,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  puskesmasId: string;
}) {
  const navigate = useNavigate();
  const [kind, setKind] = useState<ScrapeKind>("asik");
  const [date, setDate] = useState(todayJakarta);
  const start = useStartScrape(puskesmasId);

  useEffect(() => {
    if (open) {
      setKind("asik");
      setDate(todayJakarta());
    }
  }, [open]);

  const onSubmit = async () => {
    try {
      const job = await start.mutateAsync({
        kind,
        input: { date: date || null },
      });
      toast.success("Baca ASIK dimulai");
      onOpenChange(false);
      navigate(`/scrape-jobs/${job.id}`);
    } catch (err) {
      toast.error(asApiError(err).message);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Mulai baca ASIK</DialogTitle>
          <DialogDescription>
            Membaca data untuk tanggal yang dipilih. Bawaan: hari ini (WIB).
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div className="space-y-2">
            <Label>Sumber</Label>
            <Select value={kind} onValueChange={(v) => setKind(v as ScrapeKind)}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="asik">ASIK</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="scrape-date">Tanggal</Label>
            <Input
              id="scrape-date"
              type="date"
              value={date}
              onChange={(e) => setDate(e.target.value)}
            />
          </div>
        </div>
        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={start.isPending}
          >
            Batal
          </Button>
          <Button onClick={onSubmit} disabled={start.isPending}>
            {start.isPending ? "Memulai…" : "Mulai"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
