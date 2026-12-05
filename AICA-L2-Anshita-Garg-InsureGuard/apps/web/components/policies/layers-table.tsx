import { AlertTriangle, Layers } from "lucide-react";

import { EmptyState } from "@/components/empty-state";
import { Table, TableBody, TableCell, TableFooter, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { SERIES_COLORS } from "@/lib/chart-colors";
import { formatCrore } from "@/lib/format";
import type { LayerBand } from "@/lib/policies/compute";
import { cn } from "@/lib/utils";

const pct = (n: number) => `${n.toLocaleString("en-IN", { maximumFractionDigits: 2 })}%`;

function RoleChip({ role }: { role: string }) {
  const lead = role === "lead";
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1",
        lead ? "bg-brand-violet/10 text-brand-violet ring-brand-violet/30" : "bg-muted text-muted-foreground ring-border",
      )}
    >
      {lead ? "Lead" : "Follower"}
    </span>
  );
}

/** One bar split by insurer share, so the panel reads at a glance. */
function ShareBar({ band }: { band: LayerBand }) {
  return (
    <div className="flex flex-col gap-2">
      <div
        className="flex h-3 w-full overflow-hidden rounded-full bg-muted"
        role="img"
        aria-label={`Shares: ${band.rows.map((r) => `${r.insurer} ${pct(r.sharePct)}`).join(", ")}`}
      >
        {band.rows.map((r, i) => (
          <div
            key={r.insurer}
            className="h-full border-r-2 border-card last:border-r-0"
            style={{ width: `${Math.min(r.sharePct, 100)}%`, backgroundColor: SERIES_COLORS[i % SERIES_COLORS.length] }}
            title={`${r.insurer}: ${pct(r.sharePct)}`}
          />
        ))}
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
        {band.rows.map((r, i) => (
          <span key={r.insurer} className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-sm" style={{ backgroundColor: SERIES_COLORS[i % SERIES_COLORS.length] }} aria-hidden />
            <span className="max-w-[14rem] truncate">{r.insurer}</span>
            <span className="tabular-nums text-foreground">{pct(r.sharePct)}</span>
          </span>
        ))}
      </div>
    </div>
  );
}

export function LayersTable({ bands, latestFy }: { bands: LayerBand[]; latestFy: string | null }) {
  if (bands.length === 0) {
    return <EmptyState icon={Layers} title="No layers recorded" description="Add insurer participations in policy_layers to see the panel here." />;
  }

  return (
    <div className="flex flex-col gap-6">
      {bands.map((band) => {
        const full = Math.abs(band.totalShare - 100) < 0.005;
        const showPremium = band.rows.some((r) => r.premiumShare !== null);
        return (
          <div key={`${band.from}-${band.to}`} className="flex flex-col gap-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
              <span className="font-medium">
                {band.from === 0 ? `Primary layer: ground up to ${formatCrore(band.to)}` : `Excess layer: ${formatCrore(band.to - band.from)} xs ${formatCrore(band.from)}`}
              </span>
              <span className="text-xs text-muted-foreground">Layer size {formatCrore(band.to - band.from)}</span>
            </div>
            <ShareBar band={band} />
            {!full ? (
              <p className="flex items-center gap-2 rounded-lg border border-brand-amber/40 bg-brand-amber/10 px-3 py-2 text-xs">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-brand-amber" aria-hidden />
                Shares on this layer add up to {pct(band.totalShare)}, not 100%.{" "}
                {band.totalShare < 100 ? `${pct(100 - band.totalShare)} is not placed.` : "The layer is over-placed."}
              </p>
            ) : null}
            <div className="overflow-x-auto">
              <Table className="[&_td]:px-2 [&_th]:px-2">
                <TableHeader>
                  <TableRow>
                    <TableHead>Insurer</TableHead>
                    <TableHead>Role</TableHead>
                    <TableHead className="text-right">Share</TableHead>
                    <TableHead className="hidden whitespace-nowrap text-right sm:table-cell">Limit share</TableHead>
                    {showPremium ? (
                      <TableHead className="whitespace-nowrap text-right" title={latestFy ? `Share of the ${latestFy} premium` : undefined}>
                        Premium share
                      </TableHead>
                    ) : null}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {band.rows.map((r) => (
                    <TableRow key={r.insurer}>
                      <TableCell className="max-w-[16rem]">
                        <div className="truncate" title={r.insurer}>
                          {r.insurer}
                        </div>
                        {r.insurerType ? <div className="text-xs capitalize text-muted-foreground">{r.insurerType}</div> : null}
                      </TableCell>
                      <TableCell>
                        <RoleChip role={r.role} />
                      </TableCell>
                      <TableCell className="text-right font-medium tabular-nums">{pct(r.sharePct)}</TableCell>
                      <TableCell className="hidden whitespace-nowrap text-right tabular-nums sm:table-cell">{formatCrore(r.limitShare)}</TableCell>
                      {showPremium ? (
                        <TableCell className="whitespace-nowrap text-right tabular-nums">{formatCrore(r.premiumShare)}</TableCell>
                      ) : null}
                    </TableRow>
                  ))}
                </TableBody>
                <TableFooter>
                  <TableRow>
                    <TableCell className="font-medium">Total</TableCell>
                    <TableCell />
                    <TableCell className={cn("text-right font-medium tabular-nums", !full && "text-brand-amber")}>{pct(band.totalShare)}</TableCell>
                    <TableCell className="hidden whitespace-nowrap text-right font-medium tabular-nums sm:table-cell">
                      {formatCrore(band.rows.reduce((a, r) => a + r.limitShare, 0))}
                    </TableCell>
                    {showPremium ? (
                      <TableCell className="whitespace-nowrap text-right font-medium tabular-nums">
                        {formatCrore(band.rows.reduce((a, r) => a + (r.premiumShare ?? 0), 0))}
                      </TableCell>
                    ) : null}
                  </TableRow>
                </TableFooter>
              </Table>
            </div>
          </div>
        );
      })}
    </div>
  );
}
