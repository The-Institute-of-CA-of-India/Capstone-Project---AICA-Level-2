"use client";

import { CalendarClock, ChevronDown, Filter, Loader2, RotateCcw, Search, X } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";

import { MultiSelect } from "@/components/multi-select";
import { policyStatusLabel } from "@/components/policies/chips";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { EXPIRY_WINDOWS, type ExpiryWindow, type PolicyFilters, type PolicyOptions } from "@/lib/policies/compute";
import { policiesQuery } from "@/lib/policies/query";

const SEARCH_DELAY_MS = 300;

export function PolicyFilterBar({
  options,
  filters,
  asOfParam,
  count,
}: {
  options: PolicyOptions;
  filters: PolicyFilters;
  /** Keep ?asOf= when it came from the URL. */
  asOfParam: string | null;
  count: number;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const [pending, startTransition] = useTransition();
  const [text, setText] = useState(filters.q);
  const lastSent = useRef(filters.q);
  const latest = useRef(filters);
  latest.current = filters;

  const apply = (next: PolicyFilters) => {
    lastSent.current = next.q;
    const qs = policiesQuery(next, options, asOfParam);
    startTransition(() => router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false }));
  };

  // Follow URL changes made elsewhere (back button, reset), but never
  // overwrite what the user is still typing.
  useEffect(() => {
    if (filters.q !== lastSent.current) {
      lastSent.current = filters.q;
      setText(filters.q);
    }
  }, [filters.q]);

  // Debounced search.
  useEffect(() => {
    const q = text.replace(/\s+/g, " ").trim();
    if (q === lastSent.current) return;
    // Use the latest filters, in case another filter changed while typing.
    const t = setTimeout(() => apply({ ...latest.current, q }), SEARCH_DELAY_MS);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text]);

  const expiryLabel = EXPIRY_WINDOWS.find((w) => w.value === filters.expiry)?.label ?? "Any";
  const filtered =
    Boolean(filters.q) ||
    filters.classes.length > 0 ||
    filters.insurers.length > 0 ||
    filters.statuses.length > 0 ||
    filters.expiry !== null;

  return (
    <div className="flex flex-col gap-2">
      <div className="relative w-full max-w-md">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
        <input
          type="search"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") apply({ ...filters, q: text.replace(/\s+/g, " ").trim() });
          }}
          maxLength={100}
          placeholder="Search policy number or insured entity"
          aria-label="Search by policy number or insured entity"
          className="h-9 w-full rounded-md border border-input bg-background pl-9 pr-9 text-sm shadow-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring [&::-webkit-search-cancel-button]:hidden"
        />
        {text ? (
          <button
            type="button"
            onClick={() => {
              setText("");
              apply({ ...filters, q: "" });
            }}
            className="absolute right-2 top-1/2 flex h-6 w-6 -translate-y-1/2 items-center justify-center rounded text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            aria-label="Clear search"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        ) : null}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Filter className="h-4 w-4 text-muted-foreground" aria-hidden />
        <MultiSelect
          label="Class"
          all={options.classes}
          selected={filters.classes}
          disabled={pending}
          onChange={(classes) => apply({ ...filters, classes })}
        />
        <MultiSelect
          label="Insurer"
          all={options.insurers}
          selected={filters.insurers}
          disabled={pending}
          onChange={(insurers) => apply({ ...filters, insurers })}
        />
        <MultiSelect
          label="Status"
          all={options.statuses}
          selected={filters.statuses}
          disabled={pending}
          format={policyStatusLabel}
          onChange={(statuses) => apply({ ...filters, statuses })}
        />
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="sm" className="h-9 gap-2" disabled={pending} aria-label={`Expiry filter: ${expiryLabel}`}>
              <CalendarClock className="h-3.5 w-3.5 text-muted-foreground" aria-hidden />
              <span className="text-muted-foreground">Expiry:</span>
              <span className="font-medium">{expiryLabel}</span>
              <ChevronDown className="h-3.5 w-3.5 opacity-60" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start" className="w-56">
            <DropdownMenuLabel>Policy end date</DropdownMenuLabel>
            <DropdownMenuRadioGroup
              value={filters.expiry ?? "any"}
              onValueChange={(v) => apply({ ...filters, expiry: v === "any" ? null : (v as ExpiryWindow) })}
            >
              <DropdownMenuRadioItem value="any">Any</DropdownMenuRadioItem>
              <DropdownMenuSeparator />
              {EXPIRY_WINDOWS.map((w) => (
                <DropdownMenuRadioItem key={w.value} value={w.value}>
                  {w.label}
                </DropdownMenuRadioItem>
              ))}
            </DropdownMenuRadioGroup>
          </DropdownMenuContent>
        </DropdownMenu>
        {filtered ? (
          <Button
            variant="ghost"
            size="sm"
            className="h-9 gap-1.5"
            disabled={pending}
            onClick={() => {
              setText("");
              apply({ q: "", classes: [], insurers: [], statuses: [], expiry: null });
            }}
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset
          </Button>
        ) : null}
        <span className="ml-1 flex items-center gap-1.5 text-xs text-muted-foreground" aria-live="polite">
          {pending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
          {pending ? "Updating…" : `${count} ${count === 1 ? "policy" : "policies"}`}
        </span>
      </div>
    </div>
  );
}
