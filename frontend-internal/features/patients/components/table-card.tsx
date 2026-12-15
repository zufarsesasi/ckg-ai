import { Badge } from "@/components/ui/badge";
import { Card, CardHeader } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { PatientTable } from "@/features/patients/raw-patient";

export function TableCard({ table }: { table: PatientTable }) {
  return (
    <Card className="overflow-hidden">
      <CardHeader className="px-5 py-4 sm:px-6">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <h3 className="text-[15px] font-semibold text-[var(--foreground)]">
            {table.tabLabel} &gt; {table.tableLabel}
          </h3>
          <Badge variant="secondary" className="tabular-nums">
            {table.rows.length} baris
          </Badge>
        </div>
      </CardHeader>
      <div className="overflow-x-auto">
        <table className="w-full text-sm border-collapse">
          <thead>
            <tr className="border-y border-[var(--hairline)]">
              {table.headers.map((h) => (
                <th
                  key={h}
                  className="whitespace-nowrap px-5 py-2.5 text-left text-xs font-medium text-[var(--muted-foreground)] sm:px-6"
                >
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {table.rows.map((row, idx) => (
              <tr
                key={idx}
                className="border-b border-[var(--hairline)] last:border-0"
              >
                {table.headers.map((h) => {
                  const v = row[h];
                  const isEmpty = v === null || v === "";
                  return (
                    <td
                      key={h}
                      className={cn(
                        "px-5 py-2.5 align-top sm:px-6",
                        isEmpty
                          ? "text-[var(--muted-foreground)]"
                          : "text-[var(--foreground)]",
                      )}
                    >
                      {isEmpty ? "—" : v}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
