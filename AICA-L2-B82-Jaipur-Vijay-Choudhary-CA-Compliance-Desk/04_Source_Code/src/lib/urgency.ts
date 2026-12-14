import { daysBetween, type IsoDate } from "./dates";

export type Tone = "red" | "orange" | "yellow" | "green" | "grey";

/** Overdue is worked out here, never stored. The label always accompanies the colour. */
export function urgency(due: IsoDate, today: IsoDate): { tone: Tone; label: string } {
  const days = daysBetween(today, due);
  if (days < 0) return { tone: "red", label: `Overdue by ${-days} day${days === -1 ? "" : "s"}` };
  if (days === 0) return { tone: "red", label: "Due today" };
  if (days === 1) return { tone: "orange", label: "Due tomorrow" };
  if (days === 2) return { tone: "yellow", label: "Due in 2 days" };
  return { tone: "grey", label: `Due in ${days} days` };
}
