"use client";

import { Menu } from "lucide-react";
import { useState } from "react";

import { Brand, SidebarNav } from "@/components/app-sidebar";
import { InstallAppButton } from "@/components/pwa";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";

export function AppHeader() {
  const [open, setOpen] = useState(false);

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b bg-background/80 px-4 backdrop-blur md:px-8">
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetTrigger asChild>
          <Button variant="outline" size="icon" className="md:hidden" aria-label="Open menu">
            <Menu className="h-4 w-4" />
          </Button>
        </SheetTrigger>
        <SheetContent side="left" className="flex w-72 flex-col gap-6 bg-sidebar p-4">
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          <Brand />
          <SidebarNav onNavigate={() => setOpen(false)} />
        </SheetContent>
      </Sheet>

      <span className="text-sm font-semibold md:hidden">InsureGuard</span>
      <span className="hidden text-sm text-muted-foreground md:inline">
        Corporate risk cell · insurance programme
      </span>

      <div className="ml-auto flex items-center gap-2">
        <InstallAppButton />
        <ThemeToggle />
      </div>
    </header>
  );
}
