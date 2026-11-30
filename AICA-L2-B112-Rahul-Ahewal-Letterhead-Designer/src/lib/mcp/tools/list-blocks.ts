import { defineTool } from "@lovable.dev/mcp-js";
import { z } from "zod";
import {
  CUSTOMIZE_ITEMS,
  CUSTOMIZE_CATEGORIES,
  type CustomizeCategory,
} from "@/lib/letterhead/customize";

const categoryIds = CUSTOMIZE_CATEGORIES.map((c) => c.id) as [
  CustomizeCategory,
  ...CustomizeCategory[],
];

export default defineTool({
  name: "list_blocks",
  title: "List professional blocks",
  description:
    "List professional letterhead blocks (Commercial, Compliance, Legal, Closing, Signature, Decorative) available for insertion. Optionally filter by category.",
  inputSchema: {
    category: z
      .enum(categoryIds)
      .optional()
      .describe("Filter by a single category id."),
  },
  annotations: { readOnlyHint: true, idempotentHint: true, openWorldHint: false },
  handler: ({ category }) => {
    const items = CUSTOMIZE_ITEMS.filter(
      (item) => !category || item.category === category,
    ).map((item) => ({ id: item.id, name: item.name, category: item.category }));
    return {
      content: [{ type: "text", text: JSON.stringify(items, null, 2) }],
      structuredContent: { blocks: items },
    };
  },
});
