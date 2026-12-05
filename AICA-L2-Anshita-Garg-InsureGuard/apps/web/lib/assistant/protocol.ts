/**
 * What the browser sends to /api/assistant and the events streamed back, one
 * JSON object per line (NDJSON). Shared by the route and the chat UI.
 */

export type ChatTurn = { role: "user" | "assistant"; content: string };

export type ToolEvent = {
  type: "tool";
  id: string;
  name: string;
  input: unknown;
  ok: boolean;
  /** The tool's JSON result, or an error message when ok is false. */
  result: unknown;
  ms: number;
};

export type StreamEvent =
  | { type: "text"; delta: string }
  | { type: "status"; message: string }
  | ToolEvent
  | { type: "done"; asOf: string; model: string; usage: { input_tokens: number; output_tokens: number } }
  | { type: "error"; message: string };

export const MAX_TURNS = 40;
export const MAX_MESSAGE_CHARS = 4000;

export const STARTER_QUESTIONS = [
  "Which policies expire in the next 90 days, and how far along is each renewal?",
  "Which policy classes have had the highest rate increase over the last 3 years?",
  "What are our largest open claims?",
  "Which claims were intimated late, and how late?",
] as const;
