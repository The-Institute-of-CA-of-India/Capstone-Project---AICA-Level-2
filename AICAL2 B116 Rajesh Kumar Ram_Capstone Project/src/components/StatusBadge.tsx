import { cn } from "@/lib/utils";

const styles: Record<string, string> = {
  Pending: "bg-warning/20 text-foreground",
  "In Progress": "bg-chart-5/20 text-primary",
  Completed: "bg-success/20 text-success",
  Overdue: "bg-destructive/15 text-destructive",
  Critical: "bg-destructive/15 text-destructive",
  High: "bg-accent/30 text-foreground",
  Medium: "bg-muted text-muted-foreground",
  Low: "bg-muted text-muted-foreground",
};

export function Pill({ value }: { value: string }) {
  return <span className={cn("inline-flex rounded-full px-2 py-0.5 text-xs font-medium", styles[value] ?? "bg-muted")}>{value}</span>;
}

export function PageHeader({ title, subtitle, children }: { title: string; subtitle?: string; children?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="font-serif text-3xl font-bold">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>}
      </div>
      {children}
    </div>
  );
}

export function Stat({ label, value, tone }: { label: string; value: string | number; tone?: string }) {
  return (
    <div className="rounded-lg border bg-card p-5">
      <p className="text-xs uppercase tracking-wider text-muted-foreground">{label}</p>
      <p className={cn("mt-2 font-serif text-3xl font-bold", tone)}>{value}</p>
    </div>
  );
}
