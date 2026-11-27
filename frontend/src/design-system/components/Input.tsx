import React, { forwardRef, useId } from "react";
import { cn } from "../utils";

export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string | null;
  hint?: string;
  leftIcon?: React.ReactNode;
  rightIcon?: React.ReactNode;
  rightAdornment?: React.ReactNode;
  containerClassName?: string;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  (
    {
      id: customId,
      label,
      error,
      hint,
      leftIcon,
      rightIcon,
      rightAdornment,
      className,
      containerClassName,
      disabled,
      required,
      ...props
    },
    ref
  ) => {
    const generatedId = useId();
    const inputId = customId || generatedId;
    const errorId = `${inputId}-error`;
    const hintId = `${inputId}-hint`;

    return (
      <div className={cn("ds-field-group", containerClassName)}>
        {label && (
          <label htmlFor={inputId} className="ds-label">
            {label}
            {required && <span className="ds-required" aria-hidden="true"> *</span>}
          </label>
        )}
        <div className="ds-input-wrapper">
          {leftIcon && <span className="ds-input-icon ds-input-icon-left">{leftIcon}</span>}
          <input
            ref={ref}
            id={inputId}
            disabled={disabled}
            aria-invalid={Boolean(error)}
            aria-describedby={
              error ? errorId : hint ? hintId : undefined
            }
            className={cn(
              "ds-input",
              error && "ds-input-error",
              leftIcon && "ds-input-has-left-icon",
              (rightIcon || rightAdornment) && "ds-input-has-right-icon",
              className
            )}
            {...props}
          />
          {rightIcon && <span className="ds-input-icon ds-input-icon-right">{rightIcon}</span>}
          {rightAdornment && <span className="ds-input-icon ds-input-icon-right ds-input-adornment">{rightAdornment}</span>}
        </div>
        {error ? (
          <p id={errorId} className="ds-error-text" role="alert">
            {error}
          </p>
        ) : hint ? (
          <p id={hintId} className="ds-hint-text">
            {hint}
          </p>
        ) : null}
      </div>
    );
  }
);

Input.displayName = "Input";
