import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import type { YoyCell } from "@/lib/premium/compute";
import { formatChange, formatCrore } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Change at which colour reaches full strength. */
const FULL_SCALE = 0.2;

/** Increases (premium going up) are red/coral, decreases green/teal; strength grows with size. */
function cellStyle(change: number | null): React.CSSProperties | undefined {
  if (change === null || change === 0) return undefined;
  const strength = Math.min(Math.abs(change) / FULL_SCALE, 1);
  const alpha = (0.1 + 0.5 * strength).toFixed(2);
  const token = change > 0 ? "--brand-coral" : "--brand-teal";
  return { backgroundColor: `hsl(var(${token}) / ${alpha})` };
}

function Cell({ cell, bold }: { cell: YoyCell; bold?: boolean }) {
  const text = cell.change === null ? "—" : formatChange(cell.change);
  const prevFy = cell.prev === null ? null : `previous FY ${formatCrore(cell.prev)}`;
  return (
    <TableCell className="p-1 text-center">
      <Tooltip>
        <TooltipTrigger asChild>
          <span
            tabIndex={0}
            className={cn(
              "block rounded-md px-2 py-2 tabular-nums outline-none focus-visible:ring-2 focus-visible:ring-ring",
              bold && "font-semibold",
              cell.change === null && "text-muted-foreground",
            )}
            style={cellStyle(cell.change)}
          >
            {text}
          </span>
        </TooltipTrigger>
        <TooltipContent className="border bg-popover text-xs text-popover-foreground">
          <div className="font-medium">{cell.fy}</div>
          <div className="tabular-nums">Premium {formatCrore(cell.curr)}</div>
          <div className="tabular-nums text-muted-foreground">{prevFy ?? "No previous FY to compare"}</div>
        </TooltipContent>
      </Tooltip>
    </TableCell>
  );
}

export function YoyHeatmap({
  rows,
  total,
  fys,
}: {
  rows: { name: string; cells: YoyCell[] }[];
  total: YoyCell[];
  fys: string[];
}) {
  return (
    <TooltipProvider delayDuration={100}>
      <div className="flex flex-col gap-3">
        <div className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="min-w-[10rem]">Class</TableHead>
                {fys.map((fy) => (
                  <TableHead key={fy} className="text-center">
                    {fy}
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((r) => (
                <TableRow key={r.name} className="hover:bg-transparent">
                  <TableCell className="whitespace-nowrap font-medium">{r.name}</TableCell>
                  {r.cells.map((c) => (
                    <Cell key={c.fy} cell={c} />
                  ))}
                </TableRow>
              ))}
              <TableRow className="border-t-2 hover:bg-transparent">
                <TableCell className="font-semibold">Total</TableCell>
                {total.map((c) => (
                  <Cell key={c.fy} cell={c} bold />
                ))}
              </TableRow>
            </TableBody>
          </Table>
        </div>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-muted-foreground">
          <span className="flex items-center gap-2">
            Decrease
            <span
              className="h-2.5 w-24 rounded-full"
              style={{
                background:
                  "linear-gradient(to right, hsl(var(--brand-teal) / 0.6), hsl(var(--brand-teal) / 0.1), transparent, hsl(var(--brand-coral) / 0.1), hsl(var(--brand-coral) / 0.6))",
              }}
              aria-hidden
            />
            Increase
          </span>
          <span>Full colour at ±{FULL_SCALE * 100}% or more. Change in premium vs the previous FY.</span>
        </div>
      </div>
    </TooltipProvider>
  );
}
