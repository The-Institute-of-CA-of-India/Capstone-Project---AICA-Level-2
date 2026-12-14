/** Used only by the separate vault import. Values returned here must never be printed. */
import { column, isSecretHeading, type Mapping, normalise, type Sheet, type Tab } from "./sheet";

const PORTAL: Partial<Record<Tab, string>> = {
  GST: "GST portal",
  TDS: "TRACES",
  PF: "EPFO",
  ESI: "ESIC",
  ROC: "MCA",
};

const isPassword = (h: string) => /pass|pwd|mpin|apikey/.test(normalise(h));

/** Pairs each password column with the nearest username column before it. */
export function credentialColumns(sheet: Sheet): { user: number | null; password: number; label: string }[] {
  const used = new Set<number>();
  return sheet.headings.flatMap((heading, password) => {
    if (!isSecretHeading(heading) || !isPassword(heading)) return [];
    let user: number | null = null;
    for (let i = password - 1; i >= 0; i--) {
      const candidate = sheet.headings[i];
      if (!used.has(i) && isSecretHeading(candidate) && !isPassword(candidate)) {
        user = i;
        used.add(i);
        break;
      }
    }
    // Headings such as "Director id" or "E-filling" are the username too.
    const before = password - 1;
    const id = sheet.headings[before]?.trim() ?? "";
    if (user === null && !used.has(before) && /(id|efil+ing)$/.test(normalise(id))) {
      used.add(before);
      const label = /efil/.test(normalise(id)) ? "Income tax e-filing" : `${PORTAL[sheet.tab] ?? sheet.tab} - ${id}`;
      return [{ user: before, password, label }];
    }
    // "API Password" -> "API"; a bare "Password" takes the tab's portal name.
    const prefix = heading.replace(/pass(word)?|pwd/i, "").replace(/[^\p{L}\p{N} ]/gu, " ").trim();
    const own = prefix && normalise(prefix) !== normalise(sheet.tab) ? prefix : "";
    return [{ user, password, label: own || PORTAL[sheet.tab] || `${sheet.tab} login` }];
  });
}

export function readCredentials(sheet: Sheet, mapping: Mapping = {}) {
  const firm = column(sheet, "firm", mapping);
  const pairs = credentialColumns(sheet);
  if (firm < 0 || !pairs.length) return [];
  return sheet.rows.flatMap(({ line, cells }) =>
    pairs.flatMap(({ user, password, label }) => {
      const name = cells[firm] ?? "";
      const secret = { username: user === null ? "" : (cells[user] ?? ""), password: cells[password] ?? "" };
      return name && (secret.username || secret.password) ? [{ line, firm: name, label, secret }] : [];
    }),
  );
}
