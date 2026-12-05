"use client";

import { Search } from "lucide-react";
import { Fragment, useMemo, useState } from "react";

import { ProvenanceChip } from "@/components/analyser/bits";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { buildRows, provenanceCounts } from "@/lib/analyser/rows";
import type { Analysis } from "@/lib/analyser/types";
import { cn } from "@/lib/utils";

export function ExtractedTable({ analysis, caption }: { analysis: Analysis; caption: string }) {
  const rows = useMemo(() => buildRows(analysis), [analysis]);
  const counts = provenanceCounts(rows);
  const [q, setQ] = useState("");
  const query = q.trim().toLowerCase();
  const shown = query
    ? rows.filter((r) => [r.section, r.item, r.value, r.detail, r.sourceClause].some((t) => t?.toLowerCase().includes(query)))
    : rows;
  const sections = Array.from(new Set(shown.map((r) => r.section)));

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-muted-foreground">
          {counts.verified} quotes found in the PDF
          {counts.page_corrected ? `, ${counts.page_corrected} with page corrected` : ""}
          {counts.not_found ? (
            <span className="font-medium text-brand-coral">, {counts.not_found} not found: treat those items as unverified</span>
          ) : null}
          .
        </p>
        <label className="relative w-full max-w-xs">
          <span className="sr-only">Filter extracted terms</span>
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Filter terms"
            className="h-8 w-full rounded-md border border-input bg-background pl-8 pr-2 text-xs placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
          />
        </label>
      </div>

      {/* Phones: one card per row, same four fields. */}
      <div className="flex flex-col gap-4 md:hidden">
        {sections.map((section) => (
          <section key={section} aria-label={section} className="flex flex-col gap-2">
            <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{section}</h4>
            <ul className="flex flex-col gap-2">
              {shown
                .filter((r) => r.section === section)
                .map((r) => (
                  <li key={r.key} className={cn("flex flex-col gap-1.5 rounded-md border p-3", r.provenance === "not_found" && "border-brand-coral/40 bg-brand-coral/5")}>
                    <div className="flex items-baseline justify-between gap-2">
                      <span className="text-sm font-medium">{r.item}</span>
                      {r.page ? <span className="shrink-0 text-xs text-muted-foreground">Page {r.page}</span> : null}
                    </div>
                    <div className={cn("text-sm", r.missing && "italic text-muted-foreground")}>{r.value}</div>
                    {r.detail ? <div className="text-xs text-muted-foreground">{r.detail}</div> : null}
                    {r.sourceClause ? (
                      <>
                        <blockquote className="border-l-2 border-border pl-2 text-xs leading-relaxed text-foreground/90">{r.sourceClause}</blockquote>
                        <ProvenanceChip check={r.provenance} />
                      </>
                    ) : null}
                  </li>
                ))}
            </ul>
          </section>
        ))}
        {shown.length === 0 ? <p className="py-4 text-center text-sm text-muted-foreground">No terms match &ldquo;{q}&rdquo;.</p> : null}
      </div>

      <div className="hidden overflow-x-auto rounded-md border md:block">
        <Table className="[&_td]:align-top">
          <caption className="sr-only">{caption}</caption>
          <TableHeader>
            <TableRow>
              <TableHead className="w-[18%] min-w-[9rem]">Item</TableHead>
              <TableHead className="w-[30%] min-w-[12rem]">Value</TableHead>
              <TableHead className="min-w-[18rem]">Source clause</TableHead>
              <TableHead className="w-16 text-right">Page</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {sections.map((section) => (
              <Fragment key={section}>
                <TableRow className="bg-muted/40 hover:bg-muted/40">
                  <TableCell colSpan={4} className="py-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    {section}
                  </TableCell>
                </TableRow>
                {shown
                  .filter((r) => r.section === section)
                  .map((r) => (
                    <TableRow key={r.key} className={cn(r.provenance === "not_found" && "bg-brand-coral/5")}>
                      <TableCell className="font-medium">{r.item}</TableCell>
                      <TableCell>
                        <div className={cn(r.missing && "italic text-muted-foreground")}>{r.value}</div>
                        {r.detail ? <div className="mt-0.5 text-xs text-muted-foreground">{r.detail}</div> : null}
                      </TableCell>
                      <TableCell>
                        {r.sourceClause ? (
                          <div className="flex flex-col gap-1">
                            <blockquote className="border-l-2 border-border pl-2 text-xs leading-relaxed text-foreground/90">
                              {r.clauseRef && !r.sourceClause.trimStart().startsWith(r.clauseRef) ? (
                                <span className="mr-1 font-mono font-semibold text-muted-foreground">{r.clauseRef}</span>
                              ) : null}
                              {r.sourceClause}
                            </blockquote>
                            <ProvenanceChip check={r.provenance} />
                          </div>
                        ) : (
                          <span className="text-xs text-muted-foreground">-</span>
                        )}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">{r.page ?? "-"}</TableCell>
                    </TableRow>
                  ))}
              </Fragment>
            ))}
            {shown.length === 0 ? (
              <TableRow>
                <TableCell colSpan={4} className="py-6 text-center text-sm text-muted-foreground">
                  No terms match &ldquo;{q}&rdquo;.
                </TableCell>
              </TableRow>
            ) : null}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
