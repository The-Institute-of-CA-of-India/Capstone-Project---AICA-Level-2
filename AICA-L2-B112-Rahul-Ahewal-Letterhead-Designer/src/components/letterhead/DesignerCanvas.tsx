import { useLetterhead } from "@/lib/letterhead/context";
import { LetterheadPage } from "./LetterheadPage";

export function DesignerCanvas() {
  const { template, select, headerLocked, footerLocked } = useLetterhead();

  return (
    <div
      className="flex flex-1 flex-col overflow-auto bg-surface-muted p-8"
      onClick={() => select(null)}


    >
      <div className="mx-auto flex justify-center">
        <LetterheadPage
          template={template}
          headerLocked={headerLocked}
          footerLocked={footerLocked}
        >
          <div className="flex h-[120mm] items-center justify-center rounded-md border border-dashed border-border/60 text-sm text-muted-foreground">
            Document body area (edited in Document Editor mode)
          </div>
        </LetterheadPage>
      </div>
    </div>
  );
}
