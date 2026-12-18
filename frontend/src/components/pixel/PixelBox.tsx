import type { HTMLAttributes, ReactNode } from "react";

export type PixelBoxVariant =
  | "default"
  | "subtle"
  | "gold"
  | "parchment"
  | "wood"
  | "leather"
  | "stage"
  | "story";

interface PixelBoxProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode;
  variant?: PixelBoxVariant;
}

const VARIANT_CLASS: Record<PixelBoxVariant, string> = {
  default: "pixel-box",
  subtle: "pixel-box-subtle",
  gold: "pixel-box-gold",
  parchment: "pixel-box-parchment",
  wood: "pixel-box-wood",
  leather: "pixel-box-leather",
  stage: "pixel-box-stage",
  story: "pixel-box-story",
};

export function PixelBox({
  children,
  variant = "default",
  className = "",
  ...rest
}: PixelBoxProps) {
  return (
    <div className={`${VARIANT_CLASS[variant]} ${className}`} {...rest}>
      {children}
    </div>
  );
}
