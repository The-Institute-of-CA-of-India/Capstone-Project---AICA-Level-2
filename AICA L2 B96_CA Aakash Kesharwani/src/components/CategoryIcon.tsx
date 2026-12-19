import { Building2, Calculator, Code2, DraftingCompass, GraduationCap, HardHat, Home, LayoutGrid, PieChart, PiggyBank, Scale, Sparkles, Sprout, Stethoscope, TrendingUp, Zap, type LucideIcon } from "lucide-react";

const ICONS: Record<string, LucideIcon> = { Building2, Calculator, Code2, DraftingCompass, GraduationCap, HardHat, Home, LayoutGrid, PieChart, PiggyBank, Scale, Sparkles, Sprout, Stethoscope, TrendingUp, Zap };

export default function CategoryIcon({ name, size = 18, className }: { name: string; size?: number; className?: string }) {
  const I = ICONS[name] ?? Sparkles;
  return <I size={size} className={className} />;
}
