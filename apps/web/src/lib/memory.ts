import type { MemoryFile } from "./api";

export type Section = { name: string; bullets: string[] };
export type Group = { label: string; files: MemoryFile[] };

/** Read a memory file's `## Section` headings and their `- bullet` lines. */
export function parseSections(content: string): Section[] {
  const sections: Section[] = [];
  for (const raw of content.split("\n")) {
    const line = raw.trim();
    if (line.startsWith("## ")) sections.push({ name: line.slice(3).trim(), bullets: [] });
    else if (line.startsWith("- ") && sections.length) sections[sections.length - 1].bullets.push(line.slice(2).trim());
  }
  return sections;
}

const CORE = ["profile.md", "goals.md", "preferences.md"];
const FOLDERS = [
  ["subjects/", "Subjects"],
  ["projects/", "Projects"],
  ["mistakes/", "Mistakes"],
] as const;

/** About you (in profile, goals, preferences order), then Subjects, Projects, Mistakes; empty groups are left out. */
export function groupFiles(files: MemoryFile[]): Group[] {
  const groups: Group[] = [
    {
      label: "About you",
      files: files.filter((f) => CORE.includes(f.path)).sort((a, b) => CORE.indexOf(a.path) - CORE.indexOf(b.path)),
    },
    ...FOLDERS.map(([prefix, label]) => ({ label, files: files.filter((f) => f.path.startsWith(prefix)) })),
  ];
  return groups.filter((g) => g.files.length > 0);
}

/** Lines only in `before` were removed; lines only in `after` were added. Blank lines are ignored. */
export function lineDiff(before: string, after: string): { removed: string[]; added: string[] } {
  const lines = (text: string) => text.split("\n").filter((l) => l.trim());
  const old = lines(before);
  const now = lines(after);
  return { removed: old.filter((l) => !now.includes(l)), added: now.filter((l) => !old.includes(l)) };
}
