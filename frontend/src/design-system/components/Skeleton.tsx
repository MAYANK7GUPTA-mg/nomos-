import React from "react";
import { cn } from "../utils";

export interface SkeletonProps extends React.HTMLAttributes<HTMLDivElement> {
  variant?: "text" | "rectangular" | "circular";
  width?: string | number;
  height?: string | number;
  borderRadius?: string | number;
}

export const Skeleton: React.FC<SkeletonProps> = ({
  variant = "rectangular",
  width,
  height,
  borderRadius,
  className,
  style,
  ...props
}) => {
  return (
    <div
      role="status"
      aria-label="Loading content"
      className={cn("ds-skeleton", `ds-skeleton-${variant}`, className)}
      style={{
        width,
        height,
        borderRadius,
        ...style,
      }}
      {...props}
    >
      <span className="sr-only">Loading...</span>
    </div>
  );
};

export const SkeletonCard: React.FC<{ rows?: number }> = ({ rows = 3 }) => (
  <div className="ds-card ds-card-skeleton" role="status" aria-label="Loading card">
    <div className="flex justify-between items-center mb-4">
      <Skeleton height="1.25rem" width="40%" />
      <Skeleton height="1rem" width="15%" />
    </div>
    <Skeleton height="2rem" width="60%" className="mb-4" />
    <div className="space-y-2">
      {Array.from({ length: rows }).map((_, idx) => (
        <Skeleton key={idx} height="0.875rem" width={`${100 - idx * 15}%`} />
      ))}
    </div>
  </div>
);

export const SkeletonTableRows: React.FC<{ rows?: number; cols?: number }> = ({
  rows = 5,
  cols = 5,
}) => (
  <>
    {Array.from({ length: rows }).map((_, rIdx) => (
      <tr key={rIdx} className="ds-table-row ds-table-skeleton-row">
        {Array.from({ length: cols }).map((_, cIdx) => (
          <td key={cIdx} className="ds-table-cell">
            <Skeleton
              height="1rem"
              width={cIdx === 0 ? "60%" : cIdx === cols - 1 ? "40%" : "80%"}
            />
          </td>
        ))}
      </tr>
    ))}
  </>
);
