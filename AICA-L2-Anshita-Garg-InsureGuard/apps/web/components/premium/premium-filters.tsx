"use client";

import { Filter, Loader2, RotateCcw } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useTransition } from "react";

import { MultiSelect } from "@/components/multi-select";
import { Button } from "@/components/ui/button";
import { premiumQuery, type PremiumOptions as Options } from "@/lib/premium/query";

export function PremiumFilters({
  options,
  selected,
  rowCount,
}: {
  options: Options;
  selected: Options;
  rowCount: number;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const [pending, startTransition] = useTransition();

  const apply = (next: Options) => {
    const qs = premiumQuery(next, options);
    startTransition(() => router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false }));
  };
  const filtered = selected.classes.length > 0 || selected.fys.length > 0;

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Filter className="h-4 w-4 text-muted-foreground" aria-hidden />
      <MultiSelect
        label="Class"
        all={options.classes}
        selected={selected.classes}
        disabled={pending}
        onChange={(classes) => apply({ ...selected, classes })}
      />
      <MultiSelect
        label="FY"
        all={options.fys}
        selected={selected.fys}
        disabled={pending}
        onChange={(fys) => apply({ ...selected, fys })}
      />
      {filtered ? (
        <Button variant="ghost" size="sm" className="h-9 gap-1.5" disabled={pending} onClick={() => apply({ classes: [], fys: [] })}>
          <RotateCcw className="h-3.5 w-3.5" />
          Reset
        </Button>
      ) : null}
      <span className="ml-1 flex items-center gap-1.5 text-xs text-muted-foreground" aria-live="polite">
        {pending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
        {pending ? "Updating…" : `${rowCount} premium ${rowCount === 1 ? "row" : "rows"}`}
      </span>
    </div>
  );
}
