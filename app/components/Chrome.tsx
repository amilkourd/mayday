"use client";
// The floating top bar: brand, incident, where you are, search, live links, the clock.
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { clock, type Incident } from "@/lib/events";
import { Logo } from "./Logo";
import { Badge, Exercise, Icon } from "./ui";

const TABS = [
  { href: "/board", label: "Board" },
  { href: "/timeline", label: "Timeline" },
  { href: "/report", label: "Report" },
];

export function Brand() {
  return (
    <Link href="/" aria-label="Mayday, home" className="flex items-center text-ink">
      <Logo className="h-[17px] w-auto" />
    </Link>
  );
}

export default function Chrome({
  incident,
  search,
  onBell,
  children,
}: {
  incident: Incident;
  search?: ReactNode;
  onBell?: () => void;
  children?: ReactNode;
}) {
  const path = usePathname();
  const waiting = incident.orders.filter((o) => o.status === "pending").length;
  const calls = Object.keys(incident.calls).length;
  const red = !!incident.mayday?.open;
  return (
    <header className="pointer-events-none relative z-30 flex flex-wrap items-center gap-2.5 px-5 pt-5">
      <div className="pointer-events-auto flex max-w-full flex-wrap items-center gap-2.5">
        <div className="glass-thin flex h-[52px] items-center gap-4 rounded-full pl-6 pr-2">
          <Brand />
          <span className="display whitespace-nowrap rounded-full bg-white/10 px-4 py-2 text-[15px]">{incident.title || "Standing by"}</span>
        </div>
        <nav className="glass-thin seg max-w-full overflow-x-auto" aria-label="Views">
          {TABS.map((t) => (
            <Link key={t.href} href={t.href} aria-current={path === t.href ? "page" : undefined}>
              {t.label}
            </Link>
          ))}
        </nav>
      </div>
      <div className="grow" />
      <div className="pointer-events-auto flex flex-wrap items-center gap-2.5">
        {search}
        <span className="glass-thin icon-btn" title="Radio, tags and web are connected">
          <Icon.signal />
        </span>
        <span className="glass-thin icon-btn" title={`${calls} calls`}>
          <Icon.headset />
          {calls ? (
            <span className="absolute -right-1 -top-1">
              <Badge n={calls} />
            </span>
          ) : null}
        </span>
        <button type="button" className="glass-thin icon-btn" aria-label={`${waiting} orders waiting`} onClick={onBell}>
          <Icon.bell />
          {waiting ? (
            <span className="absolute -right-1 -top-1">
              <Badge n={waiting} tone={red ? "red" : "orange"} />
            </span>
          ) : null}
        </button>
        <div className="glass-thin flex h-[52px] items-center gap-4 rounded-full pl-4 pr-5">
          <Exercise />
          <span className="mono text-[22px]">{clock(incident.t)}</span>
        </div>
        {children}
      </div>
    </header>
  );
}
