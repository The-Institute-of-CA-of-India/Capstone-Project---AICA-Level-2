import { defineTool } from "@lovable.dev/mcp-js";
import { FOOTER_PRESETS } from "@/lib/letterhead/presets";

export default defineTool({
  name: "list_footer_presets",
  title: "List footer presets",
  description:
    "List the built-in letterhead footer presets (id, name, description) available in the designer.",
  inputSchema: {},
  annotations: { readOnlyHint: true, idempotentHint: true, openWorldHint: false },
  handler: () => {
    const items = FOOTER_PRESETS.map((p) => ({
      id: p.id,
      name: p.name,
      description: p.description,
    }));
    return {
      content: [{ type: "text", text: JSON.stringify(items, null, 2) }],
      structuredContent: { presets: items },
    };
  },
});
