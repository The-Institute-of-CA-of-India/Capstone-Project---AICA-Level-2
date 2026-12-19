import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-xl text-sm font-semibold transition-all duration-150 active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50 min-h-10 px-4 py-2",
  {
    variants: {
      variant: {
        default: "bg-emerald-800 text-white shadow-sm shadow-emerald-900/20 hover:bg-emerald-700",
        accent: "bg-gradient-to-b from-amber-300 to-amber-400 text-emerald-950 shadow-sm shadow-amber-600/30 hover:from-amber-200 hover:to-amber-300",
        outline: "border border-slate-200 bg-white text-emerald-800 hover:border-emerald-300 hover:bg-emerald-50",
        ghost: "text-emerald-800 hover:bg-emerald-50",
        danger: "bg-brick-500 text-white shadow-sm shadow-brick-600/30 hover:bg-brick-600",
        chat: "border border-green-600 bg-white text-green-700 hover:bg-green-50",
        call: "bg-green-600 text-white shadow-sm shadow-green-700/30 hover:bg-green-700",
      },
      size: { default: "", sm: "min-h-8 rounded-lg px-3 text-xs", lg: "min-h-12 px-6 text-base", icon: "h-10 w-10 p-0" },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}
export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(({ className, variant, size, asChild, ...props }, ref) => {
  const Comp = asChild ? Slot : "button";
  return <Comp ref={ref} className={cn(buttonVariants({ variant, size }), className)} {...props} />;
});
Button.displayName = "Button";
