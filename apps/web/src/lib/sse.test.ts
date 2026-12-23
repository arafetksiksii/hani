import { describe, expect, it } from "vitest";
import { parseSse, type SseEvent } from "./sse";

function feed(chunks: string[]): SseEvent[] {
  let rest = "";
  const all: SseEvent[] = [];
  for (const chunk of chunks) {
    const parsed = parseSse(rest + chunk);
    rest = parsed.rest;
    all.push(...parsed.events);
  }
  return all;
}

describe("parseSse", () => {
  it("joins an event split mid-line across chunks", () => {
    expect(feed(['event: tok', 'en\ndata: "Hel', 'lo"\n', "\n"])).toEqual([
      { event: "token", data: '"Hello"' },
    ]);
  });

  it("reads several events from one chunk", () => {
    const chunk = 'event: token\ndata: "a"\n\nevent: token\ndata: "b"\n\nevent: done\ndata: {"message_id": "m1"}\n\n';
    expect(feed([chunk])).toEqual([
      { event: "token", data: '"a"' },
      { event: "token", data: '"b"' },
      { event: "done", data: '{"message_id": "m1"}' },
    ]);
  });

  it("ignores ping comments", () => {
    expect(feed([": ping\n\n", 'event: token\r\ndata: "x"\r\n\r\n', ": ping\n\n"])).toEqual([
      { event: "token", data: '"x"' },
    ]);
  });

  it("reads an error event", () => {
    expect(feed(['event: error\ndata: {"message": "Try again."}\n\n'])).toEqual([
      { event: "error", data: '{"message": "Try again."}' },
    ]);
  });

  it("keeps an unfinished event for the next chunk", () => {
    expect(parseSse('event: token\ndata: "a"\n')).toEqual({ events: [], rest: 'event: token\ndata: "a"\n' });
  });
});
