"use client";

import { useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { accessToken } from "./auth";
import "./chat.css";
import { DAILY_LIMIT, readUsed, useUsed, writeUsed } from "./quota";

type Message = {
  role: "user" | "assistant";
  content: string;
  status?: "error" | "stopped";
  problem?: string; // why the API refused, in words for the visitor
};

const MAX_CHARS = 20_000; // the API rejects longer messages

const SUGGESTIONS = [
  "What is the Warriors' win percentage this season?",
  "What does net rating tell me?",
  "Who has the best defense this season?",
];

const ICONS = {
  send: "M12 19V5M5 12l7-7 7 7",
  stop: "M8 5h8a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3V8a3 3 0 0 1 3-3z",
  copy: "M11.5 9h6a2.5 2.5 0 0 1 2.5 2.5v6a2.5 2.5 0 0 1-2.5 2.5h-6A2.5 2.5 0 0 1 9 17.5v-6A2.5 2.5 0 0 1 11.5 9zM5 15V6.5A1.5 1.5 0 0 1 6.5 5H15",
  redo: "M20 11a8 8 0 1 0-2.3 5.7M20 5v6h-6",
  check: "M5 12.5l4.5 4.5L19 7.5",
  plus: "M12 5v14M5 12h14",
};

function Icon({ name }: { name: keyof typeof ICONS }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d={ICONS[name]} />
    </svg>
  );
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      return;
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 1400);
  }
  return (
    <button type="button" className="cb-act" onClick={copy}>
      <Icon name={copied ? "check" : "copy"} />
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [server, setServer] = useState<"waking" | "online" | "offline">("waking");
  const used = useUsed();
  const request = useRef<AbortController | null>(null);
  const log = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const follow = useRef(true);

  const left = Math.max(0, DAILY_LIMIT - used);
  const locked = left === 0 && !busy;

  // Wake the API while the visitor reads and types, so the first answer skips the start-up wait.
  useEffect(() => {
    fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/health`)
      .then((res) => setServer(res.ok ? "online" : "offline"))
      .catch(() => setServer("offline"));
    accessToken().catch(console.error); // sign in early too; a question retries if this fails
  }, []);

  useEffect(() => {
    if (follow.current) log.current?.scrollTo({ top: log.current.scrollHeight });
  }, [messages, busy]);

  useEffect(() => {
    if (!box.current) return;
    box.current.style.height = "auto";
    box.current.style.height = `${Math.min(box.current.scrollHeight, 160)}px`;
  }, [input]);

  async function run(history: Message[], countIt: boolean) {
    const controller = new AbortController();
    request.current = controller;
    follow.current = true;
    if (countIt) writeUsed(readUsed() + 1);
    setBusy(true);
    let reply = "";
    let status: Message["status"];
    let problem: string | undefined;
    const show = () =>
      setMessages([...history, { role: "assistant", content: reply, status, problem }]);
    show();
    try {
      const token = await accessToken().catch((e) => {
        problem = "Could not start a session. Reload the page.";
        throw e;
      });
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({
          messages: history
            .filter((m) => m.content)
            .slice(-6) // every message counts against the model's limit per minute
            .map((m) => ({ role: m.role, content: m.content.slice(0, MAX_CHARS) })),
        }),
        signal: controller.signal,
      });
      const left = res.headers.get("X-Questions-Left"); // the API's count is the real one
      if (left !== null) writeUsed(DAILY_LIMIT - Number(left));
      if (res.status === 429 || res.status === 401) problem = (await res.json()).detail;
      if (res.status === 404 || res.status >= 502) throw new TypeError("API is offline"); // a stopped Modal app
      if (!res.ok || !res.body) throw new Error(`API returned ${res.status}`);
      setServer("online");
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        reply += decoder.decode(value, { stream: true });
        if (request.current === controller) show();
      }
      if (!reply) throw new Error("Empty reply");
    } catch (e) {
      status = controller.signal.aborted ? "stopped" : "error";
      if (status === "error") {
        console.error(e);
        // fetch throws TypeError when it cannot reach the API at all
        if (e instanceof TypeError && !reply && !problem) {
          problem = "The assistant is offline right now. Try again later.";
          setServer("offline");
        }
        // A question that failed before any answer is free.
        if (countIt && !reply) writeUsed(readUsed() - 1);
      }
    }
    if (request.current !== controller) return; // "New chat" was pressed
    show();
    setBusy(false);
    box.current?.focus({ preventScroll: true });
  }

  function send(text: string) {
    const content = text.trim();
    if (!content || busy || readUsed() >= DAILY_LIMIT) return;
    setInput("");
    run([...messages, { role: "user", content }], true);
  }

  function retry() {
    if (busy || locked) return;
    // A failed question was not counted, so count it now.
    run(messages.slice(0, -1), !messages.at(-1)?.content);
  }

  function newChat() {
    request.current?.abort();
    request.current = null;
    setMessages([]);
    setInput("");
    setBusy(false);
    box.current?.focus();
  }

  return (
    <main
      className={`cb ${locked ? "cb-locked" : ""} ${left === 1 ? "cb-low" : ""} ${server === "offline" ? "cb-down" : ""}`}
    >
      <header className="cb-head">
        <div className="cb-avatar">
          <span className="dot" />
        </div>
        <div className="cb-title">
          <h1>Courtside</h1>
          <span>
            {locked || server === "offline"
              ? "Offline"
              : server === "online"
                ? "Online"
                : "Waking up the server…"}
          </span>
        </div>
        <div
          className={`cb-quota ${left === 1 ? "low" : ""} ${left === 0 ? "out" : ""}`}
          title="Questions left today"
        >
          <span className="pips">
            {Array.from({ length: DAILY_LIMIT }, (_, i) => (
              <i key={i} className={i < left ? "on" : ""} />
            ))}
          </span>
          {left} left
        </div>
        <button
          type="button"
          className="cb-icon-btn"
          title="New chat"
          aria-label="New chat"
          onClick={newChat}
        >
          <Icon name="plus" />
        </button>
      </header>

      <div
        ref={log}
        className="cb-log"
        role="log"
        aria-live="polite"
        aria-busy={busy}
        onScroll={(e) => {
          const el = e.currentTarget;
          follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 140;
        }}
      >
        {messages.length === 0 && (
          <div className="cb-hero">
            <div className="cb-avatar" />
            <h2>Got any NBA questions?</h2>
            <p>
              {locked
                ? "Daily limit reached. Back online tomorrow."
                : "Team questions only: matchups, stats, predictions and news. Player questions are not covered."}
            </p>
            <div className="cb-chips">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  className="cb-chip"
                  disabled={locked}
                  onClick={() => send(s)}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        <div className="cb-col">
          {messages.map((m, i) => {
            if (m.role === "user")
              return (
                <div key={i} className="cb-msg user">
                  <div className="cb-body">
                    <span className="sr-only">You: </span>
                    {m.content}
                  </div>
                </div>
              );
            const last = i === messages.length - 1;
            const streaming = busy && last;
            return (
              <div key={i} className={`cb-msg bot ${m.status === "error" ? "err" : ""}`}>
                <div className="cb-avatar sm" />
                <div className={`cb-body ${streaming ? "cb-streaming" : ""}`}>
                  <span className="sr-only">Courtside: </span>
                  {m.content ? (
                    <div className="cb-prose">
                      {/* No images: a reply could use one to send data to another site. */}
                      <Markdown
                        remarkPlugins={[remarkGfm]}
                        disallowedElements={["img"]}
                        components={{
                          // A new tab, because leaving the page clears the chat.
                          a: ({ href, children }) => (
                            <a href={href} target="_blank" rel="noopener noreferrer">
                              {children}
                            </a>
                          ),
                        }}
                      >
                        {m.content}
                      </Markdown>
                    </div>
                  ) : streaming ? (
                    <div
                      className="cb-typing"
                      role="img"
                      aria-label={server === "waking" ? "Waking up the server" : "Thinking"}
                    >
                      <i />
                      <i />
                      <i />
                      {server === "waking" && <span>Waking up the server, about 15 seconds</span>}
                    </div>
                  ) : (
                    <p>
                      {m.status === "error"
                        ? (m.problem ?? "Something went wrong. Try again.")
                        : "Stopped."}
                    </p>
                  )}
                  {!streaming && (
                    <div className="cb-actions">
                      {m.content && <CopyButton text={m.content} />}
                      {last && (m.content || m.status === "error") && (
                        <button type="button" className="cb-act retry" onClick={retry}>
                          <Icon name="redo" />
                          Retry
                        </button>
                      )}
                    </div>
                  )}
                </div>
              </div>
            );
          })}
          {locked && messages.length > 0 && (
            <div className="cb-note">
              You used all {DAILY_LIMIT} questions today. Back online tomorrow.
            </div>
          )}
        </div>
      </div>

      <div className="cb-foot">
        <form
          className="cb-box"
          onSubmit={(e) => {
            e.preventDefault();
            send(input);
          }}
        >
          <textarea
            ref={box}
            className="cb-input"
            rows={1}
            aria-label="Message"
            placeholder={locked ? "Back online tomorrow" : "Ask about a team"}
            maxLength={MAX_CHARS}
            disabled={locked}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                send(input);
              }
            }}
          />
          {busy ? (
            <button
              key="stop"
              type="button"
              className="cb-send stop"
              aria-label="Stop"
              onClick={() => request.current?.abort()}
            >
              <Icon name="stop" />
            </button>
          ) : (
            <button
              key="send"
              type="submit"
              className="cb-send"
              aria-label="Send"
              disabled={locked || !input.trim()}
            >
              <Icon name="send" />
            </button>
          )}
        </form>
        <div className="cb-hint">
          {locked
            ? "Daily limit reached. Resets at midnight."
            : left === 1
              ? "Last question for today"
              : "Enter to send / Shift + Enter for a new line"}
        </div>
      </div>
    </main>
  );
}
