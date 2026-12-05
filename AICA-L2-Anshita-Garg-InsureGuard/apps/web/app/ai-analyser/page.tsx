import { redirect } from "next/navigation";

/** Old address of the AI Analyser; kept so existing links still work. */
export default function Page() {
  redirect("/analyser");
}
