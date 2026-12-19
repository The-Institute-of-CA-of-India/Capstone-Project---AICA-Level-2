import { useEffect, useState } from "react";
import { Modal } from "./ct/modal";
import { Button } from "./ct/button";
import { setWalkthroughSeen, walkthroughSeen } from "@/lib/storage";

export function WalkthroughModal() {
  const [open, setOpen] = useState(false);
  useEffect(() => { if (!walkthroughSeen()) setOpen(true); }, []);
  const close = () => { setWalkthroughSeen(); setOpen(false); };
  return (
    <Modal open={open} onClose={close} title="Welcome to IndianExpert.com — quick tour">
      <ol className="list-decimal space-y-2 pl-5 text-sm">
        <li>Use <b>Quick demo login → Demo Client</b> (₹500 demo wallet, Raipur, Hindi).</li>
        <li>On <b>Home</b>, pick a field (CA, Lawyer, Architect, Engineer, SEBI RIA, Doctor, Agri…) and tap <b>Chat</b> or <b>Call</b> on any expert.</li>
        <li>Optionally answer the free <b>AI intake brief</b>, then start. Billing is <b>per started minute</b> (3 min 20 s = 4 min) — never per second.</li>
        <li>Chat with the expert (replies are AI-simulated in this prototype) or try the call screen. End to get the receipt, transcript and AI summary, then rate the expert.</li>
        <li>Not sure whom to ask? Use <b>AI Match</b>. Experts can log in as <b>Demo Expert</b> to see the Dashboard and Post Studio.</li>
      </ol>
      <p className="mt-3 text-xs text-slate-500">Prototype only: demo money, fictional experts, no real calls. AI falls back to “Demo AI” when no API keys are configured.</p>
      <div className="mt-4 flex justify-end"><Button variant="accent" onClick={close}>Let's start</Button></div>
    </Modal>
  );
}
