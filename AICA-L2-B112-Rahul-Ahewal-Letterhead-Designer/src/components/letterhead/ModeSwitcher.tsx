import { Pencil, FileText } from "lucide-react";
import { useLetterhead } from "@/lib/letterhead/context";

export function ModeSwitcher() {
  const { mode, setMode } = useLetterhead();
  const options = [
    { key: "designer" as const, label: "Letterhead Designer", icon: Pencil },
    { key: "editor" as const, label: "Document Editor", icon: FileText },
  ];
  return (
    <div className="flex items-center gap-1 rounded-lg bg-muted p-0.5">
      {options.map(({ key, label, icon: Icon }) => (
        <button
          key={key}
          onClick={() => setMode(key)}
          className={`flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
            mode === key
              ? "bg-surface text-foreground shadow-sm"
              : "text-muted-foreground hover:text-foreground"
          }`}
        >
          <Icon className="h-3.5 w-3.5" />
          {label}
        </button>
      ))}
    </div>
  );
}
