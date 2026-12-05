"use client";

import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";

import { ExpiryChip, PolicyStatus } from "@/components/policies/chips";
import { Table, TableBody, TableCell, TableFooter, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { formatCrore, formatDate } from "@/lib/format";
import type { PolicyListRow } from "@/lib/policies/compute";
import { policyHref } from "@/lib/policies/query";
import { cn } from "@/lib/utils";

type Key = keyof Pick<
  PolicyListRow,
  "policyNo" | "insuredEntity" | "className" | "leadInsurer" | "status" | "sumInsured" | "premium" | "periodEnd" | "daysToExpiry"
>;

type Col = { key: Key; label: string; numeric?: boolean; className?: string };

const COLUMNS: Col[] = [
  { key: "policyNo", label: "Policy" },
  { key: "insuredEntity", label: "Insured entity", className: "hidden 2xl:table-cell" },
  { key: "className", label: "Class", className: "hidden sm:table-cell" },
  { key: "leadInsurer", label: "Lead insurer", className: "hidden 2xl:table-cell" },
  { key: "status", label: "Status", className: "hidden lg:table-cell" },
  { key: "sumInsured", label: "Sum insured", numeric: true, className: "hidden sm:table-cell" },
  { key: "premium", label: "Latest premium", numeric: true },
  { key: "periodEnd", label: "Expiry date", numeric: true, className: "hidden xl:table-cell" },
  { key: "daysToExpiry", label: "Days to expiry", numeric: true },
];

export function PolicyTable({
  rows,
  asOfParam,
  totals,
}: {
  rows: PolicyListRow[];
  asOfParam: string | null;
  totals: { sumInsured: number; premium: number };
}) {
  const [sort, setSort] = useState<{ key: Key; dir: "asc" | "desc" }>({ key: "daysToExpiry", dir: "asc" });

  const sorted = useMemo(() => {
    const sign = sort.dir === "asc" ? 1 : -1;
    return [...rows].sort((a, b) => {
      const x = a[sort.key];
      const y = b[sort.key];
      // Missing values always sort last.
      if (x === null || y === null) return x === y ? a.policyNo.localeCompare(b.policyNo) : x === null ? 1 : -1;
      const cmp = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
      return cmp * sign || a.policyNo.localeCompare(b.policyNo);
    });
  }, [rows, sort]);

  const onSort = (key: Key, numeric?: boolean) =>
    setSort((s) => (s.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: numeric && key !== "daysToExpiry" && key !== "periodEnd" ? "desc" : "asc" }));

  return (
    <div className="overflow-x-auto">
      <Table className="[&_td]:px-2 [&_th]:px-2">
        <TableHeader>
          <TableRow>
            {COLUMNS.map((c) => {
              const active = sort.key === c.key;
              const Icon = !active ? ArrowUpDown : sort.dir === "asc" ? ArrowUp : ArrowDown;
              return (
                <TableHead
                  key={c.key}
                  className={cn(c.numeric && "text-right", c.className)}
                  aria-sort={active ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}
                >
                  <button
                    type="button"
                    onClick={() => onSort(c.key, c.numeric)}
                    className={cn(
                      "inline-flex items-center gap-1 whitespace-nowrap rounded hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                      c.numeric && "flex-row-reverse",
                      active && "text-foreground",
                    )}
                  >
                    {c.label}
                    <Icon className={cn("h-3 w-3", !active && "opacity-40")} aria-hidden />
                  </button>
                </TableHead>
              );
            })}
          </TableRow>
        </TableHeader>
        <TableBody>
          {sorted.map((r) => (
            <TableRow key={r.id}>
              <TableCell className="whitespace-nowrap">
                <Link
                  href={policyHref(r.id, asOfParam)}
                  className="font-mono text-xs font-medium text-primary underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {r.policyNo}
                </Link>
                <div className="max-w-[14rem] truncate text-xs text-muted-foreground 2xl:hidden">
                  <span className="sm:hidden">{r.className} · </span>
                  {r.insuredEntity}
                </div>
              </TableCell>
              <TableCell className="hidden max-w-[14rem] truncate 2xl:table-cell" title={r.insuredEntity}>
                {r.insuredEntity}
              </TableCell>
              <TableCell className="hidden max-w-[10rem] truncate sm:table-cell" title={r.className}>
                {r.className}
              </TableCell>
              <TableCell className="hidden max-w-[14rem] truncate 2xl:table-cell" title={r.leadInsurer ?? undefined}>
                {r.leadInsurer ?? "—"}
                {r.insurers.length > 1 ? <span className="text-xs text-muted-foreground"> +{r.insurers.length - 1}</span> : null}
              </TableCell>
              <TableCell className="hidden lg:table-cell">
                <PolicyStatus status={r.status} />
              </TableCell>
              <TableCell className="hidden whitespace-nowrap text-right tabular-nums sm:table-cell">{formatCrore(r.sumInsured)}</TableCell>
              <TableCell className="whitespace-nowrap text-right tabular-nums">
                <div className="font-medium">{formatCrore(r.premium)}</div>
                {r.latestFy ? <div className="text-[11px] text-muted-foreground">{r.latestFy}</div> : null}
              </TableCell>
              <TableCell className="hidden whitespace-nowrap text-right tabular-nums xl:table-cell">{formatDate(r.periodEnd)}</TableCell>
              <TableCell className="text-right">
                <ExpiryChip days={r.daysToExpiry} rag={r.rag} />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
        <TableFooter>
          <TableRow>
            <TableCell className="font-medium">Total</TableCell>
            <TableCell className="hidden 2xl:table-cell" />
            <TableCell className="hidden sm:table-cell" />
            <TableCell className="hidden 2xl:table-cell" />
            <TableCell className="hidden lg:table-cell" />
            <TableCell className="hidden whitespace-nowrap text-right font-medium tabular-nums sm:table-cell">
              {formatCrore(totals.sumInsured)}
            </TableCell>
            <TableCell className="whitespace-nowrap text-right font-medium tabular-nums">{formatCrore(totals.premium)}</TableCell>
            <TableCell className="hidden xl:table-cell" />
            <TableCell />
          </TableRow>
        </TableFooter>
      </Table>
    </div>
  );
}
