import type { Metadata } from "next";
import { Memory } from "@/components/memory";
import { Screen } from "@/components/screen";

export const metadata: Metadata = { title: "Memory | Hani" };

export default function MemoryPage() {
  return (
    <Screen>
      <Memory />
    </Screen>
  );
}
