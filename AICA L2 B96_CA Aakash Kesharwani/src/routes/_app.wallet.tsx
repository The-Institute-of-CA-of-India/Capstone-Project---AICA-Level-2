import { createFileRoute } from "@tanstack/react-router";
import WalletPage from "@/views/WalletPage";

export const Route = createFileRoute("/_app/wallet")({
  head: () => ({ meta: [
    { title: "Wallet — IndianExpert.com" },
    { name: "description", content: "Review your IndianExpert.com demo balance and simulated consultation transactions." },
    { property: "og:title", content: "Wallet — IndianExpert.com" },
    { property: "og:description", content: "Review your IndianExpert.com demo balance and simulated consultation transactions." },
    { property: "og:type", content: "website" },
    { name: "twitter:card", content: "summary" },
  ] }),
  component: WalletPage,
});
