"use client";

import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight } from "lucide-react";
import { useMemo, useState } from "react";

import { DelayChip, StatusText } from "@/components/claims/delay-chip";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { DELAY_DAYS, type RegisterRow } from "@/lib/claims/compute";
import { formatCrore, formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 25;

type Key = keyof Pick<
  RegisterRow,
  | "claimNo"
  | "className"
  | "fy"
  | "dateOfLoss"
  | "intimationDate"
  | "daysToIntimate"
  | "cause"
  | "location"
  | "status"
  | "paid"
  | "outstanding"
  | "incurred"
>;

type Col = { key: Key; label: string; numeric?: boolean; className?: string };

const COLUMNS: Col[] = [
  { key: "claimNo", label: "Claim" },
  { key: "className", label: "Class" },
  { key: "fy", label: "FY", className: "hidden 2xl:table-cell" },
  { key: "dateOfLoss", label: "Loss date" },
  { key: "intimationDate", label: "Intimated", className: "hidden 2xl:table-cell" },
  { key: "daysToIntimate", label: "Days to intimate", numeric: true },
  { key: "cause", label: "Cause", className: "hidden 2xl:table-cell" },
  { key: "location", label: "Location", className: "hidden 2xl:table-cell" },
  { key: "status", label: "Status" },
  { key: "paid", label: "Paid", numeric: true, className: "hidden xl:table-cell" },
  { key: "outstanding", label: "Outstanding", numeric: true, className: "hidden xl:table-cell" },
  { key: "incurred", label: "Incurred", numeric: true },
];

/** `hideClass` drops the Class column, e.g. on a single policy's page. */
export function ClaimsRegister({ rows, hideClass = false }: { rows: RegisterRow[]; hideClass?: boolean }) {
  const show = (key: Key) => !(hideClass && key === "className");
  const [sort, setSort] = useState<{ key: Key; dir: "asc" | "desc" }>({ key: "dateOfLoss", dir: "desc" });
  const [delayedOnly, setDelayedOnly] = useState(false);
  const [page, setPage] = useState(0);

  const visible = useMemo(() => {
    const list = delayedOnly ? rows.filter((r) => r.delayed) : rows;
    const sign = sort.dir === "asc" ? 1 : -1;
    return [...list].sort((a, b) => {
      const x = a[sort.key];
      const y = b[sort.key];
      const cmp = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
      return cmp * sign || a.claimNo.localeCompare(b.claimNo);
    });
  }, [rows, sort, delayedOnly]);

  const pages = Math.max(1, Math.ceil(visible.length / PAGE_SIZE));
  const current = Math.min(page, pages - 1);
  const slice = visible.slice(current * PAGE_SIZE, (current + 1) * PAGE_SIZE);
  const delayedCount = rows.filter((r) => r.delayed).length;

  const onSort = (key: Key, numeric?: boolean) => {
    setPage(0);
    setSort((s) => (s.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: numeric ? "desc" : "asc" }));
  };

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1 rounded-lg border p-0.5" role="group" aria-label="Rows to show">
          {[false, true].map((only) => (
            <Button
              key={String(only)}
              size="sm"
              variant="ghost"
              aria-pressed={delayedOnly === only}
              className={cn("h-7 px-2.5 text-xs", delayedOnly === only && "bg-accent text-accent-foreground")}
              onClick={() => {
                setDelayedOnly(only);
                setPage(0);
              }}
            >
              {only ? `Delayed only (${delayedCount})` : `All (${rows.length})`}
            </Button>
          ))}
        </div>
        <span className="text-xs text-muted-foreground">
          Delayed = intimated more than {DELAY_DAYS} days after the loss
        </span>
      </div>

      <div className="overflow-x-auto">
        <Table className="[&_td]:px-1.5 [&_th]:px-1.5">
          <TableHeader>
            <TableRow>
              {COLUMNS.filter((c) => show(c.key)).map((c) => {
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
            {slice.map((r) => (
              <TableRow key={r.id}>
                <TableCell className="whitespace-nowrap font-mono text-xs">{r.claimNo}</TableCell>
                {show("className") ? (
                  <TableCell className="max-w-[9rem] truncate" title={r.className}>{r.className}</TableCell>
                ) : null}
                <TableCell className="hidden whitespace-nowrap 2xl:table-cell">{r.fy}</TableCell>
                <TableCell className="whitespace-nowrap tabular-nums">{formatDate(r.dateOfLoss)}</TableCell>
                <TableCell className="hidden whitespace-nowrap tabular-nums 2xl:table-cell">{formatDate(r.intimationDate)}</TableCell>
                <TableCell className="text-right">
                  <DelayChip delayed={r.delayed} days={r.daysToIntimate} />
                </TableCell>
                <TableCell className="hidden max-w-[14rem] truncate 2xl:table-cell" title={r.cause}>
                  {r.cause}
                </TableCell>
                <TableCell className="hidden max-w-[14rem] truncate 2xl:table-cell" title={r.location}>
                  {r.location}
                </TableCell>
                <TableCell>
                  <StatusText status={r.status} />
                </TableCell>
                <TableCell className="hidden whitespace-nowrap text-right tabular-nums xl:table-cell">{formatCrore(r.paid)}</TableCell>
                <TableCell className="hidden whitespace-nowrap text-right tabular-nums xl:table-cell">
                  {formatCrore(r.outstanding)}
                </TableCell>
                <TableCell className="whitespace-nowrap text-right font-medium tabular-nums">{formatCrore(r.incurred)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
        <span>
          {visible.length === 0
            ? "No claims"
            : `Showing ${current * PAGE_SIZE + 1}–${current * PAGE_SIZE + slice.length} of ${visible.length}`}
        </span>
        <div className="flex items-center gap-1">
          <Button
            variant="outline"
            size="icon"
            className="h-8 w-8"
            disabled={current === 0}
            onClick={() => setPage(current - 1)}
            aria-label="Previous page"
          >
            <ChevronLeft className="h-4 w-4" />
          </Button>
          <span className="px-2 tabular-nums">
            Page {current + 1} of {pages}
          </span>
          <Button
            variant="outline"
            size="icon"
            className="h-8 w-8"
            disabled={current >= pages - 1}
            onClick={() => setPage(current + 1)}
            aria-label="Next page"
          >
            <ChevronRight className="h-4 w-4" />
          </Button>
        </div>
      </div>
    </div>
  );
}
