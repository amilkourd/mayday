"use client";
// The floating bar of the pages outside a running incident.
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { Brand } from "./Chrome";
import { Exercise } from "./ui";

const LINKS = [
  { href: "/board", label: "Board" },
  { href: "/incidents", label: "Incidents" },
  { href: "/bench", label: "Bench" },
  { href: "/stage", label: "Stage" },
  { href: "/how", label: "How it works" },
];

export default function SiteBar({ children }: { children?: ReactNode }) {
  const path = usePathname();
  return (
    <header className="relative z-30 flex flex-wrap items-center gap-2.5 px-5 pt-5">
      <div className="glass-thin flex h-[52px] items-center rounded-full px-6">
        <Brand />
      </div>
      <nav className="glass-thin seg scroll max-w-full overflow-x-auto" aria-label="Pages">
        {LINKS.map((l) => (
          <Link key={l.href} href={l.href} aria-current={path === l.href ? "page" : undefined}>
            {l.label}
          </Link>
        ))}
      </nav>
      <div className="grow" />
      {children}
      <div className="glass-thin flex h-[52px] items-center rounded-full px-4">
        <Exercise />
      </div>
    </header>
  );
}
