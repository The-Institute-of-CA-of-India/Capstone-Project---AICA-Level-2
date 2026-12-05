import { Sparkles } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ACCENT_CLASSES, navItem } from "@/lib/nav";
import { cn } from "@/lib/utils";

export function PagePlaceholder({ href }: { href: string }) {
  const item = navItem(href);
  const accent = ACCENT_CLASSES[item.accent];
  const Icon = item.icon;

  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-6">
      <div className="flex items-start gap-4">
        <span
          className={cn(
            "flex h-12 w-12 shrink-0 items-center justify-center rounded-xl ring-1",
            accent.bg,
            accent.text,
            accent.ring,
          )}
        >
          <Icon className="h-6 w-6" />
        </span>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{item.label}</h1>
          <p className="text-sm text-muted-foreground">{item.description}</p>
        </div>
      </div>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <CardTitle className="text-base">What will live here</CardTitle>
            <Badge variant="secondary" className="gap-1">
              <Sparkles className="h-3 w-3" />
              Coming soon
            </Badge>
          </div>
          <CardDescription>This page is a placeholder for an upcoming task.</CardDescription>
        </CardHeader>
        <CardContent>
          <ul className="flex flex-col gap-2 text-sm">
            {item.planned.map((line) => (
              <li key={line} className="flex gap-2">
                <span className={cn("mt-2 h-1.5 w-1.5 shrink-0 rounded-full", accent.text, "bg-current")} />
                {line}
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </div>
  );
}
