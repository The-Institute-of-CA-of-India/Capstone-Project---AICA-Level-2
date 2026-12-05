/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Public surface of @opentally/tally-xml. Read-only: koi store write yahan se nahi hota.
 */
export { TallyXmlError } from "./errors.js";
export {
  DEFAULT_XML_LIMITS,
  parseTallyXml,
  readTallyExportFile,
  type TallyFile,
  type XmlDocument,
  type XmlElement,
  type XmlLimits,
} from "./parser.js";
export {
  previewTallyExport,
  previewTallyExportFile,
  type TallyCounts,
  type TallyEntryPreview,
  type TallyImportSummary,
  type TallyIssue,
  type TallyMasterPreview,
  type TallyVoucherPreview,
} from "./tally.js";
