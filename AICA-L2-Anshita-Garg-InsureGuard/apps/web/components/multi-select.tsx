"use client";

import { ChevronDown } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

export type Preset = { label: string; values: string[] };

/**
 * Filter dropdown with checkboxes. An empty `selected` means "all".
 * At least one value always stays ticked. Optional presets act as quick picks.
 */
export function MultiSelect({
  label,
  all,
  selected,
  onChange,
  disabled,
  presets = [],
  format = (v) => v,
}: {
  label: string;
  all: string[];
  selected: string[];
  onChange: (next: string[]) => void;
  disabled: boolean;
  presets?: Preset[];
  format?: (value: string) => string;
}) {
  const effective = selected.length ? selected : all;
  const summary =
    effective.length === all.length
      ? `All (${all.length})`
      : effective.length === 1
        ? format(effective[0])
        : `${effective.length} selected`;

  const toggle = (value: string, checked: boolean) => {
    const next = checked ? [...effective, value] : effective.filter((v) => v !== value);
    if (next.length === 0) return;
    onChange(all.filter((v) => next.includes(v)));
  };

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="outline"
          size="sm"
          className="h-9 justify-between gap-2"
          disabled={disabled}
          aria-label={`${label} filter: ${summary}`}
        >
          <span className="text-muted-foreground">{label}:</span>
          <span className="max-w-[12rem] truncate font-medium">{summary}</span>
          <ChevronDown className="h-3.5 w-3.5 opacity-60" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="max-h-80 w-64 overflow-y-auto">
        <DropdownMenuLabel>{label}</DropdownMenuLabel>
        <DropdownMenuItem
          onSelect={(e) => {
            e.preventDefault();
            onChange(all);
          }}
        >
          Select all
        </DropdownMenuItem>
        {presets.map((p) => (
          <DropdownMenuItem
            key={p.label}
            onSelect={(e) => {
              e.preventDefault();
              onChange(all.filter((v) => p.values.includes(v)));
            }}
          >
            {p.label}
          </DropdownMenuItem>
        ))}
        <DropdownMenuSeparator />
        {all.map((v) => {
          const checked = effective.includes(v);
          return (
            <DropdownMenuCheckboxItem
              key={v}
              checked={checked}
              disabled={checked && effective.length === 1}
              onSelect={(e) => e.preventDefault()}
              onCheckedChange={(c) => toggle(v, c === true)}
            >
              {format(v)}
            </DropdownMenuCheckboxItem>
          );
        })}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
