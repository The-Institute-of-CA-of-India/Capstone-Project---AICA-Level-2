"use client";

import { ChevronDown, Filter, Loader2, RotateCcw } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useTransition } from "react";

import { MultiSelect } from "@/components/multi-select";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { defaultRange, OPEN_STATUSES, statusLabel, type ClaimsFilters, type ClaimsOptions } from "@/lib/claims/compute";
import { claimsQuery } from "@/lib/claims/query";

function FySelect({
  label,
  value,
  options,
  onChange,
  disabled,
}: {
  label: string;
  value: string;
  options: string[];
  onChange: (fy: string) => void;
  disabled: boolean;
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" size="sm" className="h-9 gap-2" disabled={disabled} aria-label={`${label} financial year: ${value}`}>
          <span className="text-muted-foreground">{label}:</span>
          <span className="font-medium">{value}</span>
          <ChevronDown className="h-3.5 w-3.5 opacity-60" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="max-h-80 overflow-y-auto">
        <DropdownMenuLabel>{label} FY of loss</DropdownMenuLabel>
        <DropdownMenuRadioGroup value={value} onValueChange={onChange}>
          {options.map((fy) => (
            <DropdownMenuRadioItem key={fy} value={fy}>
              {fy}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function ClaimsFilterBar({
  options,
  filters,
  asOfParam,
  claimCount,
}: {
  options: ClaimsOptions;
  filters: ClaimsFilters;
  /** Keep ?asOf= when it came from the URL. */
  asOfParam: string | null;
  claimCount: number;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const [pending, startTransition] = useTransition();
  const def = defaultRange(options.fys);
  const from = filters.from ?? def.from;
  const to = filters.to ?? def.to;

  const apply = (next: ClaimsFilters) => {
    // The default range is written as no parameter.
    const isDefault = (next.from ?? def.from) === def.from && (next.to ?? def.to) === def.to;
    const qs = claimsQuery(isDefault ? { ...next, from: null, to: null } : next, options, asOfParam);
    startTransition(() => router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false }));
  };
  const setRange = (f: string, t: string) => {
    const [a, b] = options.fys.indexOf(f) <= options.fys.indexOf(t) ? [f, t] : [t, f];
    apply({ ...filters, from: a, to: b });
  };
  const filtered = filters.classes.length > 0 || filters.statuses.length > 0 || filters.from !== null || filters.to !== null;

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Filter className="h-4 w-4 text-muted-foreground" aria-hidden />
      <MultiSelect
        label="Class"
        all={options.classes}
        selected={filters.classes}
        disabled={pending}
        onChange={(classes) => apply({ ...filters, classes })}
      />
      <FySelect label="From" value={from} options={options.fys} disabled={pending} onChange={(f) => setRange(f, to)} />
      <FySelect label="To" value={to} options={options.fys} disabled={pending} onChange={(t) => setRange(from, t)} />
      <MultiSelect
        label="Status"
        all={options.statuses}
        selected={filters.statuses}
        disabled={pending}
        format={statusLabel}
        presets={[
          { label: "Open only", values: OPEN_STATUSES },
          { label: "Closed only", values: options.statuses.filter((s) => !OPEN_STATUSES.includes(s)) },
        ]}
        onChange={(statuses) => apply({ ...filters, statuses })}
      />
      {filtered ? (
        <Button
          variant="ghost"
          size="sm"
          className="h-9 gap-1.5"
          disabled={pending}
          onClick={() => apply({ classes: [], from: null, to: null, statuses: [] })}
        >
          <RotateCcw className="h-3.5 w-3.5" />
          Reset
        </Button>
      ) : null}
      <span className="ml-1 flex items-center gap-1.5 text-xs text-muted-foreground" aria-live="polite">
        {pending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
        {pending ? "Updating…" : `${claimCount} ${claimCount === 1 ? "claim" : "claims"}`}
      </span>
    </div>
  );
}
