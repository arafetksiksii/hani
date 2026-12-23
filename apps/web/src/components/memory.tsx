"use client";

import { ArrowUturnLeftIcon, CheckIcon, PencilSquareIcon, PlusIcon, TrashIcon, XMarkIcon } from "@heroicons/react/24/outline";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { editMemory, listMemory, listRevisions, revertRevision, type MemoryEdit, type MemoryFile, type Revision } from "@/lib/api";
import { groupFiles, lineDiff, parseSections } from "@/lib/memory";
import { relativeTime } from "@/lib/time";
import { ErrorNote, toFailure, type Failure } from "./error-note";
import { Bar } from "./skeleton";

type Tab = "memory" | "history";

export function Memory() {
  const [tab, setTab] = useState<Tab>("memory");
  return (
    <main className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto max-w-3xl space-y-6 px-4 py-8">
        <div className="space-y-2">
          <h1 className="text-2xl font-semibold text-neutral-900">What Hani remembers about you</h1>
          <p className="text-neutral-600">
            Hani keeps these notes to teach you better. Correct anything that is wrong; every change can be undone.
          </p>
        </div>
        <div role="tablist" className="flex gap-1 border-b border-neutral-200">
          {(["memory", "history"] as const).map((t) => (
            <button
              key={t}
              type="button"
              role="tab"
              aria-selected={tab === t}
              onClick={() => setTab(t)}
              className="-mb-px border-b-2 border-transparent px-3 py-2 text-neutral-600 hover:text-neutral-900 aria-selected:border-indigo-600 aria-selected:text-indigo-700"
            >
              {t === "memory" ? "Memory" : "History"}
            </button>
          ))}
        </div>
        {tab === "memory" ? <MemoryFiles /> : <History />}
      </div>
    </main>
  );
}

function MemoryFiles() {
  const [files, setFiles] = useState<MemoryFile[] | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [rejections, setRejections] = useState<Record<string, string[]>>({});

  const load = useCallback(async () => {
    try {
      setFiles(await listMemory());
      setFailure(null);
    } catch (error) {
      setFailure(toFailure(error));
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- loading the files once on mount
    void load();
  }, [load]);

  async function apply(edit: MemoryEdit): Promise<boolean> {
    try {
      const result = await editMemory([edit]);
      setRejections((current) => ({ ...current, [edit.path]: result.rejected }));
      await load();
      return result.applied > 0;
    } catch (error) {
      setFailure(toFailure(error));
      return false;
    }
  }

  if (failure && !files) return <ErrorNote failure={failure} onRetry={() => void load()} />;
  if (!files) return <FilesSkeleton />;
  if (files.length === 0) {
    return (
      <p className="rounded-xl border border-dashed border-neutral-300 bg-white px-6 py-12 text-center text-neutral-600">
        Hani doesn&apos;t know anything about you yet. Chat a little and come back.
      </p>
    );
  }
  return (
    <div className="space-y-8">
      {failure && <ErrorNote failure={failure} />}
      {groupFiles(files).map((group) => (
        <section key={group.label} className="space-y-3">
          <h2 className="text-sm font-semibold tracking-wide text-neutral-500 uppercase">{group.label}</h2>
          {group.files.map((file) => (
            <FileCard key={file.path} file={file} rejected={rejections[file.path] ?? []} onEdit={apply} />
          ))}
        </section>
      ))}
    </div>
  );
}

function FileCard({
  file,
  rejected,
  onEdit,
}: {
  file: MemoryFile;
  rejected: string[];
  onEdit: (edit: MemoryEdit) => Promise<boolean>;
}) {
  return (
    <article className="space-y-4 rounded-xl border border-neutral-200 bg-white p-5">
      <header className="flex items-baseline justify-between gap-3">
        <h3 className="text-lg font-semibold text-neutral-900">{file.title}</h3>
        <span className="shrink-0 text-sm text-neutral-500">{relativeTime(file.updated_at)}</span>
      </header>
      {rejected.length > 0 && (
        <ul role="alert" className="space-y-1 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          {rejected.map((reason) => (
            <li key={reason}>Not saved: {reason}</li>
          ))}
        </ul>
      )}
      {parseSections(file.content).map((section) => (
        <div key={section.name} className="space-y-2">
          <h4 className="font-medium text-neutral-700">{section.name}</h4>
          <ul className="space-y-1">
            {section.bullets.map((bullet) => (
              <Bullet
                key={bullet}
                text={bullet}
                onSave={(next) => onEdit({ op: "update", path: file.path, old: bullet, new: next })}
                onRemove={() => void onEdit({ op: "remove", path: file.path, old: bullet })}
              />
            ))}
          </ul>
          <AddLine
            section={section.name}
            onAdd={(line) => onEdit({ op: "add", path: file.path, section: section.name, line })}
          />
        </div>
      ))}
    </article>
  );
}

function Bullet({
  text,
  onSave,
  onRemove,
}: {
  text: string;
  onSave: (next: string) => Promise<boolean>;
  onRemove: () => void;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (draft === null) return;
    if (draft.trim() === text) return setDraft(null);
    setBusy(true);
    if (await onSave(draft.trim())) setDraft(null);
    setBusy(false);
  }

  if (draft !== null) {
    return (
      <li>
        <form onSubmit={(event) => void save(event)} className="flex items-center gap-2">
          <input
            autoFocus
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => event.key === "Escape" && setDraft(null)}
            minLength={2}
            maxLength={300}
            aria-label="Edit note"
            className="input min-w-0 flex-1 py-1.5"
          />
          <button type="submit" disabled={busy || draft.trim().length < 2} className="btn-ghost px-2" aria-label="Save">
            <CheckIcon className="size-5" />
          </button>
          <button type="button" onClick={() => setDraft(null)} className="btn-ghost px-2" aria-label="Cancel">
            <XMarkIcon className="size-5" />
          </button>
        </form>
      </li>
    );
  }
  return (
    <li className="group flex items-start gap-2 rounded-lg px-2 py-1 hover:bg-neutral-50">
      <span className="mt-2.5 size-1.5 shrink-0 rounded-full bg-indigo-400" />
      <span className="min-w-0 flex-1 break-words text-neutral-800">{text}</span>
      <span className="flex shrink-0 gap-1 sm:opacity-0 sm:group-focus-within:opacity-100 sm:group-hover:opacity-100">
        <button type="button" onClick={() => setDraft(text)} className="rounded-md p-1 text-neutral-500 hover:bg-neutral-200" aria-label={`Edit "${text}"`}>
          <PencilSquareIcon className="size-4" />
        </button>
        <button type="button" onClick={onRemove} className="rounded-md p-1 text-neutral-500 hover:bg-neutral-200 hover:text-red-600" aria-label={`Remove "${text}"`}>
          <TrashIcon className="size-4" />
        </button>
      </span>
    </li>
  );
}

function AddLine({ section, onAdd }: { section: string; onAdd: (line: string) => Promise<boolean> }) {
  const [line, setLine] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    if (await onAdd(line.trim())) setLine("");
    setBusy(false);
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="flex items-center gap-2 pl-2">
      <input
        value={line}
        onChange={(event) => setLine(event.target.value)}
        maxLength={300}
        placeholder={`Add to ${section}`}
        aria-label={`Add to ${section}`}
        className="input min-w-0 flex-1 py-1.5 text-sm"
      />
      <button type="submit" disabled={busy || line.trim().length < 2} className="btn-ghost px-2" aria-label={`Add to ${section}`}>
        <PlusIcon className="size-5" />
      </button>
    </form>
  );
}

function FilesSkeleton() {
  return (
    <div className="space-y-3" aria-busy="true">
      <Bar className="h-4 w-24" />
      {[0, 1].map((card) => (
        <div key={card} className="space-y-3 rounded-xl border border-neutral-200 bg-white p-5">
          <Bar className="h-6 w-32" />
          <Bar className="h-4 w-20" />
          <Bar className="h-4 w-3/4" />
          <Bar className="h-4 w-2/3" />
        </div>
      ))}
    </div>
  );
}

function History() {
  const [revisions, setRevisions] = useState<Revision[] | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [undoing, setUndoing] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setRevisions(await listRevisions());
      setFailure(null);
    } catch (error) {
      setFailure(toFailure(error));
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- loading the history once on mount
    void load();
  }, [load]);

  async function undo(id: string) {
    setUndoing(id);
    try {
      await revertRevision(id);
      await load();
    } catch (error) {
      setFailure(toFailure(error));
    }
    setUndoing(null);
  }

  if (failure && !revisions) return <ErrorNote failure={failure} onRetry={() => void load()} />;
  if (!revisions) return <FilesSkeleton />;
  if (revisions.length === 0) {
    return <p className="py-12 text-center text-neutral-600">No changes yet. Every change Hani or you make shows up here.</p>;
  }
  return (
    <div className="space-y-3">
      {failure && <ErrorNote failure={failure} />}
      <ul className="space-y-3">
        {revisions.map((revision) => {
          const { removed, added } = lineDiff(revision.before, revision.after);
          return (
            <li key={revision.id} className="space-y-3 rounded-xl border border-neutral-200 bg-white p-4">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span
                  className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                    revision.author === "hani" ? "bg-indigo-50 text-indigo-700" : "bg-neutral-100 text-neutral-700"
                  }`}
                >
                  {revision.author === "hani" ? "Hani" : "You"}
                </span>
                <span className="font-mono text-sm text-neutral-600">{revision.path}</span>
                <span className="ml-auto text-sm text-neutral-500">{relativeTime(revision.created_at)}</span>
              </div>
              {revision.reason && <p className="text-neutral-800">{revision.reason}</p>}
              {(removed.length > 0 || added.length > 0) && (
                <pre className="overflow-x-auto rounded-lg bg-neutral-50 p-3 font-mono text-sm leading-6 whitespace-pre-wrap">
                  {removed.map((line) => (
                    <div key={`-${line}`} className="text-red-700">
                      − {line}
                    </div>
                  ))}
                  {added.map((line) => (
                    <div key={`+${line}`} className="text-emerald-700">
                      + {line}
                    </div>
                  ))}
                </pre>
              )}
              <button
                type="button"
                onClick={() => void undo(revision.id)}
                disabled={undoing !== null}
                className="btn-ghost -ml-3 text-sm"
              >
                <ArrowUturnLeftIcon className="size-4" />
                {undoing === revision.id ? "Undoing" : "Undo"}
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
