import Link from "next/link";

import { Icon } from "@/components/ui";

export default function Header() {
  return (
    <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-5xl items-center gap-6 px-4 sm:px-6">
        <Link href="/" className="flex items-center gap-2 font-semibold text-slate-900">
          <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-emerald-700 text-white">
            <Icon.Logo className="h-4 w-4" />
          </span>
          TenderHunt
        </Link>
        <a
          href="https://t.me/tenderhunt_et_bot"
          className="ml-auto flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-slate-900"
        >
          <Icon.Send className="h-4 w-4" /> @tenderhunt_et_bot
        </a>
      </div>
    </header>
  );
}
