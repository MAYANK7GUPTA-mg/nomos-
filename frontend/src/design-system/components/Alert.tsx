import React from "react";
import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from "lucide-react";
import { cn } from "../utils";

export interface AlertProps extends React.HTMLAttributes<HTMLDivElement> {
  variant?: "info" | "success" | "warning" | "destructive" | "error";
  title?: string;
  onDismiss?: () => void;
  dismissible?: boolean;
  icon?: React.ReactNode;
}

export const Alert: React.FC<AlertProps> = ({
  variant = "info",
  title,
  children,
  onDismiss,
  dismissible,
  icon,
  className,
  ...props
}) => {
  const actualVariant = variant === "error" ? "destructive" : variant;
  const isDismissible = dismissible || Boolean(onDismiss);

  const getDefaultIcon = () => {
    switch (actualVariant) {
      case "success":
        return <CheckCircle2 className="ds-alert-icon" aria-hidden="true" />;
      case "warning":
        return <AlertTriangle className="ds-alert-icon" aria-hidden="true" />;
      case "destructive":
        return <AlertCircle className="ds-alert-icon" aria-hidden="true" />;
      case "info":
      default:
        return <Info className="ds-alert-icon" aria-hidden="true" />;
    }
  };

  return (
    <div
      role={actualVariant === "destructive" ? "alert" : "status"}
      aria-live={actualVariant === "destructive" ? "assertive" : "polite"}
      className={cn("ds-alert", `ds-alert-${actualVariant}`, className)}
      {...props}
    >
      <div className="ds-alert-icon-wrapper">{icon || getDefaultIcon()}</div>
      <div className="ds-alert-content">
        {title && <h4 className="ds-alert-title">{title}</h4>}
        {children && <div className="ds-alert-desc">{children}</div>}
      </div>
      {isDismissible && onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          className="ds-alert-close"
          aria-label="Dismiss alert"
        >
          <X size={16} aria-hidden="true" />
        </button>
      )}
    </div>
  );
};
