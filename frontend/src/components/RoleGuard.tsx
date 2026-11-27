/**
 * RoleGuard UI component conditionally displaying elements based on caller's RBAC role.
 * Authoritative specification: docs/system-design.md v2.0.0 (§4.2).
 */

import { ReactNode } from "react";
import { useAuth } from "../context/AuthContext";
import { UserRole } from "../types/auth";

interface RoleGuardProps {
  allowedRoles: UserRole[];
  children: ReactNode;
  fallback?: ReactNode;
}

export const RoleGuard = ({
  allowedRoles,
  children,
  fallback = null,
}: RoleGuardProps) => {
  const { role } = useAuth();

  if (!role || !allowedRoles.includes(role)) {
    return <>{fallback}</>;
  }

  return <>{children}</>;
};
