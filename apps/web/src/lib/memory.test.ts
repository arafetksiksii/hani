import { describe, expect, it } from "vitest";
import type { MemoryFile } from "./api";
import { groupFiles, lineDiff, parseSections } from "./memory";

const file = (path: string): MemoryFile => ({ path, title: path, content: "", updated_at: "" });

describe("memory", () => {
  it("reads sections and their bullets, empty sections included", () => {
    expect(parseSections("# Python\n\n## Knows\n- loops\n- lists\n\n## Struggles\n\n## Next\n- classes\n")).toEqual([
      { name: "Knows", bullets: ["loops", "lists"] },
      { name: "Struggles", bullets: [] },
      { name: "Next", bullets: ["classes"] },
    ]);
  });

  it("groups files in the order a learner reads them", () => {
    const groups = groupFiles([file("subjects/python.md"), file("preferences.md"), file("profile.md")]);
    expect(groups.map((g) => [g.label, g.files.map((f) => f.path)])).toEqual([
      ["About you", ["profile.md", "preferences.md"]],
      ["Subjects", ["subjects/python.md"]],
    ]);
  });

  it("diffs changed lines", () => {
    expect(lineDiff("# A\n- old\n- same\n", "# A\n- same\n- new\n")).toEqual({ removed: ["- old"], added: ["- new"] });
  });
});
