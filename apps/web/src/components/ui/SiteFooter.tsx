import Link from "next/link";
import Image from "next/image";

export function SiteFooter() {
  return (
    <footer className="relative z-10 bg-transparent px-5 py-2 text-xs text-ink-soft sm:px-8">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <Image src="/ensapia-logo.svg" alt="ENSAPIA (구 코코네 기업)" width={80} height={20} className="h-4 w-auto sm:h-5" />
        <div className="flex items-center gap-4 sm:gap-6">
          <Link href="https://github.com/leena-0/Ringtopia" target="_blank" rel="noopener noreferrer" className="font-medium text-ink hover:underline">GitHub ↗</Link>
          <span aria-label="천주 10M Heroes" className="inline-flex items-center gap-1 whitespace-nowrap font-semibold tracking-tight text-[#193d1e]">
            <svg viewBox="0 0 40 40" className="size-6 shrink-0" aria-hidden="true">
              <circle cx="20" cy="20" r="18" fill="#f4b92c" stroke="#4b3215" strokeWidth="2" />
              <circle cx="20" cy="20" r="14.5" fill="#ffdb55" stroke="#d49519" strokeWidth="1.5" />
              <text x="20" y="16" textAnchor="middle" fill="#5b3911" fontSize="8" fontWeight="700">천주</text>
              <rect x="15" y="19" width="10" height="10" rx="1" fill="#60390f" />
              <rect x="18" y="22" width="4" height="4" fill="#ffdb55" />
            </svg>
            <span>10M Heroes</span>
          </span>
        </div>
      </div>
    </footer>
  );
}
