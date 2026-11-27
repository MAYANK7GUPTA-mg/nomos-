/**
 * 404 Not Found fallback page.
 * Enterprise FinOps Design System.
 */

import React from "react";
import { Link } from "react-router-dom";
import { Compass, ArrowLeft } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { Card, CardContent, Badge, Button } from "../design-system";

export const NotFoundPage: React.FC = () => {
  const { isAuthenticated } = useAuth();

  return (
    <div
      className="not-found-container"
      style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        minHeight: "70vh",
        padding: "2rem 1rem",
      }}
    >
      <Card
        className="not-found-card"
        style={{
          maxWidth: "480px",
          width: "100%",
          textAlign: "center",
          padding: "1.5rem",
        }}
      >
        <CardContent>
          <div
            style={{
              width: "64px",
              height: "64px",
              borderRadius: "50%",
              background: "#eff6ff",
              color: "#2563eb",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              margin: "0 auto 1.25rem auto",
            }}
          >
            <Compass size={32} />
          </div>

          <Badge variant="neutral" className="not-found-code" style={{ marginBottom: "0.75rem", fontSize: "0.875rem", fontWeight: 700 }}>
            Error 404
          </Badge>

          <h1
            className="not-found-title"
            style={{
              fontSize: "1.5rem",
              fontWeight: 700,
              color: "#0f172a",
              margin: "0 0 0.5rem 0",
            }}
          >
            Page Not Found
          </h1>

          <p
            className="not-found-text"
            style={{
              fontSize: "0.9375rem",
              color: "#64748b",
              lineHeight: 1.5,
              margin: "0 0 1.5rem 0",
            }}
          >
            The requested page or resource could not be found within this organization tenant.
          </p>

          <Link
            to={isAuthenticated ? "/dashboard" : "/login"}
            style={{ textDecoration: "none" }}
          >
            <Button
              variant="primary"
              size="lg"
              className="btn-primary"
              icon={<ArrowLeft size={16} />}
              style={{ width: "100%" }}
            >
              {isAuthenticated ? "Return to Dashboard" : "Return to Login"}
            </Button>
          </Link>
        </CardContent>
      </Card>
    </div>
  );
};
