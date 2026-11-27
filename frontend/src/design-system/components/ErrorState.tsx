import React from "react";
import { AlertCircle, RotateCcw } from "lucide-react";
import { Button } from "./Button";
import { cn } from "../utils";

export interface ErrorStateProps extends React.HTMLAttributes<HTMLDivElement> {
  title?: string;
  message: string;
  onRetry?: () => void;
  action?: React.ReactNode;
}

export const ErrorState: React.FC<ErrorStateProps> = ({
  title = "Failed to load data",
  message,
  onRetry,
  action,
  className,
  ...props
}) => {
  return (
    <div className={cn("ds-error-state", className)} role="alert" {...props}>
      <div className="ds-error-state-icon" aria-hidden="true">
        <AlertCircle className="w-10 h-10 text-rose-500" />
      </div>
      <h3 className="ds-error-state-title">{title}</h3>
      <p className="ds-error-state-desc">{message}</p>
      <div className="ds-error-state-actions">
        {onRetry && (
          <Button
            variant="outline"
            size="sm"
            onClick={onRetry}
            leftIcon={<RotateCcw className="w-4 h-4" />}
          >
            Try Again
          </Button>
        )}
        {action}
      </div>
    </div>
  );
};
