"use client";

import { FileText, UploadCloud, X } from "lucide-react";
import { useId, useRef, useState } from "react";

import { checkPdf, formatBytes, LARGE_FILE_BYTES } from "@/lib/analyser/client";
import { cn } from "@/lib/utils";

export function FileDrop({
  label,
  hint,
  file,
  onChange,
  disabled,
  maxMb,
}: {
  label: string;
  hint: string;
  file: File | null;
  onChange: (file: File | null) => void;
  disabled: boolean;
  maxMb: number;
}) {
  const inputId = useId();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pick = (f: File | undefined | null) => {
    if (!f) return;
    const problem = checkPdf(f, maxMb);
    setError(problem);
    onChange(problem ? null : f);
  };

  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <span className="text-sm font-medium" id={`${inputId}-label`}>
        {label}
      </span>
      {file ? (
        <div className="flex items-center gap-3 rounded-lg border bg-card px-3 py-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-brand-violet/10 text-brand-violet">
            <FileText className="h-4 w-4" aria-hidden />
          </span>
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-medium" title={file.name}>
              {file.name}
            </div>
            <div className="text-xs text-muted-foreground">
              {formatBytes(file.size)}
              {file.size > LARGE_FILE_BYTES ? " · large file: upload and analysis will take longer" : ""}
            </div>
          </div>
          <button
            type="button"
            onClick={() => {
              onChange(null);
              setError(null);
              if (input.current) input.current.value = "";
            }}
            disabled={disabled}
            className="rounded p-1 text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50"
            aria-label={`Remove ${file.name}`}
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      ) : (
        <label
          htmlFor={inputId}
          onDragOver={(e) => {
            e.preventDefault();
            if (!disabled) setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setOver(false);
            if (!disabled) pick(e.dataTransfer.files?.[0]);
          }}
          className={cn(
            "flex cursor-pointer flex-col items-center justify-center gap-1.5 rounded-lg border-2 border-dashed px-4 py-6 text-center transition-colors",
            over ? "border-brand-violet bg-brand-violet/5" : "border-border hover:border-brand-violet/50 hover:bg-muted/30",
            disabled && "cursor-not-allowed opacity-60",
            error && "border-brand-coral/60",
          )}
        >
          <UploadCloud className="h-6 w-6 text-muted-foreground" aria-hidden />
          <span className="text-sm">
            <span className="font-medium text-brand-violet">Choose a PDF</span> or drop it here
          </span>
          <span className="text-xs text-muted-foreground">{hint} · PDF up to {maxMb} MB</span>
        </label>
      )}
      <input
        ref={input}
        id={inputId}
        type="file"
        accept="application/pdf,.pdf"
        className="sr-only"
        disabled={disabled}
        aria-labelledby={`${inputId}-label`}
        onChange={(e) => pick(e.target.files?.[0])}
      />
      {error ? (
        <p role="alert" className="text-xs text-brand-coral">
          {error}
        </p>
      ) : null}
    </div>
  );
}
