import React, { forwardRef, useId } from "react";
import { cn } from "../utils";

export interface SelectOption {
  value: string | number;
  label: string;
  disabled?: boolean;
}

export interface SelectProps extends React.SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
  error?: string | null;
  hint?: string;
  options?: SelectOption[];
  containerClassName?: string;
}

export const Select = forwardRef<HTMLSelectElement, SelectProps>(
  (
    {
      id: customId,
      label,
      error,
      hint,
      options,
      children,
      className,
      containerClassName,
      disabled,
      required,
      style,
      ...props
    },
    ref
  ) => {
    const generatedId = useId();
    const selectId = customId || generatedId;
    const errorId = `${selectId}-error`;
    const hintId = `${selectId}-hint`;

    return (
      <div className={cn("ds-field-group", containerClassName)}>
        {label && (
          <label htmlFor={selectId} className="ds-label">
            {label}
            {required && <span className="ds-required" aria-hidden="true"> *</span>}
          </label>
        )}
        <div className="ds-select-wrapper">
          <select
            ref={ref}
            id={selectId}
            disabled={disabled}
            aria-invalid={Boolean(error)}
            aria-describedby={
              error ? errorId : hint ? hintId : undefined
            }
            className={cn("ds-select", error && "ds-select-error", className)}
            style={style}
            {...props}
          >
            {options
              ? options.map((opt) => (
                  <option key={opt.value} value={opt.value} disabled={opt.disabled}>
                    {opt.label}
                  </option>
                ))
              : children}
          </select>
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

Select.displayName = "Select";
