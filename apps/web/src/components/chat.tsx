"use client";

import { Bars3Icon, PaperAirplaneIcon, PlusIcon, TrashIcon, XMarkIcon } from "@heroicons/react/24/outline";
import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";
import {
  createConversation,
  deleteConversation,
  listConversations,
  listMessages,
  sendMessage,
  type Conversation,
} from "@/lib/api";
import { relativeTime } from "@/lib/time";
import { ErrorNote, toFailure, type Failure } from "./error-note";
import { Markdown } from "./markdown";
import { Bar } from "./skeleton";

type ChatMessage = { id: string; role: "user" | "assistant"; content: string };
type SendFailure = Failure & { text: string };

const STREAMING_ID = "streaming";

export function Chat() {
  const [conversations, setConversations] = useState<Conversation[] | null>(null);
  const [listFailure, setListFailure] = useState<Failure | null>(null);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[] | null>([]);
  const [loadFailure, setLoadFailure] = useState<Failure | null>(null);
  const [sendFailure, setSendFailure] = useState<SendFailure | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  // The conversation the learner is looking at, so a slow load for an older click is dropped.
  const shown = useRef<string | null>(null);

  const refreshConversations = useCallback(async () => {
    try {
      setConversations(await listConversations());
      setListFailure(null);
    } catch (error) {
      setListFailure(toFailure(error));
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- loading the list once on mount
    void refreshConversations();
  }, [refreshConversations]);

  async function openConversation(id: string) {
    setDrawerOpen(false);
    if (id === activeId) return;
    shown.current = id;
    setActiveId(id);
    setMessages(null);
    setLoadFailure(null);
    setSendFailure(null);
    try {
      const loaded = await listMessages(id);
      if (shown.current === id) setMessages(loaded);
    } catch (error) {
      if (shown.current === id) setLoadFailure(toFailure(error));
    }
  }

  function newChat() {
    setDrawerOpen(false);
    shown.current = null;
    setActiveId(null);
    setMessages([]);
    setLoadFailure(null);
    setSendFailure(null);
  }

  async function remove(conversation: Conversation) {
    if (!window.confirm(`Delete "${conversation.title ?? "New conversation"}"? This cannot be undone.`)) return;
    try {
      await deleteConversation(conversation.id);
      if (conversation.id === activeId) newChat();
      await refreshConversations();
    } catch (error) {
      setListFailure(toFailure(error));
    }
  }

  async function send(text: string) {
    setSendFailure(null);
    setStreaming(true);
    setMessages((current) => [
      ...(current ?? []),
      { id: crypto.randomUUID(), role: "user", content: text },
      { id: STREAMING_ID, role: "assistant", content: "" },
    ]);
    try {
      let id = activeId;
      if (!id) {
        id = (await createConversation()).id;
        shown.current = id;
        setActiveId(id);
      }
      const messageId = await sendMessage(id, text, (chunk) =>
        setMessages((current) =>
          (current ?? []).map((m) => (m.id === STREAMING_ID ? { ...m, content: m.content + chunk } : m)),
        ),
      );
      setMessages((current) => (current ?? []).map((m) => (m.id === STREAMING_ID ? { ...m, id: messageId } : m)));
    } catch (error) {
      setMessages((current) => (current ?? []).filter((m) => m.id !== STREAMING_ID));
      setSendFailure({ ...toFailure(error), text });
    } finally {
      setStreaming(false);
      void refreshConversations();
    }
  }

  function retry(failure: SendFailure) {
    // Drop the learner's message shown for the failed turn; sending again shows it once more.
    setMessages((current) => {
      const list = current ?? [];
      const last = list.at(-1);
      return last?.role === "user" && last.content === failure.text ? list.slice(0, -1) : list;
    });
    void send(failure.text);
  }

  const sidebar = (
    <Sidebar
      conversations={conversations}
      failure={listFailure}
      activeId={activeId}
      disabled={streaming}
      onNew={newChat}
      onOpen={(id) => void openConversation(id)}
      onDelete={(c) => void remove(c)}
      onRetry={() => void refreshConversations()}
    />
  );

  return (
    <main className="flex min-h-0 flex-1">
      <aside className="hidden w-72 shrink-0 border-r border-neutral-200 bg-white md:flex">{sidebar}</aside>
      {drawerOpen && (
        <div className="fixed inset-0 z-30 md:hidden" role="dialog" aria-modal="true" aria-label="Conversations">
          <button
            type="button"
            aria-label="Close conversations"
            className="absolute inset-0 bg-neutral-900/30"
            onClick={() => setDrawerOpen(false)}
          />
          <aside className="relative flex h-full w-72 max-w-[85vw] bg-white">
            {sidebar}
            <button
              type="button"
              aria-label="Close conversations"
              onClick={() => setDrawerOpen(false)}
              className="btn-ghost absolute top-3 right-2 px-2"
            >
              <XMarkIcon className="size-5" />
            </button>
          </aside>
        </div>
      )}
      <section className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-2 border-b border-neutral-200 bg-white px-2 py-2 md:hidden">
          <button type="button" onClick={() => setDrawerOpen(true)} className="btn-ghost px-2" aria-label="Open conversations">
            <Bars3Icon className="size-6" />
          </button>
          <span className="truncate text-neutral-700">
            {conversations?.find((c) => c.id === activeId)?.title ?? "New conversation"}
          </span>
        </div>
        <MessageList
          messages={messages}
          loadFailure={loadFailure}
          sendFailure={sendFailure}
          onRetry={retry}
        />
        <Composer disabled={streaming || messages === null} onSend={(text) => void send(text)} />
      </section>
    </main>
  );
}

function Sidebar(props: {
  conversations: Conversation[] | null;
  failure: Failure | null;
  activeId: string | null;
  disabled: boolean;
  onNew: () => void;
  onOpen: (id: string) => void;
  onDelete: (conversation: Conversation) => void;
  onRetry: () => void;
}) {
  const { conversations, failure, activeId, disabled } = props;
  return (
    <div className="flex min-h-0 w-full flex-col">
      <div className="p-3 pr-12 md:pr-3">
        <button type="button" onClick={props.onNew} disabled={disabled} className="btn-primary w-full">
          <PlusIcon className="size-5" />
          New chat
        </button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
        {failure && (
          <div className="px-1 pb-2">
            <ErrorNote failure={failure} onRetry={props.onRetry} />
          </div>
        )}
        {conversations === null && !failure && <ConversationSkeleton />}
        {conversations?.length === 0 && <p className="px-3 py-2 text-sm text-neutral-500">No conversations yet.</p>}
        <ul className="space-y-0.5">
          {conversations?.map((c) => (
            <li key={c.id} className="group relative">
              <button
                type="button"
                disabled={disabled}
                onClick={() => props.onOpen(c.id)}
                aria-current={c.id === activeId ? "true" : undefined}
                className="w-full rounded-lg px-3 py-2 pr-10 text-left hover:bg-neutral-100 disabled:opacity-60 aria-[current=true]:bg-indigo-50"
              >
                <span className="block truncate text-neutral-900">{c.title ?? "New conversation"}</span>
                <span className="block text-sm text-neutral-500">{relativeTime(c.updated_at)}</span>
              </button>
              <button
                type="button"
                disabled={disabled}
                onClick={() => props.onDelete(c)}
                aria-label={`Delete ${c.title ?? "New conversation"}`}
                className="absolute top-1/2 right-1 -translate-y-1/2 rounded-md p-1.5 text-neutral-400 hover:bg-neutral-200 hover:text-red-600 focus:opacity-100 md:opacity-0 md:group-hover:opacity-100"
              >
                <TrashIcon className="size-4" />
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

function ConversationSkeleton() {
  return (
    <div className="space-y-4 px-3 py-2" aria-busy="true">
      {["w-40", "w-32", "w-44"].map((width) => (
        <div key={width} className="space-y-2">
          <Bar className={`h-4 ${width}`} />
          <Bar className="h-3 w-20" />
        </div>
      ))}
    </div>
  );
}

function MessageList(props: {
  messages: ChatMessage[] | null;
  loadFailure: Failure | null;
  sendFailure: SendFailure | null;
  onRetry: (failure: SendFailure) => void;
}) {
  const { messages, loadFailure, sendFailure } = props;
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages, sendFailure]);

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto max-w-3xl space-y-6 px-4 py-6">
        {loadFailure && <ErrorNote failure={loadFailure} />}
        {messages === null && !loadFailure && <MessageSkeleton />}
        {messages?.length === 0 && (
          <div className="py-16 text-center">
            <h2 className="text-xl font-semibold text-neutral-900">What are you learning today?</h2>
            <p className="mt-2 text-neutral-600">Ask Hani anything. It remembers what matters for next time.</p>
          </div>
        )}
        {messages?.map((m) =>
          m.role === "user" ? (
            <div key={m.id} className="flex justify-end">
              <p className="max-w-[85%] rounded-2xl bg-indigo-600 px-4 py-2.5 whitespace-pre-wrap text-white">
                {m.content}
              </p>
            </div>
          ) : (
            <div key={m.id} className="text-neutral-800">
              {m.content ? <Markdown>{m.content}</Markdown> : <ReplySkeleton />}
            </div>
          ),
        )}
        {sendFailure && <ErrorNote failure={sendFailure} onRetry={() => props.onRetry(sendFailure)} />}
        <div ref={end} />
      </div>
    </div>
  );
}

function ReplySkeleton() {
  return (
    <div className="space-y-2" aria-label="Hani is writing">
      <Bar className="h-4 w-3/4" />
      <Bar className="h-4 w-1/2" />
    </div>
  );
}

function MessageSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true">
      <div className="flex justify-end">
        <Bar className="h-10 w-56 rounded-2xl" />
      </div>
      <div className="space-y-2">
        <Bar className="h-4 w-full" />
        <Bar className="h-4 w-5/6" />
        <Bar className="h-4 w-2/3" />
      </div>
    </div>
  );
}

function Composer({ disabled, onSend }: { disabled: boolean; onSend: (text: string) => void }) {
  const [text, setText] = useState("");
  const ready = !disabled && text.trim().length > 0;

  function submit() {
    if (!ready) return;
    onSend(text.trim());
    setText("");
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <div className="border-t border-neutral-200 bg-white px-4 py-3">
      <form
        className="mx-auto flex max-w-3xl items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <textarea
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={onKeyDown}
          disabled={disabled}
          rows={1}
          maxLength={8000}
          placeholder="Message Hani"
          aria-label="Message Hani"
          className="input max-h-48 min-h-11 flex-1 resize-none field-sizing-content"
        />
        <button type="submit" disabled={!ready} className="btn-primary size-11 shrink-0 p-0" aria-label="Send">
          <PaperAirplaneIcon className="size-5" />
        </button>
      </form>
    </div>
  );
}
