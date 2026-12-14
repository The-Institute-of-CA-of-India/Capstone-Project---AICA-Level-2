/**
 * How a reminder leaves the app. Screens only use this interface, so the
 * WhatsApp Business Cloud API can be added here without changing them.
 */
export type OutboundMessage = {
  /** 91 followed by ten digits. */
  phone: string;
  text: string;
  /** For channels that need a pre-approved template instead of free text. */
  templateKey: string;
  values: Record<string, string>;
};

export interface ReminderChannel {
  id: string;
  /** A link the user taps, for channels where a person presses Send. */
  link?(message: OutboundMessage): string;
  /** Server-side sending, for channels that send by themselves. */
  send?(message: OutboundMessage): Promise<void>;
}

export const whatsappLink: ReminderChannel = {
  id: "wa_link",
  link: ({ phone, text }) => `https://wa.me/${phone}?text=${encodeURIComponent(text)}`,
};

export const activeChannel: ReminderChannel = whatsappLink;
