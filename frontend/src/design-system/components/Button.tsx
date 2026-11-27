import React, { forwardRef } from "react";
import { Loader2 } from "lucide-react";
import { cn } from "../utils";

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "outline" | "ghost" | "destructive" | "danger" | "link";
  size?: "sm" | "md" | "lg" | "icon";
  isLoading?: boolean;
  loading?: boolean;
  leftIcon?: React.ReactNode;
  rightIcon?: React.ReactNode;
  icon?: React.ReactNode;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      className,
      variant = "primary",
      size = "md",
      isLoading = false,
      loading,
      leftIcon,
      rightIcon,
      icon,
      disabled,
      children,
      ...props
    },
    ref
  ) => {
    const isActuallyLoading = loading ?? isLoading;
    const actualVariant = variant === "danger" ? "destructive" : variant;
    const effectiveLeftIcon = leftIcon ?? icon;

    return (
      <button
        ref={ref}
        disabled={disabled || isActuallyLoading}
        aria-busy={isActuallyLoading}
        className={cn(
          "ds-btn",
          `ds-btn-${actualVariant}`,
          `ds-btn-${size}`,
          isActuallyLoading && "ds-btn-loading",
          className
        )}
        {...props}
      >
        {isActuallyLoading ? (
          <Loader2 className="ds-btn-spinner animate-spin" aria-hidden="true" />
        ) : (
          effectiveLeftIcon && <span className="ds-btn-icon-left">{effectiveLeftIcon}</span>
        )}
        <span className="ds-btn-text">{children}</span>
        {!isActuallyLoading && rightIcon && <span className="ds-btn-icon-right">{rightIcon}</span>}
      </button>
    );
  }
);

Button.displayName = "Button";
