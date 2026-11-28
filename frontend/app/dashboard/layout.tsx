"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  FolderKanban,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareText,
  Network,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Target,
  UserRound,
  Users,
  X,
} from "lucide-react";
import Spinner from "@/components/Spinner";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const navItems = [
  { href: "/dashboard", label: "I miei appunti", icon: LayoutDashboard, group: "main" },
  { href: "/dashboard/chat", label: "Chat di studio", icon: MessageSquareText, group: "main" },
  { href: "/dashboard/search", label: "Cerca negli appunti", icon: Search, group: "main" },
  { href: "/dashboard/projects", label: "Materie", icon: FolderKanban, group: "more" },
  { href: "/dashboard/tools", label: "Strumenti di studio", icon: Sparkles, group: "more" },
  { href: "/dashboard/profile", label: "Profilo", icon: UserRound, group: "more" },
  {
    href: "/dashboard/settings",
    label: "Impostazioni avanzate",
    icon: SlidersHorizontal,
    group: "more",
    adminOnly: true,
  },
  { href: "/dashboard/security", label: "Sicurezza", icon: ShieldCheck, group: "more", adminOnly: true },
  { href: "/dashboard/audit", label: "Audit log", icon: History, group: "more", adminOnly: true },
  { href: "/dashboard/eval", label: "Qualità RAG", icon: Target, group: "more", adminOnly: true },
  { href: "/dashboard/engineering", label: "Engineering", icon: Network, group: "more", adminOnly: true },
  {
    href: "/dashboard/admin",
    label: "Utenti",
    icon: Users,
    group: "more",
    adminOnly: true,
  },
] as const;

function pageTitle(pathname: string): string {
  if (pathname.startsWith("/dashboard/chat")) return "Chat di studio";
  if (pathname.startsWith("/dashboard/search")) return "Cerca negli appunti";
  if (pathname.startsWith("/dashboard/projects")) return "Materie e gruppi di studio";
  if (pathname.startsWith("/dashboard/tools")) return "Strumenti di studio";
  if (pathname.startsWith("/dashboard/security")) return "Sicurezza documenti";
  if (pathname.startsWith("/dashboard/audit")) return "Audit log";
  if (pathname.startsWith("/dashboard/eval")) return "Qualità RAG";
  if (pathname.startsWith("/dashboard/engineering")) return "Engineering Edition";
  if (pathname.startsWith("/dashboard/profile")) return "Profilo";
  if (pathname.startsWith("/dashboard/settings")) return "Impostazioni avanzate";
  if (pathname.startsWith("/dashboard/admin")) return "Gestione utenti";
  return "La tua area di studio";
}

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const { user, token, loading, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [singleUser, setSingleUser] = useState(false);

  useEffect(() => {
    if (!loading && !token) router.replace("/login");
  }, [loading, token, router]);

  useEffect(() => {
    api.config
      .get()
      .then((config) => setSingleUser(config.app_mode === "single_user"))
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  if (loading || !token) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="flex flex-col items-center gap-3 text-slate-500">
          <Spinner size={28} />
          <p className="text-sm">Verifica della sessione…</p>
        </div>
      </main>
    );
  }

  const initials = (user?.full_name || user?.email || "?")
    .split(/[\s@.]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");

  const renderNavItems = (group: "main" | "more") =>
    navItems
      .filter((item) => item.group === group)
      .filter((item) => {
        if (!("adminOnly" in item && item.adminOnly)) return true;
        if (singleUser) return item.href === "/dashboard/settings";
        return user?.role === "admin";
      })
      .map(({ href, label, icon: Icon }) => {
        const active =
          href === "/dashboard" ? pathname === href : pathname.startsWith(href);
        return (
          <Link
            key={href}
            href={href}
            className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${
              active
                ? "bg-brand-600 text-white shadow-sm"
                : "text-slate-400 hover:bg-white/5 hover:text-white"
            }`}
          >
            <Icon size={18} />
            {label}
          </Link>
        );
      });

  const sidebar = (
    <div className="flex h-full flex-col bg-slate-900 text-slate-200">
      <div className="flex items-center gap-3 border-b border-white/10 px-6 py-5">
        <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-500 text-white shadow-lg shadow-brand-950/40">
          <Network size={22} />
        </span>
        <span className="text-lg font-bold tracking-tight text-white">DocuSense</span>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          aria-label="Chiudi menu"
          className="ml-auto rounded-lg p-1.5 text-slate-400 hover:bg-white/10 hover:text-white lg:hidden"
        >
          <X size={20} />
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-6">
        <p className="mb-3 px-3 text-[11px] font-semibold uppercase tracking-widest text-slate-500">
          Studio
        </p>
        {renderNavItems("main")}
        <p className="mb-3 mt-7 px-3 text-[11px] font-semibold uppercase tracking-widest text-slate-500">
          Organizzazione
        </p>
        {renderNavItems("more")}
      </nav>

      <div className="border-t border-white/10 p-4">
        <div className="mb-3 flex items-center gap-3 rounded-xl bg-white/5 p-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-500/20 text-xs font-semibold text-brand-200">
            {initials || "?"}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-white">
              {user?.full_name || "Utente"}
            </p>
            <p className="truncate text-xs text-slate-400">{user?.email}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => {
            logout();
            router.replace("/login");
          }}
          className="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-slate-400 transition hover:bg-red-500/10 hover:text-red-300"
        >
          <LogOut size={18} />
          Esci
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 lg:block">{sidebar}</aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div
            className="absolute inset-0 bg-slate-900/60"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="absolute inset-y-0 left-0 w-72 max-w-[85vw] shadow-2xl">
            {sidebar}
          </aside>
        </div>
      )}

      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200 bg-white/90 px-4 backdrop-blur sm:px-6">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Apri menu"
            className="rounded-lg p-2 text-slate-600 transition hover:bg-slate-100 lg:hidden"
          >
            <Menu size={21} />
          </button>
          <h1 className="text-base font-semibold text-slate-900 sm:text-lg">
            {pageTitle(pathname)}
          </h1>
          {user?.role === "admin" && !singleUser && (
            <span className="ml-auto rounded-full bg-brand-50 px-2.5 py-1 text-xs font-semibold text-brand-700">
              Amministratore
            </span>
          )}
        </header>
        <main className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          {children}
        </main>
      </div>
    </div>
  );
}
