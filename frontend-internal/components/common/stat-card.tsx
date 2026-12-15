import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

interface StatCardProps {
  title: string;
  value: string | number | undefined;
  subtext?: string;
  loading?: boolean;
}

export function StatCard({ title, value, subtext, loading }: StatCardProps) {
  return (
    <Card>
      <CardHeader className="pb-1">
        <CardTitle className="text-[13px] font-medium tracking-normal text-[var(--muted-foreground)]">
          {title}
        </CardTitle>
      </CardHeader>
      <CardContent>
        <p className="text-[32px] font-semibold leading-none tracking-[-0.03em] tabular-nums">
          {loading ? "—" : (value ?? "—")}
        </p>
        {subtext && (
          <p className="mt-2 text-xs text-[var(--muted-foreground)]">{subtext}</p>
        )}
      </CardContent>
    </Card>
  );
}
