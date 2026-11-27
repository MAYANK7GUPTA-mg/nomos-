import React from "react";
import { cn } from "../utils";

export type BadgeVariant =
  | "default"
  | "secondary"
  | "outline"
  | "success"
  | "warning"
  | "destructive"
  | "admin"
  | "finops"
  | "viewer"
  | "info"
  | "error"
  | "neutral";

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
  size?: "sm" | "md";
}

export const Badge: React.FC<BadgeProps> = ({
  variant = "default",
  size = "md",
  className,
  children,
  ...props
}) => {
  const normalizedVariant =
    variant === "info"
      ? "secondary"
      : variant === "error"
      ? "destructive"
      : variant === "neutral"
      ? "default"
      : variant;

  return (
    <span
      className={cn("ds-badge", `ds-badge-${normalizedVariant}`, `ds-badge-${size}`, className)}
      {...props}
    >
      {children}
    </span>
  );
};
