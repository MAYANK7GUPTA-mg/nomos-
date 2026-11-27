import React from "react";
import { cn } from "../utils";

export interface PageHeaderProps extends React.HTMLAttributes<HTMLDivElement> {
  title: string;
  subtitle?: React.ReactNode;
  tag?: string;
  actions?: React.ReactNode;
}

export const PageHeader: React.FC<PageHeaderProps> = ({
  title,
  subtitle,
  tag,
  actions,
  className,
  ...props
}) => {
  return (
    <header className={cn("ds-page-header", className)} {...props}>
      <div className="ds-page-header-content">
        {tag && <span className="ds-page-header-tag">{tag}</span>}
        <h1 className="ds-page-header-title">{title}</h1>
        {subtitle && <div className="ds-page-header-subtitle">{subtitle}</div>}
      </div>
      {actions && <div className="ds-page-header-actions">{actions}</div>}
    </header>
  );
};
