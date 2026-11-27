/**
 * OAuth callback handler page.
 * Receives access_token and refresh_token from backend OAuth redirect,
 * stores them in memory, fetches user profile, and navigates to dashboard.
 */

import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Loader2, AlertCircle } from "lucide-react";
import { NomosLogo } from "../components/NomosLogo";
import { setAuthTokens } from "../services/api";
import { useAuth } from "../context/AuthContext";

export const OAuthCallbackPage = () => {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { refreshProfile } = useAuth();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const accessToken = searchParams.get("access_token");
    const refreshToken = searchParams.get("refresh_token");
    const errorParam = searchParams.get("error");
    const messageParam = searchParams.get("message");

    if (errorParam) {
      setError(
        messageParam || "Authentication failed. Please try again or contact your administrator."
      );
      return;
    }

    if (!accessToken || !refreshToken) {
      setError("Invalid OAuth callback. Missing authentication tokens.");
      return;
    }

    // Store tokens in memory and fetch user profile
    const needsOnboardingParam = searchParams.get("needs_onboarding") === "true";
    setAuthTokens(accessToken, refreshToken);
    refreshProfile()
      .then(() => {
        navigate(needsOnboardingParam ? "/onboarding" : "/dashboard", { replace: true });
      })
      .catch(() => {
        setError("Failed to load user profile. Please try signing in again.");
      });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  if (error) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F7F9F8] px-6">
        <div className="w-full max-w-md text-center space-y-5">
          <div className="inline-flex items-center mb-2">
            <NomosLogo showSubtitle className="w-[152px]" />
          </div>

          <div className="flex items-start gap-2.5 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-left">
            <AlertCircle className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" aria-hidden="true" />
            <div className="flex-1">
              <p className="text-sm font-semibold text-rose-800">Authentication Failed</p>
              <p className="mt-1 text-xs text-rose-700 leading-relaxed">{error}</p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => navigate("/login", { replace: true })}
            className="rounded-lg py-2.5 px-6 bg-[#1B4332] hover:bg-[#143326] text-white text-sm font-semibold border-0 cursor-pointer transition-colors shadow-sm"
          >
            Back to Sign in
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#F7F9F8]">
      <div className="text-center space-y-4">
        <Loader2 className="w-8 h-8 text-[#1B4332] animate-spin mx-auto" />
        <p className="text-sm text-slate-600 font-medium">Completing sign in...</p>
      </div>
    </div>
  );
};
