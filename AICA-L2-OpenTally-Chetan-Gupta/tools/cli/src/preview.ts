/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * CLI dry run: kisi bhi Tally XML export ko padhkar summary print karta hai — koi store write nahi.
 * Read-only hai (DEC-010): sirf parse + preview. Usage:
 *   npm run tally:preview -- [--json] <file-or-directory> [more paths...]
 * Ek file par output purana hi rehta hai (text ya `{file, ...summary}` JSON). Ek se zyada file ya
 * directory par batch output aata hai: per-file summaries, totals, errors aur cross-file duplicates.
 * Tally export voucher type ke hisaab se alag files me aata hai, isliye ek saath dekhna aam hai.
 */
import { readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { formatIndian } from "@opentally/core";
import {
  previewTallyExportFile,
  TallyXmlError,
  type TallyCounts,
  type TallyImportSummary,
  type TallyIssue,
  type TallyVoucherPreview,
} from "@opentally/tally-xml";

const USAGE =
  "usage: npm run tally:preview -- [--json] <file-or-directory> [more paths...]\nOpenTally © 2026 CA Chetan Gupta. All rights reserved.";

/** Console ko inject karte hain taaki main() bina process ko chhue test ho sake. */
export interface PreviewStreams {
  out(text: string): void;
  err(text: string): void;
}

export interface FilePreview {
  file: string;
  summary: TallyImportSummary;
}

export interface PreviewError {
  file: string;
  code: string;
  message: string;
}

export interface DuplicateOccurrence {
  file: string;
  number: string;
  date: string;
  type: string;
  amount: number;
}

export interface DuplicateGroup {
  key: string;
  occurrences: DuplicateOccurrence[];
}

export interface BatchPreview {
  files: FilePreview[];
  errors: PreviewError[];
  totals: {
    files: number;
    vouchers: TallyCounts;
    ledgers: TallyCounts;
    groups: TallyCounts;
    stockItems: TallyCounts;
  };
  /** Same voucher (type+number+date) do ya zyada files me. */
  duplicates: DuplicateGroup[];
}

const CONSOLE_STREAMS: PreviewStreams = {
  out: (text) => console.log(text),
  err: (text) => console.error(text),
};

export function main(argv: string[], streams: PreviewStreams = CONSOLE_STREAMS): number {
  const args = argv.slice(2);
  const json = args.includes("--json");
  const unknownFlags = args.filter((arg) => arg.startsWith("-") && arg !== "--json");
  const inputs = args.filter((arg) => !arg.startsWith("-"));

  if (unknownFlags.length > 0 || inputs.length === 0) {
    streams.err(USAGE);
    return 1;
  }

  let paths: string[];
  try {
    paths = expandInputs(inputs);
  } catch (error) {
    if (!(error instanceof TallyXmlError)) throw error;
    streams.err(`${error.code}: ${error.message}`);
    return 1;
  }

  const files: FilePreview[] = [];
  const errors: PreviewError[] = [];
  for (const path of paths) {
    try {
      files.push({ file: path, summary: previewTallyExportFile(path) });
    } catch (error) {
      if (!(error instanceof TallyXmlError)) throw error;
      errors.push({ file: path, code: error.code, message: error.message });
    }
  }

  // Ek hi file refuse hui to purana behaviour: sirf stderr, stdout khali.
  if (paths.length === 1 && files.length === 0 && errors.length === 1) {
    streams.err(`${errors[0]!.code}: ${errors[0]!.message}`);
    return 1;
  }

  // Ek hi file par purana output: scripts aur docs isi shape par depend karte hain.
  if (paths.length === 1 && files.length === 1 && errors.length === 0) {
    const only = files[0]!;
    streams.out(json ? JSON.stringify({ file: only.file, ...only.summary }, null, 2) : render(only.file, only.summary));
    return 0;
  }

  const batch = summarizeBatch(files, errors);
  streams.out(json ? JSON.stringify(batch, null, 2) : renderBatch(batch));
  return errors.length > 0 ? 1 : 0;
}

/** Har input file ya directory ho sakta hai; directory se sirf top-level *.xml (sorted) liye jate hain. */
export function expandInputs(inputs: string[]): string[] {
  const paths: string[] = [];
  for (const input of inputs) {
    let isDirectory: boolean;
    try {
      const stat = statSync(input);
      isDirectory = stat.isDirectory();
      if (!isDirectory && !stat.isFile()) {
        throw new TallyXmlError("file.not-file", `${input} is neither a file nor a directory`);
      }
    } catch (error) {
      if (error instanceof TallyXmlError) throw error;
      throw new TallyXmlError("file.unreadable", `cannot read ${input}: ${messageOf(error)}`);
    }

    if (!isDirectory) {
      paths.push(input);
      continue;
    }

    let names: string[];
    try {
      names = readdirSync(input)
        .filter((name) => /\.xml$/i.test(name))
        .sort();
    } catch (error) {
      throw new TallyXmlError("file.unreadable", `cannot list ${input}: ${messageOf(error)}`);
    }
    if (names.length === 0) {
      throw new TallyXmlError("file.no-xml", `${input} has no .xml files`);
    }
    paths.push(...names.map((name) => join(input, name)));
  }
  return paths;
}

/** Batch totals + cross-file duplicates. Rejected vouchers duplicate count me nahi aate. */
export function summarizeBatch(files: FilePreview[], errors: PreviewError[]): BatchPreview {
  const totals = {
    files: files.length,
    vouchers: emptyCounts(),
    ledgers: emptyCounts(),
    groups: emptyCounts(),
    stockItems: emptyCounts(),
  };

  for (const { summary } of files) {
    addCounts(totals.vouchers, summary.counts.vouchers);
    addCounts(totals.ledgers, summary.counts.ledgers);
    addCounts(totals.groups, summary.counts.groups);
    addCounts(totals.stockItems, summary.counts.stockItems);
  }

  const byKey = new Map<string, DuplicateOccurrence[]>();
  for (const { file, summary } of files) {
    for (const voucher of summary.vouchers) {
      if (voucher.status !== "ready") continue;
      const key = duplicateKey(voucher);
      const list = byKey.get(key) ?? [];
      list.push({
        file,
        number: voucher.number,
        date: voucher.date ?? "",
        type: voucher.type ?? voucher.tallyType,
        amount: voucher.totalPaise,
      });
      byKey.set(key, list);
    }
  }

  const duplicates: DuplicateGroup[] = [...byKey.entries()]
    .filter(([, occurrences]) => new Set(occurrences.map((occurrence) => occurrence.file)).size > 1)
    .map(([key, occurrences]) => ({ key, occurrences }))
    .sort((left, right) => left.key.localeCompare(right.key));

  return { files, errors, totals, duplicates };
}

function duplicateKey(voucher: TallyVoucherPreview): string {
  return `${voucher.type ?? voucher.tallyType}|${voucher.number}|${voucher.date ?? ""}`;
}

function emptyCounts(): TallyCounts {
  return { total: 0, ready: 0, rejected: 0 };
}

function addCounts(target: TallyCounts, source: TallyCounts): void {
  target.total += source.total;
  target.ready += source.ready;
  target.rejected += source.rejected;
}

function render(path: string, summary: TallyImportSummary): string {
  const lines: string[] = [path];

  const header = [`request ${summary.request || "(missing)"} (${summary.kind})`];
  if (summary.reportName) header.push(`report ${summary.reportName}`);
  if (summary.currentCompany) header.push(`company ${summary.currentCompany}`);
  lines.push(`  ${header.join(" · ")}`);
  lines.push(`  ${summary.stats.bytes} bytes · ${summary.stats.elements} elements · depth ${summary.stats.maxDepth}`);

  lines.push("", "Masters");
  lines.push(`  ledgers: ${countText(summary.counts.ledgers)}`);
  lines.push(`  groups: ${countText(summary.counts.groups)}`);
  lines.push(`  stock items: ${countText(summary.counts.stockItems)}`);

  lines.push("", `Vouchers: ${countText(summary.counts.vouchers)}`);
  for (const voucher of summary.vouchers) lines.push(...voucherLines(voucher));

  if (summary.unsupportedTags.length > 0) {
    lines.push("", `Unsupported tags: ${summary.unsupportedTags.join(", ")}`);
  }

  // Har entity apne issues khud rakhta hai; ek hi jagah sab print karte hain — master rejections
  // aur undeclared-ledger warnings yahin aa jate hain, alag se dobara nahi.
  const issues: TallyIssue[] = [
    ...summary.issues,
    ...summary.ledgers.flatMap((master) => master.issues),
    ...summary.groups.flatMap((master) => master.issues),
    ...summary.stockItems.flatMap((master) => master.issues),
    ...summary.vouchers.flatMap((voucher) => voucher.issues),
  ];
  if (issues.length > 0) {
    lines.push("", `Issues: ${issues.length}`);
    for (const issue of issues) lines.push(`  [${issue.severity}] ${issueLabel(issue)}: ${issue.message} (${issue.code})`);
  }

  return lines.join("\n");
}

function renderBatch(batch: BatchPreview): string {
  const sections = batch.files.map(({ file, summary }) => render(file, summary));

  sections.push("", "Batch totals");
  sections.push(`  files: ${batch.totals.files}`);
  sections.push(`  vouchers: ${countText(batch.totals.vouchers)}`);
  sections.push(`  ledgers: ${countText(batch.totals.ledgers)}`);
  sections.push(`  groups: ${countText(batch.totals.groups)}`);
  sections.push(`  stock items: ${countText(batch.totals.stockItems)}`);

  if (batch.duplicates.length > 0) {
    sections.push("", `Cross-file duplicates: ${batch.duplicates.length}`);
    for (const duplicate of batch.duplicates) {
      const [type, number, date] = duplicate.key.split("|");
      sections.push(`  ${number ? `#${number}` : "(unnumbered)"}  ${type || "(no type)"}  ${date || "(no date)"}`);
      for (const occurrence of duplicate.occurrences) {
        sections.push(`    ${occurrence.file}  ${formatIndian(occurrence.amount)}`);
      }
    }
  }

  if (batch.errors.length > 0) {
    sections.push("", `Errors: ${batch.errors.length}`);
    for (const error of batch.errors) sections.push(`  ${error.file}: ${error.code}: ${error.message}`);
  }

  return sections.join("\n");
}

function voucherLines(voucher: TallyVoucherPreview): string[] {
  const number = voucher.number ? `#${voucher.number}` : "(unnumbered)";
  const type = voucher.tallyType ? `${voucher.tallyType}${voucher.type ? ` → ${voucher.type}` : ""}` : "(no type)";
  const lines = [`  ${number}  ${type}  ${voucher.date ?? "(no date)"}  ${voucher.status}`];

  if (voucher.party) lines.push(`    party: ${voucher.party}`);
  if (voucher.narration) lines.push(`    narration: ${voucher.narration}`);

  for (const entry of voucher.entries) {
    const amount = entry.dr > 0 ? `${formatIndian(entry.dr)} Dr` : `${formatIndian(entry.cr)} Cr`;
    lines.push(`    ${entry.ledgerName}  ${amount}`);
  }

  const tail = [`total ${formatIndian(voucher.totalPaise)}`, voucher.balanced ? "balanced" : "UNBALANCED"];
  if (voucher.inventoryLines > 0) tail.push(`${voucher.inventoryLines} inventory line(s) not imported`);
  lines.push(`    ${tail.join(" · ")}`);

  return lines;
}

function countText(counts: TallyCounts): string {
  if (counts.total === 0) return "0";
  const rejected = counts.rejected > 0 ? `, ${counts.rejected} rejected` : "";
  return `${counts.total} (${counts.ready} ready${rejected})`;
}

function issueLabel(issue: TallyIssue): string {
  const type = issue.entityType ?? "file";
  return issue.entityName ? `${type} "${issue.entityName}"` : type;
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
