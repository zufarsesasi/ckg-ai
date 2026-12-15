import { asApiError } from "@/lib/api/client";

export function ErrorState({ error }: { error: unknown }) {
  const e = asApiError(error);
  return (
    <div className="rounded-xl bg-[var(--destructive-soft)] px-4 py-3 text-sm text-[var(--destructive)]">
      {e.messages.length > 1 ? (
        <ul className="list-disc pl-4 space-y-1">
          {e.messages.map((m, i) => <li key={i}>{m}</li>)}
        </ul>
      ) : (
        e.message
      )}
    </div>
  );
}
