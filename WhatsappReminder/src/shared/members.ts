import type { RecipientMember } from "./types";

/** @fileoverview Members ki pehchaan aur group ke badlaav. Pure functions. */

/** Aapke badlaav (saved vs snapshot) aur group ke badlaav (current vs snapshot) alag-alag. */
export function groupChanges(saved: RecipientMember[], snapshot: RecipientMember[], current: RecipientMember[]) {
  const minus = (a: RecipientMember[], b: RecipientMember[]) => {
    const keys = new Set(b.map(normalizeMemberKey));
    return a.filter((m) => !keys.has(normalizeMemberKey(m)));
  };
  return {
    addedByYou: minus(saved, snapshot),
    removedByYou: minus(snapshot, saved),
    joinedGroup: minus(current, snapshot),
    leftGroup: minus(snapshot, current),
  };
}

export function normalizeMemberKey(member: RecipientMember): string {
  // Phone digits milne par usko primary key banate hain, warna normalized naam
  if (member.phone) {
    const digits = member.phone.replace(/\D/g, "");
    if (digits.length >= 7) {
      return `p:${digits.slice(-10)}`;
    }
  }
  return `n:${member.name.normalize("NFKC").toLowerCase().replace(/\s+/g, " ").trim()}`;
}
