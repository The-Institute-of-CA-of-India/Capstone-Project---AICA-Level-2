import { createFileRoute } from "@tanstack/react-router";
import { Ribbon } from "@/components/letterhead/Ribbon";
import { DesignerCanvas } from "@/components/letterhead/DesignerCanvas";
import { DocumentCanvas } from "@/components/letterhead/DocumentCanvas";
import { RightSidebar } from "@/components/letterhead/RightSidebar";
import { LetterheadProvider, useLetterhead } from "@/lib/letterhead/context";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "Letterhead Designer" },
      {
        name: "description",
        content: "Personal letterhead and document editor for CA professionals.",
      },
    ],
  }),
  component: App,
});

function Workspace() {
  const { mode } = useLetterhead();
  return (
    <div className="flex h-screen flex-col overflow-hidden bg-background">
      <Ribbon />
      <div className="flex flex-1 overflow-hidden">
        {mode === "designer" ? <DesignerCanvas /> : <DocumentCanvas />}
        <RightSidebar />
      </div>
    </div>
  );
}


function App() {
  return (
    <LetterheadProvider>
      <Workspace />
    </LetterheadProvider>
  );
}
