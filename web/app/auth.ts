// invisible sign-in with a Turnstile bot check and a Supabase anonymous account
import { createClient } from "@supabase/supabase-js";

declare global {
  interface Window {
    turnstile?: {
      render: (
        el: HTMLElement,
        options: {
          sitekey: string;
          appearance: "interaction-only";
          callback: (token: string) => void;
          "error-callback": () => void;
        },
      ) => string;
      remove: (id: string) => void;
    };
  }
}

const supabase = createClient(
  process.env.NEXT_PUBLIC_SUPABASE_URL!,
  process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!,
);

let signingIn: Promise<string> | null = null;

/** The visitor's access token, signing them in first if needed. supabase refreshes it. */
export async function accessToken(): Promise<string> {
  const { data } = await supabase.auth.getSession();
  if (data.session) return data.session.access_token;
  signingIn ??= signIn().finally(() => (signingIn = null));
  return signingIn;
}

async function signIn() {
  const captchaToken = await botCheck();
  const { data, error } = await supabase.auth.signInAnonymously({ options: { captchaToken } });
  if (error || !data.session) throw error ?? new Error("No session");
  return data.session.access_token;
}

async function botCheck(): Promise<string> {
  if (!window.turnstile) {
    await new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
      script.onload = resolve;
      script.onerror = reject;
      document.head.appendChild(script);
    });
  }
  return new Promise((resolve, reject) => {
    const box = document.createElement("div");
    // keep the bot check in view when it shows a checkbox
    box.style.cssText =
      "position:fixed;left:50%;bottom:110px;transform:translateX(-50%);z-index:50";
    document.body.appendChild(box);
    const done = () => {
      window.turnstile!.remove(id);
      box.remove();
    };
    const id = window.turnstile!.render(box, {
      sitekey: process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY!,
      appearance: "interaction-only", // hidden unless a click is needed
      callback: (token) => {
        done();
        resolve(token);
      },
      "error-callback": () => {
        done();
        reject(new Error("Bot check failed"));
      },
    });
  });
}