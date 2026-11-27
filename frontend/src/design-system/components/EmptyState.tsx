import React from "react";
import { Inbox } from "lucide-react";
import { cn } from "../utils";

export interface EmptyStateProps extends React.HTMLAttributes<HTMLDivElement> {
  icon?: React.ReactNode;
  title: string;
  description?: string;
  action?: React.ReactNode;
}

export const EmptyState: React.FC<EmptyStateProps> = ({
  icon,
  title,
  description,
  action,
  className,
  ...props
}) => {
  return (
    <div className={cn("ds-empty-state", className)} role="status" {...props}>
      <div className="ds-empty-state-icon" aria-hidden="true">
        {icon || <Inbox className="w-10 h-10 text-slate-400" />}
      </div>
      <h3 className="ds-empty-state-title">{title}</h3>
      {description && <p className="ds-empty-state-desc">{description}</p>}
      {action && <div className="ds-empty-state-action">{action}</div>}
    </div>
  );
};
