import React, { forwardRef, useId } from "react";
import { cn } from "../utils";

export interface TextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  error?: string | null;
  hint?: string;
  containerClassName?: string;
}

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(
  (
    {
      id: customId,
      label,
      error,
      hint,
      className,
      containerClassName,
      disabled,
      required,
      rows = 3,
      ...props
    },
    ref
  ) => {
    const generatedId = useId();
    const textareaId = customId || generatedId;
    const errorId = `${textareaId}-error`;
    const hintId = `${textareaId}-hint`;

    return (
      <div className={cn("ds-field-group", containerClassName)}>
        {label && (
          <label htmlFor={textareaId} className="ds-label">
            {label}
            {required && <span className="ds-required" aria-hidden="true"> *</span>}
          </label>
        )}
        <textarea
          ref={ref}
          id={textareaId}
          rows={rows}
          disabled={disabled}
          aria-invalid={Boolean(error)}
          aria-describedby={
            error ? errorId : hint ? hintId : undefined
          }
          className={cn("ds-textarea", error && "ds-textarea-error", className)}
          {...props}
        />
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

Textarea.displayName = "Textarea";
