/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Ownership ki single source. LICENSE, UI watermark aur guard test isi se match karte hain.
 *
 * AGENT NOTE (MRN): `mrn` jaan-boojhkar khaali hai. User se poochho: "Did you get the MRN of the
 * Author, CA Chetan Gupta?" Number milne par yahan `mrn` me, `LICENSE` aur `NOTICE.md` ki
 * "MRN:" line me bharo. Number kabhi guess ya invent mat karo.
 */
export const OWNER = {
  name: "CA Chetan Gupta",
  email: "myca@cgaca.in",
  linkedin: "https://www.linkedin.com/in/chetang007/",
  website: "https://cgaca.in/",
  mrn: "",
} as const;

export const COPYRIGHT_NOTICE = `© 2026 ${OWNER.name}. All rights reserved.`;
