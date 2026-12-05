import { CalendarCheck } from "lucide-react";
import Link from "next/link";

import { EmptyState } from "@/components/empty-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EXPIRY_TABLE_DAYS, type ExpiringPolicy, type Rag } from "@/lib/dashboard/compute";
import { formatCrore, formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

const RAG_STYLE: Record<Rag, { label: string; dot: string; chip: string }> = {
  red: { label: "Red", dot: "bg-brand-coral", chip: "bg-brand-coral/10 text-brand-coral ring-brand-coral/30" },
  amber: { label: "Amber", dot: "bg-brand-amber", chip: "bg-brand-amber/10 text-brand-amber ring-brand-amber/30" },
  green: { label: "Green", dot: "bg-brand-teal", chip: "bg-brand-teal/10 text-brand-teal ring-brand-teal/30" },
};

function daysText(days: number): string {
  if (days === 0) return "Today";
  if (days === 1) return "1 day";
  return `${days} days`;
}

export function RagLegend() {
  return (
    <div className="flex flex-wrap gap-3 text-xs text-muted-foreground">
      <span className="flex items-center gap-1.5">
        <span className={cn("h-2 w-2 rounded-full", RAG_STYLE.red.dot)} />
        Red ≤ 30 days
      </span>
      <span className="flex items-center gap-1.5">
        <span className={cn("h-2 w-2 rounded-full", RAG_STYLE.amber.dot)} />
        Amber 31–60
      </span>
      <span className="flex items-center gap-1.5">
        <span className={cn("h-2 w-2 rounded-full", RAG_STYLE.green.dot)} />
        Green 61–{EXPIRY_TABLE_DAYS}
      </span>
    </div>
  );
}

export function ExpiringTable({ rows }: { rows: ExpiringPolicy[] }) {
  if (rows.length === 0) {
    return (
      <EmptyState
        icon={CalendarCheck}
        title={`No policies expire in the next ${EXPIRY_TABLE_DAYS} days`}
        description="Renewals due later will appear here as their expiry date comes into range."
      />
    );
  }

  return (
    <div className="overflow-x-auto">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="w-24">RAG</TableHead>
            <TableHead>Policy</TableHead>
            <TableHead>Class</TableHead>
            <TableHead className="hidden 2xl:table-cell">Insured</TableHead>
            <TableHead className="hidden xl:table-cell">Lead insurer</TableHead>
            <TableHead className="text-right">Premium</TableHead>
            <TableHead className="hidden text-right sm:table-cell">Sum insured</TableHead>
            <TableHead className="text-right">Expires</TableHead>
            <TableHead className="text-right">Days left</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((r) => {
            const rag = RAG_STYLE[r.rag];
            return (
              <TableRow key={r.id}>
                <TableCell>
                  <span
                    className={cn(
                      "inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium ring-1",
                      rag.chip,
                    )}
                  >
                    <span className={cn("h-1.5 w-1.5 rounded-full", rag.dot)} />
                    {rag.label}
                  </span>
                </TableCell>
                <TableCell className="whitespace-nowrap font-mono text-xs">
                  <Link href={`/policies/${r.id}`} className="font-medium text-primary underline-offset-4 hover:underline">
                    {r.policyNo}
                  </Link>
                </TableCell>
                <TableCell className="whitespace-nowrap">{r.className}</TableCell>
                <TableCell className="hidden max-w-[14rem] truncate 2xl:table-cell">{r.insured}</TableCell>
                <TableCell className="hidden max-w-[14rem] truncate xl:table-cell">
                  {r.leadInsurer ?? "—"}
                </TableCell>
                <TableCell className="whitespace-nowrap text-right tabular-nums">{formatCrore(r.premium)}</TableCell>
                <TableCell className="hidden whitespace-nowrap text-right tabular-nums sm:table-cell">
                  {formatCrore(r.sumInsured)}
                </TableCell>
                <TableCell className="whitespace-nowrap text-right tabular-nums">{formatDate(r.periodEnd)}</TableCell>
                <TableCell className="whitespace-nowrap text-right font-medium tabular-nums">
                  {daysText(r.daysLeft)}
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </div>
  );
}
