import type { ReactNode } from "react";
import { auth0Enabled } from "@/lib/auth0";
import { AppHeader } from "./app-header";
import { SessionGate } from "./session";

/** Every page: the sign-in gate, then the header and the page. Inside the page so the layout always renders it. */
export function Screen({ children }: { children: ReactNode }) {
  return (
    <SessionGate mode={auth0Enabled ? "auth0" : "dev"}>
      <AppHeader />
      {children}
    </SessionGate>
  );
}
