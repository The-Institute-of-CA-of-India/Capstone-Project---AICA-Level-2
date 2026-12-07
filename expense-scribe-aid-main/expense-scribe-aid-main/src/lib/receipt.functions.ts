import { createServerFn } from "@tanstack/react-start";
import { z } from "zod";
import { requireSupabaseAuth } from "@/integrations/supabase/auth-middleware";

const inputSchema = z.object({
  imageBase64: z.string().min(32).max(12_000_000),
  mimeType: z.string().min(3).max(64),
});

export type ExtractedReceipt = {
  vendor: string;
  expense_date: string | null;
  amount: number;
  currency: string;
  category: string;
  bill_number: string | null;
  payment_method: string | null;
  city: string | null;
  country: string | null;
  address: string | null;
  raw_text: string;
};

export const extractReceipt = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((data: unknown) => inputSchema.parse(data))
  .handler(async ({ data }): Promise<ExtractedReceipt> => {
    const apiKey = process.env["LOVABLE_API_KEY"];
    if (!apiKey) throw new Error("AI service is not configured");

    const res = await fetch("https://ai.gateway.lovable.dev/v1/chat/completions", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${apiKey}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        model: "google/gemini-2.5-flash",
        messages: [
          {
            role: "system",
            content:
              "You read travel expense receipts, bills and payment screenshots in ANY language or script. Return only structured data via the provided tool. Every text value you return MUST be written in English: translate or transliterate vendor names, addresses, city, country, category, payment method and the raw text from the original language into English (for proper nouns use the common English spelling / romanisation). Never return non-English text. Amount must be the final total paid, in Western Arabic numerals. Dates must be ISO yyyy-mm-dd. Category must be one of: Lodging, Meals, Transit, Airfare, Fuel, Communication, Misc. Also read the vendor's address, city and country from the bill when printed. The city field must be the actual city or town (e.g. Bangalore), never a locality, area, neighbourhood, tech park or district such as Electronic City, Whitefield or Andheri — put those in the address instead.",
          },
          {
            role: "user",
            content: [
              { type: "text", text: "Extract the expense details from this receipt image and return every field translated into English." },

              { type: "image_url", image_url: { url: `data:${data.mimeType};base64,${data.imageBase64}` } },
            ],
          },
        ],
        tools: [
          {
            type: "function",
            function: {
              name: "record_expense",
              description: "Record the extracted expense fields",
              parameters: {
                type: "object",
                properties: {
                  vendor: { type: "string" },
                  expense_date: { type: "string", description: "yyyy-mm-dd or empty" },
                  amount: { type: "number" },
                  currency: { type: "string", description: "ISO code, e.g. INR, USD" },
                  category: { type: "string" },
                  bill_number: { type: "string" },
                  payment_method: { type: "string" },
                  city: { type: "string", description: "City or town of the vendor (not an area/locality within the city)" },
                  country: { type: "string", description: "Country printed on the bill" },
                  address: { type: "string", description: "Full vendor address printed on the bill" },
                  raw_text: { type: "string", description: "All legible text on the bill, translated into English" },
                },
                required: ["vendor", "amount", "currency", "category"],
                additionalProperties: false,
              },
            },
          },
        ],
        tool_choice: { type: "function", function: { name: "record_expense" } },
      }),
    });

    if (res.status === 429) throw new Error("Too many scans right now — retry in a moment.");
    if (res.status === 402) throw new Error("AI credits exhausted. Top up in Settings to keep scanning.");
    if (!res.ok) throw new Error(`Receipt scan failed (${res.status})`);

    const json = (await res.json()) as {
      choices?: Array<{ message?: { tool_calls?: Array<{ function?: { arguments?: string } }> } }>;
    };
    const args = json.choices?.[0]?.message?.tool_calls?.[0]?.function?.arguments;
    if (!args) throw new Error("Could not read this receipt. Try a clearer image.");

    const parsed = JSON.parse(args) as Record<string, unknown>;
    const dateRaw = typeof parsed["expense_date"] === "string" ? (parsed["expense_date"] as string) : "";

    return {
      vendor: (parsed["vendor"] as string) || "Unknown vendor",
      expense_date: /^\d{4}-\d{2}-\d{2}$/.test(dateRaw) ? dateRaw : null,
      amount: Number(parsed["amount"]) || 0,
      currency: ((parsed["currency"] as string) || "INR").toUpperCase().slice(0, 4),
      category: (parsed["category"] as string) || "Misc",
      bill_number: (parsed["bill_number"] as string) || null,
      payment_method: (parsed["payment_method"] as string) || null,
      city: (parsed["city"] as string) || null,
      country: (parsed["country"] as string) || null,
      address: (parsed["address"] as string) || null,
      raw_text: (parsed["raw_text"] as string) || "",
    };
  });
