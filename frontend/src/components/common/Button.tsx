import type { ButtonHTMLAttributes } from "react";

type Variant = "primary" | "secondary" | "ghost";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
}

const variantClasses: Record<Variant, string> = {
  primary: "bg-accent text-accent-foreground hover:bg-accent/90 disabled:bg-accent/40",
  secondary:
    "bg-surface text-text-primary border border-border hover:bg-surface-elevated disabled:text-text-muted disabled:hover:bg-surface",
  ghost: "bg-transparent text-text-secondary hover:text-text-primary hover:bg-surface-elevated disabled:text-text-muted",
};

export function Button({ variant = "primary", className = "", ...props }: ButtonProps) {
  return (
    <button
      // Phase 8: "Button press, 120ms, 1px translateY". Tailwind v4's
      // translate-y-* utilities animate the standalone CSS `translate`
      // property, not `transform` (confirmed against the built CSS, not
      // assumed -- naming `transform` here compiled fine and looked
      // plausible but the shift happened instantly, un-transitioned,
      // because the property that actually changes was never listed).
      // Neutralised automatically under prefers-reduced-motion (index.css's
      // global transition-duration override) -- the 1px shift still
      // happens on press, just instantly instead of animated.
      className={`min-h-11 px-5 py-2.5 rounded-lg font-medium text-sm transition-[color,background-color,translate] duration-[120ms] active:translate-y-px disabled:cursor-not-allowed disabled:active:translate-y-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-background ${variantClasses[variant]} ${className}`}
      {...props}
    />
  );
}
