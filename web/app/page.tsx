"use client";

import { useState } from "react";
import Markdown from "react-markdown";

type Message = { role: "user" | "assistant"; content: string };

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function send() {
    const content = input.trim();
    if (!content || busy) return;
    const history: Message[] = [...messages, { role: "user", content }];
    setMessages(history);
    setInput("");
    setError("");
    setBusy(true);
    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages: history.slice(-20) }),
      });
      if (!res.ok || !res.body) throw new Error(`API returned ${res.status}`);
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let reply = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        reply += decoder.decode(value, { stream: true });
        setMessages([...history, { role: "assistant", content: reply }]);
      }
      if (!reply) throw new Error("Empty reply");
    } catch (e) {
      console.error(e);
      setError("Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-4 p-4">
      <h1 className="text-xl font-semibold">NBA AI</h1>
      <ul aria-live="polite" aria-busy={busy} className="flex flex-1 flex-col gap-3">
        {messages.map((m, i) => (
          <li
            key={i}
            className={`max-w-[80%] break-words rounded-lg px-3 py-2 ${
              m.role === "user"
                ? "self-end whitespace-pre-wrap bg-foreground text-background"
                : "self-start space-y-3 border border-foreground/20 [&_a]:underline [&_ol]:list-decimal [&_ol]:pl-5 [&_ul]:list-disc [&_ul]:pl-5"
            }`}
          >
            <span className="sr-only">
              {m.role === "user" ? "You: " : "Assistant: "}
            </span>
            {m.role === "user" ? (
              m.content
            ) : (
              // No images: a reply could use one to send data to another site.
              <Markdown disallowedElements={["img"]}>{m.content}</Markdown>
            )}
          </li>
        ))}
      </ul>
      {busy && messages.at(-1)?.role === "user" && <p role="status">Thinking...</p>}
      {error && <p role="alert">{error}</p>}
      <form
        className="sticky bottom-0 flex gap-2 bg-background py-4"
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
      >
        <input
          aria-label="Message"
          className="min-w-0 flex-1 rounded-lg border border-foreground/50 px-3 py-2"
          placeholder="Ask about an NBA team"
          maxLength={20000}
          value={input}
          onChange={(e) => setInput(e.target.value)}
        />
        <button
          disabled={busy}
          className="rounded-lg bg-foreground px-4 py-2 text-background disabled:opacity-50"
        >
          Send
        </button>
      </form>
    </main>
  );
}
