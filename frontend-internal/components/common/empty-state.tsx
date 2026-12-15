export function EmptyState({
  title,
  description,
}: {
  title: string;
  description?: string;
}) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-16 text-center">
      <p className="text-[15px] font-medium">{title}</p>
      {description && (
        <p className="mt-1 max-w-sm text-[13px] text-[var(--muted-foreground)]">
          {description}
        </p>
      )}
    </div>
  );
}
