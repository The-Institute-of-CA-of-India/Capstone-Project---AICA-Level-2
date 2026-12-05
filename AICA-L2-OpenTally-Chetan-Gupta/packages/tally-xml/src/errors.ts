/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Tally XML ke typed errors. Imported file untrusted hai, isliye har rejection ka stable code aur
 * offset hota hai — UI/CLI message text par nahi, code par switch karti hai.
 */
export class TallyXmlError extends Error {
  readonly code: string;
  /** Decoded string me character offset; file/encoding errors par null. */
  readonly position: number | null;

  constructor(code: string, message: string, position: number | null = null) {
    super(position === null ? message : `${message} (offset ${position})`);
    this.name = "TallyXmlError";
    this.code = code;
    this.position = position;
  }
}
