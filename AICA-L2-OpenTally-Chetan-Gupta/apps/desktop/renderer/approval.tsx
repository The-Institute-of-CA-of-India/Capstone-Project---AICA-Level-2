/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/** AI write approval dialog. Focus Reject par rehta hai: Enter ya Esc se kabhi approve nahi hota. */
import { useEffect, useState } from "react";
import type { ApprovalPrompt } from "../src/ipc.js";

export function ApprovalDialog(): React.JSX.Element | null {
  const [queue, setQueue] = useState<ApprovalPrompt[]>([]);
  const current = queue[0];

  useEffect(
    () => window.opentally.agent.onApproval((prompt) => setQueue((waiting) => [...waiting, prompt])),
    [],
  );

  const answer = (approved: boolean): void => {
    if (current === undefined) return;
    setQueue((waiting) => waiting.slice(1));
    void window.opentally.agent.respondApproval(current.id, approved);
  };

  // Capture phase: dialog khula ho to shell shortcuts tak koi key nahi pahunchti.
  useEffect(() => {
    if (current === undefined) return;
    const onKey = (event: KeyboardEvent): void => {
      event.stopImmediatePropagation();
      if (event.key === "Escape") {
        event.preventDefault();
        answer(false);
      }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  });

  if (current === undefined) return null;
  return (
    <div className="approval-layer">
      <div className="approval" role="alertdialog" aria-modal="true" aria-labelledby="approval-title">
        <div className="approval-head">AI wants to change your books</div>
        <div className="approval-body">
          <h2 id="approval-title">{current.title}</h2>
          <p className="help-note">Company: {current.company}</p>
          <ul>
            {current.lines.map((line, index) => (
              <li key={index}>{line}</li>
            ))}
          </ul>
          <details>
            <summary>Exact request ({current.action})</summary>
            <pre>{current.raw}</pre>
          </details>
          <div className="form-actions">
            <button key={current.id} type="button" className="button approval-reject" autoFocus onClick={() => answer(false)}>
              Reject (Esc)
            </button>
            <button type="button" className="button primary approval-accept" onClick={() => answer(true)}>
              Approve change
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
