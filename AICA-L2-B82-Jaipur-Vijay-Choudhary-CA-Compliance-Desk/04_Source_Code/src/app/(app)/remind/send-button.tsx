"use client";

import { useState, useTransition } from "react";
import { sendReminder } from "./actions";

/** A link for channels where the person presses Send; a button otherwise. */
export function SendButton({ id, text, href }: { id: string; text: string; href: string | null }) {
  const [error, setError] = useState<string>();
  const [pending, startTransition] = useTransition();
  const record = () =>
    startTransition(async () => {
      setError((await sendReminder(id, text)).error);
    });

  return (
    <>
      {href ? (
        <a href={href} target="_blank" rel="noreferrer" onClick={record} className="btn btn-primary w-full">
          Send on WhatsApp
        </a>
      ) : (
        <button type="button" onClick={record} disabled={pending} className="btn btn-primary w-full">
          {pending ? "Sending…" : "Send"}
        </button>
      )}
      {error && (
        <p role="alert" className="rounded-lg border border-red-300 bg-red-50 p-3 text-red-800">
          {error}
        </p>
      )}
    </>
  );
}
