import type { ClassSeries } from "@/lib/premium/compute";
import { classStyle } from "@/lib/premium/colors";

/** Legend chips matching bar opacity (variant "bar") or line dash (variant "line"). */
export function ClassLegend({ series, variant }: { series: ClassSeries[]; variant: "bar" | "line" }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-muted-foreground">
      {series.map((s) => {
        const st = classStyle(s.colorIndex);
        return (
          <li key={s.name} className="flex items-center gap-1.5">
            {variant === "bar" ? (
              <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: st.color, opacity: st.opacity }} />
            ) : (
              <svg width="18" height="8" aria-hidden>
                <line x1="1" y1="4" x2="17" y2="4" stroke={st.color} strokeWidth="2" strokeDasharray={st.dash} />
              </svg>
            )}
            {s.name}
          </li>
        );
      })}
    </ul>
  );
}
