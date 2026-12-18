import type { ButtonHTMLAttributes, ReactNode } from "react";

interface PixelButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  children: ReactNode;
  variant?: "primary" | "secondary" | "danger" | "ghost";
  size?: "sm" | "md";
}

export function PixelButton({
  children,
  variant = "secondary",
  size = "md",
  className = "",
  ...rest
}: PixelButtonProps) {
  const colors = {
    primary: "pixel-btn-primary",
    secondary: "bg-px-panel-alt text-px-text hover:brightness-95",
    danger: "bg-px-danger text-white font-bold",
    ghost: "bg-transparent text-px-muted hover:text-px-text hover:bg-px-panel-alt/70",
  }[variant];

  const padding = size === "sm" ? "px-2.5 py-1 text-xs" : "px-3.5 py-2 text-sm";

  return (
    <button
      className={`pixel-btn inline-flex items-center justify-center gap-1.5 disabled:opacity-45 disabled:cursor-not-allowed ${colors} ${padding} ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
}
