"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";

const NAV = [
  { href: "/overview", label: "Overview", icon: "grid" },
  { href: "/design", label: "Experiment Design", icon: "compass" },
  { href: "/analysis", label: "Experiment Analysis", icon: "bars" },
  { href: "/uplift", label: "Uplift Intelligence", icon: "target" },
  { href: "/simulator", label: "Campaign Simulator", icon: "coins" },
  { href: "/monitoring", label: "Monitoring", icon: "pulse" },
  { href: "/reports", label: "Reports", icon: "doc" },
  { href: "/data", label: "Data Management", icon: "db" },
  { href: "/system", label: "System Health", icon: "heart" },
] as const;

function Icon({ name }: { name: string }) {
  const common = { width: 18, height: 18, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  const paths: Record<string, React.ReactNode> = {
    grid: <><rect x="3" y="3" width="7" height="7" rx="1" /><rect x="14" y="3" width="7" height="7" rx="1" /><rect x="3" y="14" width="7" height="7" rx="1" /><rect x="14" y="14" width="7" height="7" rx="1" /></>,
    compass: <><circle cx="12" cy="12" r="9" /><polygon points="16,8 10,10 8,16 14,14" /></>,
    bars: <><line x1="4" y1="20" x2="4" y2="12" /><line x1="10" y1="20" x2="10" y2="6" /><line x1="16" y1="20" x2="16" y2="10" /><line x1="22" y1="20" x2="2" y2="20" /></>,
    target: <><circle cx="12" cy="12" r="8" /><circle cx="12" cy="12" r="4" /><circle cx="12" cy="12" r="0.6" fill="currentColor" /></>,
    coins: <><ellipse cx="9" cy="7" rx="6" ry="3" /><path d="M3 7v5c0 1.7 2.7 3 6 3s6-1.3 6-3V7" /><path d="M9 15c0 1.7 2.7 3 6 3s6-1.3 6-3v-5" /></>,
    pulse: <><path d="M3 12h4l2-6 4 12 2-6h6" /></>,
    doc: <><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5" /><line x1="9" y1="13" x2="15" y2="13" /><line x1="9" y1="17" x2="13" y2="17" /></>,
    db: <><ellipse cx="12" cy="5" rx="8" ry="3" /><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5" /><path d="M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6" /></>,
    heart: <><path d="M3 10h3l2-5 3 13 3-9 2 4h4" /></>,
  };
  return <svg {...common} aria-hidden>{paths[name]}</svg>;
}

export default function Sidebar() {
  const pathname = usePathname();
  return (
    <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-hair bg-surface md:flex">
      <Link href="/overview" className="flex items-center gap-2.5 px-5 py-5">
        <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent text-white">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M4 19V9M10 19V5M16 19v-7M22 19H2" /></svg>
        </span>
        <span className="text-[15px] font-semibold tracking-tight">LiftLab</span>
      </Link>
      <nav className="flex flex-col gap-0.5 px-3 py-2">
        {NAV.map((item) => {
          const active = pathname === item.href || pathname.startsWith(item.href + "/");
          return (
            <Link key={item.href} href={item.href}
              className={`flex items-center gap-3 rounded-lg px-3 py-2 text-[13.5px] transition-colors ${
                active ? "bg-surface-2 font-medium text-primary" : "text-secondary hover:bg-surface-2 hover:text-primary"
              }`}>
              <span className={active ? "text-accent" : ""}><Icon name={item.icon} /></span>
              {item.label}
            </Link>
          );
        })}
      </nav>
      <div className="mt-auto px-5 py-4 text-[11px] leading-relaxed text-secondary">
        LiftLab 2.0 · built on two public<br />randomized experiments
      </div>
    </aside>
  );
}
