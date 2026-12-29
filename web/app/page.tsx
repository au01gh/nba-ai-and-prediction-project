"use client";

import { useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { accessToken } from "./auth";
import "./chat.css";
import {
  QUESTIONS_PER_USER,
  readQuestionsUsed,
  useQuestionsUsed,
  writeQuestionsUsed
} from "./quota";

type Message = {
  role: "user" | "assistant";
  content: string;
  status?: "error" | "stopped";
  problem?: string; // shown to the visitor
};

const MAX_CHARS = 20_000; // same as MAX_CHARS in api/main.py

const SUGGESTIONS = [
  "Will the Knicks win their next game?",
  "What's the Warriors' win percentage this season?",
  "Latest news on the Lakers?"
];

const ICONS = {
  send: "M12 19V5M5 12l7-7 7 7",
  stop: "M8 5h8a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3V8a3 3 0 0 1 3-3z",
  copy:
    "M11.5 9h6a2.5 2.5 0 0 1 2.5 2.5v6a2.5 2.5 0 0 1-2.5 2.5h-6" +
    "A2.5 2.5 0 0 1 9 17.5v-6A2.5 2.5 0 0 1 11.5 9z" +
    "M5 15V6.5A1.5 1.5 0 0 1 6.5 5H15",
  redo: "M20 11a8 8 0 1 0-2.3 5.7M20 5v6h-6",
  check: "M5 12.5l4.5 4.5L19 7.5",
  plus: "M12 5v14M5 12h14"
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
  const questionsUsed = useQuestionsUsed();
  const request = useRef<AbortController | null>(null);
  const page = useRef<HTMLElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const follow = useRef(true);

  const questionsLeft = Math.max(0, QUESTIONS_PER_USER - questionsUsed);
  const locked = questionsLeft === 0 && !busy;
  const empty = messages.length === 0;

  // wake the api early
  useEffect(() => {
    fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/health`)
      .then((response) => setServer(response.ok ? "online" : "offline"))
      .catch(() => setServer("offline"));
    accessToken().catch(console.error); // sign in early
  }, []);

  useEffect(() => {
    if (follow.current) log.current?.scrollTo({ top: log.current.scrollHeight });
  }, [messages, busy]);

  // keep the page above the keyboard, since iphones do not shrink it
  useEffect(() => {
    const view = window.visualViewport;

    if (!view) return;

    const fit = () => {
      if (!page.current || view.scale > 1.01) return; // pinch zoom

      page.current.style.height = `${view.height}px`;
      page.current.style.top = `${view.offsetTop}px`;

      if (follow.current && !empty) log.current?.scrollTo({ top: log.current.scrollHeight });
    };
    fit();
    view.addEventListener("resize", fit);
    view.addEventListener("scroll", fit);

    return () => {
      view.removeEventListener("resize", fit);
      view.removeEventListener("scroll", fit);
    };
  }, [empty]);

  useEffect(() => {
    if (!box.current) return;

    box.current.style.height = "auto";
    box.current.style.height = `${Math.min(box.current.scrollHeight, 160)}px`;
  }, [input]);

  async function run(history: Message[], countIt: boolean) {
    const controller = new AbortController();
    request.current = controller;
    follow.current = true;

    if (countIt) writeQuestionsUsed(readQuestionsUsed() + 1);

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
      const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({
          messages: history
            .filter((m) => m.content)
            .slice(-6) // saves tokens
            .map((m) => ({ role: m.role, content: m.content.slice(0, MAX_CHARS) }))
        }),
        signal: controller.signal
      });
      const questionsLeft = response.headers.get("X-Questions-Left"); // the real count

      if (questionsLeft !== null) writeQuestionsUsed(QUESTIONS_PER_USER - Number(questionsLeft));

      if (response.status === 429 || response.status === 401)
        problem = (await response.json()).detail;

      // a stopped modal app
      if (response.status === 404 || response.status >= 502) throw new TypeError("API is offline");

      if (!response.ok || !response.body) throw new Error(`API returned ${response.status}`);

      setServer("online");
      const reader = response.body.getReader();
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

        // fetch throws TypeError when the api is unreachable
        if (e instanceof TypeError && !reply && !problem) {
          problem = "The assistant is offline right now. Try again later.";
          setServer("offline");
        }

        // a failed question is free
        if (countIt && !reply) writeQuestionsUsed(readQuestionsUsed() - 1);
      }
    }

    if (request.current !== controller) return; // "New chat" was pressed

    show();
    setBusy(false);
    box.current?.focus({ preventScroll: true });
  }

  function send(text: string) {
    const content = text.trim();

    if (!content || busy || readQuestionsUsed() >= QUESTIONS_PER_USER) return;

    setInput("");
    run([...messages, { role: "user", content }], true);
  }

  function retry() {
    if (busy || locked) return;

    // only count it if the first try was free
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
      ref={page}
      className={
        `cb ${locked ? "cb-locked" : ""} ${questionsLeft === 1 ? "cb-low" : ""} ` +
        `${server === "offline" ? "cb-down" : ""}`
      }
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
          className={
            `cb-quota ${questionsLeft === 1 ? "low" : ""} ` +
            `${questionsLeft === 0 ? "out" : ""}`
          }
          title="Questions left today"
        >
          <span className="pips">
            {Array.from({ length: QUESTIONS_PER_USER }, (_, i) => (
              <i key={i} className={i < questionsLeft ? "on" : ""} />
            ))}
          </span>
          {questionsLeft} left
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
          const element = e.currentTarget;
          follow.current = element.scrollHeight - element.scrollTop - element.clientHeight < 140;
        }}
      >
        {empty && (
          <div className="cb-hero">
            <div className="cb-avatar" />
            <h2>Got any NBA questions?</h2>
            <p>
              {locked
                ? "Daily limit reached. Back online tomorrow."
                : "Team questions only: predictions, matchups, stats, and news. " +
                  "Questions about players are not currently covered."}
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
                      <Markdown
                        remarkPlugins={[remarkGfm]}
                        // no images: a reply could use one to send data to another site
                        disallowedElements={["img"]}
                        components={{
                          // a new tab, so the chat is kept
                          a: ({ href, children }) => (
                            <a href={href} target="_blank" rel="noopener noreferrer">
                              {children}
                            </a>
                          )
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
              You used all {QUESTIONS_PER_USER} questions today. Back online tomorrow.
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
            : questionsLeft === 1
              ? "Last question for today"
              : "Enter to send / Shift + Enter for a new line"}
        </div>
      </div>
    </main>
  );
}