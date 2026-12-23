"use client";

import { ArrowRightStartOnRectangleIcon, UserCircleIcon } from "@heroicons/react/24/outline";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { DevBadge, useSession } from "./session";

const LINKS = [
  { href: "/", label: "Chat" },
  { href: "/memory", label: "Memory" },
] as const;

export function AppHeader() {
  const pathname = usePathname();
  const { mode, name, signOut } = useSession();
  return (
    <header className="flex h-14 shrink-0 items-center gap-4 border-b border-neutral-200 bg-white px-4 sm:gap-6">
      <Link href="/" className="text-lg font-semibold text-neutral-900">
        Hani
      </Link>
      <nav className="flex gap-1">
        {LINKS.map(({ href, label }) => (
          <Link
            key={href}
            href={href}
            aria-current={pathname === href ? "page" : undefined}
            className="rounded-lg px-3 py-1.5 text-neutral-600 hover:bg-neutral-100 aria-[current=page]:bg-indigo-50 aria-[current=page]:text-indigo-700"
          >
            {label}
          </Link>
        ))}
      </nav>
      <div className="ml-auto flex items-center gap-3">
        {mode === "dev" && (
          <span className="hidden sm:inline">
            <DevBadge />
          </span>
        )}
        <UserMenu name={name} onSignOut={signOut} />
      </div>
    </header>
  );
}

function UserMenu({ name, onSignOut }: { name: string; onSignOut: () => void }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (event: MouseEvent) => {
      if (!ref.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-label="Account"
        className="btn-ghost px-2"
      >
        <UserCircleIcon className="size-6" />
        <span className="hidden max-w-40 truncate sm:inline">{name}</span>
      </button>
      {open && (
        <div className="absolute right-0 z-20 mt-2 w-56 rounded-xl border border-neutral-200 bg-white p-1">
          <p className="truncate px-3 py-2 text-sm text-neutral-500">{name}</p>
          <button type="button" onClick={onSignOut} className="btn-ghost w-full justify-start">
            <ArrowRightStartOnRectangleIcon className="size-5" />
            Sign out
          </button>
        </div>
      )}
    </div>
  );
}
