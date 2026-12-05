/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/** CLI entry point: sirf exit code set karta hai, saara logic preview.ts ke main() me hai. */
import { main } from "./preview.js";

process.exitCode = main(process.argv);
