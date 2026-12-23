"use client";

import { useUser } from "@auth0/nextjs-auth0/client";
import { createContext, useContext, useState, useSyncExternalStore, type FormEvent, type ReactNode } from "react";
import { configureApi, devName, devUserId, setDevName, type AuthMode } from "@/lib/api";
import { Bar } from "./skeleton";

type Session = { mode: AuthMode; name: string; signOut: () => void };

const SessionContext = createContext<Session | null>(null);

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (!session) throw new Error("useSession must be used inside SessionGate");
  return session;
}

/** Shows the sign-in screen until someone is signed in, then renders the app with their session. */
export function SessionGate({ mode, children }: { mode: AuthMode; children: ReactNode }) {
  return mode === "auth0" ? <Auth0Gate>{children}</Auth0Gate> : <DevGate>{children}</DevGate>;
}

function Auth0Gate({ children }: { children: ReactNode }) {
  const { user, isLoading } = useUser();
  // /auth/* are SDK routes in the proxy, not pages, so they need a full navigation.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  configureApi({ mode: "auth0", onSignedOut: () => window.location.assign("/auth/login") });
  if (isLoading || user === undefined) return <GateSkeleton />;
  if (!user) {
    return (
      <Welcome>
        <a href="/auth/login" className="btn-primary w-full text-center">
          Sign in
        </a>
      </Welcome>
    );
  }
  const session: Session = {
    mode: "auth0",
    name: user.name ?? user.email ?? "You",
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    signOut: () => window.location.assign("/auth/logout"),
  };
  return <SessionContext value={session}>{children}</SessionContext>;
}

// localStorage is the store; `storage` events keep other tabs in step.
const listeners = new Set<() => void>();
function subscribe(listener: () => void) {
  listeners.add(listener);
  window.addEventListener("storage", listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}
function saveName(name: string | null) {
  setDevName(name);
  listeners.forEach((listener) => listener());
}

function DevGate({ children }: { children: ReactNode }) {
  // undefined while rendering on the server, where localStorage does not exist.
  const name = useSyncExternalStore(subscribe, devName, () => undefined);
  configureApi({ mode: "dev", onSignedOut: () => saveName(null) });
  if (name === undefined) return <GateSkeleton />;
  if (!name) return <DevSignIn onSignIn={saveName} />;
  return <SessionContext value={{ mode: "dev", name, signOut: () => saveName(null) }}>{children}</SessionContext>;
}

function DevSignIn({ onSignIn }: { onSignIn: (name: string) => void }) {
  const [name, setName] = useState("");
  const valid = devUserId(name).length > 0;
  function submit(event: FormEvent) {
    event.preventDefault();
    if (valid) onSignIn(name.trim());
  }
  return (
    <Welcome>
      <form onSubmit={submit} className="space-y-3">
        <label htmlFor="dev-name" className="block text-sm font-medium text-neutral-700">
          What should Hani call you?
        </label>
        <input
          id="dev-name"
          autoFocus
          value={name}
          onChange={(event) => setName(event.target.value)}
          placeholder="Your name"
          maxLength={64}
          className="input w-full"
        />
        <button type="submit" disabled={!valid} className="btn-primary w-full">
          Continue
        </button>
        <p className="text-center">
          <DevBadge />
        </p>
      </form>
    </Welcome>
  );
}

export function DevBadge() {
  return (
    <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">
      development sign-in
    </span>
  );
}

function Welcome({ children }: { children: ReactNode }) {
  return (
    <main className="flex flex-1 items-center justify-center px-4 py-16">
      <div className="w-full max-w-sm space-y-6 rounded-2xl border border-neutral-200 bg-white p-8">
        <div className="space-y-2 text-center">
          <h1 className="text-2xl font-semibold text-neutral-900">Hani</h1>
          <p className="text-neutral-600">Your learning companion that remembers what you study.</p>
        </div>
        {children}
      </div>
    </main>
  );
}

function GateSkeleton() {
  return (
    <main className="flex flex-1 items-center justify-center px-4 py-16" aria-busy="true">
      <div className="w-full max-w-sm space-y-4 rounded-2xl border border-neutral-200 bg-white p-8">
        <Bar className="mx-auto h-7 w-24" />
        <Bar className="mx-auto h-4 w-56" />
        <Bar className="h-10 w-full" />
      </div>
    </main>
  );
}
