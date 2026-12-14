"use client";

import { useEffect, useState, useTransition } from "react";
import type { Secret } from "@/lib/vault/crypto";
import { revealLogin } from "./vault-actions";

const HIDE_AFTER_MS = 60_000;

/** Masked until the owner re-enters their password; hides itself again. */
export function Reveal({ id }: { id: string }) {
  const [secret, setSecret] = useState<Secret>();
  const [error, setError] = useState<string>();
  const [pending, startTransition] = useTransition();

  useEffect(() => {
    if (!secret) return;
    const hide = () => setSecret(undefined);
    const onHidden = () => document.hidden && hide();
    const timer = setTimeout(hide, HIDE_AFTER_MS);
    document.addEventListener("visibilitychange", onHidden);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onHidden);
    };
  }, [secret]);

  if (secret) {
    return (
      <div className="space-y-2">
        {(["username", "password"] as const).map((field) => (
          <div key={field} className="flex items-center justify-between gap-2">
            <span className="min-w-0">
              <span className="block text-sm text-slate-500 capitalize">{field}</span>
              <span className="font-mono break-all">{secret[field]}</span>
            </span>
            <button type="button" className="btn btn-secondary" onClick={() => navigator.clipboard.writeText(secret[field])}>
              Copy
            </button>
          </div>
        ))}
        <button type="button" className="btn btn-secondary w-full" onClick={() => setSecret(undefined)}>
          Hide now
        </button>
        <p className="text-sm text-slate-500">Hides itself after 60 seconds or when you leave the app.</p>
      </div>
    );
  }

  return (
    <div>
      <p className="font-mono text-slate-500" aria-label="Username and password are hidden">
        •••••••• / ••••••••
      </p>
      <details>
        <summary className="btn btn-secondary mt-2 w-full cursor-pointer list-none">Reveal</summary>
        <form
          className="mt-2 space-y-2"
          onSubmit={(event) => {
            event.preventDefault();
            const form = event.currentTarget;
            const data = new FormData(form);
            startTransition(async () => {
              const result = await revealLogin({}, data);
              setError(result.error);
              setSecret(result.secret);
              form.reset();
            });
          }}
        >
          <input type="hidden" name="id" value={id} />
          <label className="block">
            <span className="mb-1 block text-sm font-medium text-slate-700">Your app password</span>
            <input className="field" type="password" name="password" autoComplete="current-password" required />
          </label>
          {error && (
            <p role="alert" className="rounded-lg border border-red-300 bg-red-50 p-3 text-red-800">
              {error}
            </p>
          )}
          <button className="btn btn-primary w-full" disabled={pending}>
            {pending ? "Checking…" : "Show login"}
          </button>
        </form>
      </details>
    </div>
  );
}
