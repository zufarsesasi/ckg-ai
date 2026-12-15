import { HeartPulse } from "lucide-react";
import { cn } from "@/lib/utils";

/** The app mark: Apple-style rounded tile in the accent colour. */
export function BrandMark({ size = "md", className }: { size?: "md" | "lg"; className?: string }) {
  return (
    <span
      aria-hidden
      className={cn(
        "flex shrink-0 items-center justify-center bg-[var(--primary)] text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.25),0_1px_2px_rgb(0_0_0/0.1)]",
        size === "lg" ? "h-14 w-14 rounded-[16px]" : "h-7 w-7 rounded-[8px]",
        className,
      )}
    >
      <HeartPulse className={size === "lg" ? "h-7 w-7" : "h-4 w-4"} strokeWidth={2.25} />
    </span>
  );
}
