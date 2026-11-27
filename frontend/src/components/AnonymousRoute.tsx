/**
 * Anonymous Route guard preventing authenticated users from revisiting /login.
 * Redirects authenticated callers to /dashboard.
 */

import { ReactNode } from "react";
import { Navigate, Outlet } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

interface AnonymousRouteProps {
  children?: ReactNode;
}

export const AnonymousRoute = ({ children }: AnonymousRouteProps) => {
  const { isAuthenticated } = useAuth();

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />;
  }

  return children ? <>{children}</> : <Outlet />;
};
