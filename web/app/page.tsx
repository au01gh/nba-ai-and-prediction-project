"use client";

import { useState } from "react";

type Message = { role: "user" | "assistant"; text: string };

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");

  function send() {
    const text = input.trim();
    if (!text) return;
    // shortcut: fake reply, replace with the API call in Step 2
    setMessages([
      ...messages,
      { role: "user", text },
      { role: "assistant", text: `echo: ${text}` },
    ]);
    setInput("");
  }

  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-4 p-4">
      <h1 className="text-xl font-semibold">NBA AI</h1>
      <ul aria-live="polite" className="flex flex-1 flex-col gap-3">
        {messages.map((m, i) => (
          <li
            key={i}
            className={`max-w-[80%] whitespace-pre-wrap break-words rounded-lg px-3 py-2 ${
              m.role === "user"
                ? "self-end bg-foreground text-background"
                : "self-start border border-foreground/20"
            }`}
          >
            <span className="sr-only">
              {m.role === "user" ? "You: " : "Assistant: "}
            </span>
            {m.text}
          </li>
        ))}
      </ul>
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
          value={input}
          onChange={(e) => setInput(e.target.value)}
        />
        <button className="rounded-lg bg-foreground px-4 py-2 text-background">
          Send
        </button>
      </form>
    </main>
  );
}
