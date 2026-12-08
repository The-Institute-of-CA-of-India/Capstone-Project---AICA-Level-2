import { defineTool } from "@lovable.dev/mcp-js";
import { z } from "zod";
import { CUSTOMIZE_ITEMS } from "@/lib/letterhead/customize";

export default defineTool({
  name: "get_block_html",
  title: "Get block HTML",
  description:
    "Return the HTML snippet for a professional letterhead block by its id (as returned by list_blocks). Useful for previewing or reusing the block's markup.",
  inputSchema: {
    id: z.string().min(1).describe("The block id, e.g. 'pb-fees'."),
    contentWidthMm: z
      .number()
      .positive()
      .optional()
      .describe("Content width in millimetres (default 170)."),
  },
  annotations: { readOnlyHint: true, idempotentHint: true, openWorldHint: false },
  handler: ({ id, contentWidthMm }) => {
    const item = CUSTOMIZE_ITEMS.find((b) => b.id === id);
    if (!item) {
      return {
        content: [{ type: "text", text: `No block found with id "${id}".` }],
        isError: true,
      };
    }
    if (!item.buildBodyHtml) {
      return {
        content: [
          {
            type: "text",
            text: `Block "${id}" has no body HTML representation (header/footer-only decoration).`,
          },
        ],
        isError: true,
      };
    }
    const html = item.buildBodyHtml(contentWidthMm ?? 170);
    return {
      content: [{ type: "text", text: html }],
      structuredContent: {
        id: item.id,
        name: item.name,
        category: item.category,
        editable: item.editable ?? false,
        html,
      },
    };
  },
});
