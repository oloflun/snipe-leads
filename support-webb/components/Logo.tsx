import Image from "next/image";
import { cn } from "@/lib/utils";

/**
 * Husets märke, samma varumärkesfiler som huvudappen (kopierade till public/).
 * Svart och vitt är två FILER, aldrig ett invert-filter — ett inverterat
 * mörkt märke är inte samma sak som det vita originalet.
 */
export function Logo({
  compact = false,
  tone = "ink",
  className
}: Readonly<{ compact?: boolean; tone?: "ink" | "paper"; className?: string }>) {
  const fil = tone === "paper" ? "-white" : "";

  if (compact) {
    return (
      <Image
        src={`/snajp-s-logo${fil}.svg`}
        alt="Snajp"
        width={384}
        height={384}
        className={cn("h-[43px] w-auto object-contain", className)}
        priority
      />
    );
  }

  return (
    <Image
      src={`/snajp-logo${fil}.svg`}
      alt="Snajp"
      width={1032}
      height={540}
      className={cn("h-[49px] w-auto object-contain", className)}
      priority
    />
  );
}
