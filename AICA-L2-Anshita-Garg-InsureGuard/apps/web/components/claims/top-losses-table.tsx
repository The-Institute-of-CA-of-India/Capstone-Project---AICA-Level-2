import { DelayChip, StatusText } from "@/components/claims/delay-chip";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { RegisterRow } from "@/lib/claims/compute";
import { formatCrore, formatDate } from "@/lib/format";

export function TopLossesTable({ rows }: { rows: RegisterRow[] }) {
  return (
    <div className="overflow-x-auto">
      <Table className="[&_td]:px-1.5 [&_th]:px-1.5">
        <TableHeader>
          <TableRow>
            <TableHead className="w-8">#</TableHead>
            <TableHead>Claim</TableHead>
            <TableHead>Class</TableHead>
            <TableHead className="hidden lg:table-cell">Loss date</TableHead>
            <TableHead className="hidden 2xl:table-cell">Cause</TableHead>
            <TableHead>Status</TableHead>
            <TableHead className="hidden text-right xl:table-cell">Paid</TableHead>
            <TableHead className="hidden text-right xl:table-cell">Outstanding</TableHead>
            <TableHead className="text-right">Incurred</TableHead>
            <TableHead>Intimation</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((r, i) => (
            <TableRow key={r.id}>
              <TableCell className="text-muted-foreground tabular-nums">{i + 1}</TableCell>
              <TableCell className="whitespace-nowrap font-mono text-xs">{r.claimNo}</TableCell>
              <TableCell className="max-w-[8rem] truncate" title={r.className}>{r.className}</TableCell>
              <TableCell className="hidden whitespace-nowrap tabular-nums lg:table-cell">{formatDate(r.dateOfLoss)}</TableCell>
              <TableCell className="hidden max-w-[14rem] truncate 2xl:table-cell" title={r.cause}>
                {r.cause}
              </TableCell>
              <TableCell>
                <StatusText status={r.status} />
              </TableCell>
              <TableCell className="hidden whitespace-nowrap text-right tabular-nums xl:table-cell">{formatCrore(r.paid)}</TableCell>
              <TableCell className="hidden whitespace-nowrap text-right tabular-nums xl:table-cell">
                {formatCrore(r.outstanding)}
              </TableCell>
              <TableCell className="whitespace-nowrap text-right font-medium tabular-nums">{formatCrore(r.incurred)}</TableCell>
              <TableCell>
                <DelayChip delayed={r.delayed} days={r.daysToIntimate} />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
