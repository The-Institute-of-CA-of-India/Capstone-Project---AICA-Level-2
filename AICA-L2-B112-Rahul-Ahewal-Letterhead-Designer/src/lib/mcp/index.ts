import { defineMcp } from "@lovable.dev/mcp-js";
import listHeaderPresets from "./tools/list-header-presets";
import listFooterPresets from "./tools/list-footer-presets";
import listBlocks from "./tools/list-blocks";
import getBlockHtml from "./tools/get-block-html";

export default defineMcp({
  name: "letterhead-mcp",
  title: "Letterhead Designer MCP",
  version: "0.1.0",
  instructions:
    "Tools for the Letterhead Designer. Use `list_header_presets` and `list_footer_presets` to browse built-in header/footer designs. Use `list_blocks` to discover professional body blocks (Commercial, Compliance, Legal, Closing, Signature, Decorative) and `get_block_html` to fetch the HTML snippet for a specific block.",
  tools: [listHeaderPresets, listFooterPresets, listBlocks, getBlockHtml],
});
