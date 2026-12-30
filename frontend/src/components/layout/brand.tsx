import Link from "next/link";
import Image from "next/image";
import mark from "@/app/icon.svg";
export function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <Link
      href="/"
      aria-label="DataMind AI home"
      className="inline-flex gap-2.5 items-center text-[22px] font-bold tracking-[-.055em] whitespace-nowrap"
    >
      <Image src={mark} width={35} height={35} alt="" />
      {!compact && (
        <span>
          DataMind <span className="text-accent">AI</span>
        </span>
      )}
    </Link>
  );
}
