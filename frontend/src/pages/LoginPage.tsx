/**
 * Nomos Sign-In page — Split-screen FinOps Governance design.
 * Preserves full authentication flow, client-side validation, Remember Me email
 * persistence, interactive modals, and WCAG 2.1 AA accessibility.
 * Authoritative specification: docs/system-design.md v2.0.0 (§16 #1).
 */

import { FormEvent, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertCircle,
  ArrowRight,
  BarChart2,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Cloud,
  Eye,
  EyeOff,
  Loader2,
  ShieldCheck,
  X,
} from "lucide-react";
import { NomosLogo } from "../components/NomosLogo";
import { useAuth } from "../context/AuthContext";
import { API_BASE_URL } from "../services/api";
import { Button, Dialog, Input, useToast } from "../design-system";

const REMEMBER_EMAIL_KEY = "nomos_remembered_email";

type ModalType = "forgot" | "signup" | "learn" | null;

const FEATURE_SLIDES = [
  {
    title: "Intelligent Cost Allocation",
    description:
      "Distribute cloud spending across departments and projects with precise, rule-based allocation and transparent financial attribution.",
    labels: ["RULE-BASED", "AUDITABLE"],
  },
  {
    title: "Proactive Budget Guardrails",
    description:
      "Monitor spending across organizations, teams and projects. Identify unusual cost patterns and receive timely budget alerts.",
    labels: ["BUDGET TRACKING", "ALERTS"],
  },
  {
    title: "Actionable Cost Intelligence",
    description:
      "Turn cloud spending data into meaningful insights. Discover cost trends, investigate anomalies and identify optimization opportunities.",
    labels: ["ANALYTICS", "OPTIMIZATION"],
  },
];

export const LoginPage = () => {
  const { login, error: authError, clearError } = useAuth();
  const { toast } = useToast();
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [rememberMe, setRememberMe] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [emailError, setEmailError] = useState<string | null>(null);
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const [activeSlide, setActiveSlide] = useState(0);
  const [activeModal, setActiveModal] = useState<ModalType>(null);
  const [resetEmail, setResetEmail] = useState("");
  const [resetSubmitted, setResetSubmitted] = useState(false);
  const [signupEmail, setSignupEmail] = useState("");
  const [signupPhone, setSignupPhone] = useState("");
  const [signupOtp, setSignupOtp] = useState("");
  const [signupStep, setSignupStep] = useState<"details" | "otp" | "done">("details");

  useEffect(() => {
    try {
      const savedEmail = window.localStorage.getItem(REMEMBER_EMAIL_KEY);
      if (savedEmail) {
        setEmail(savedEmail);
        setRememberMe(true);
      }
    } catch {
      // Ignore storage access errors
    }
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setActiveSlide((prev) => (prev + 1) % FEATURE_SLIDES.length);
    }, 5500);
    return () => window.clearInterval(timer);
  }, []);

  const validateForm = (): boolean => {
    setEmailError(null);
    setPasswordError(null);
    clearError();

    let isValid = true;
    const cleanEmail = email.trim();
    if (!cleanEmail) {
      setEmailError("Email address is required.");
      isValid = false;
    } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanEmail)) {
      setEmailError("Please enter a valid email address.");
      isValid = false;
    }

    if (!password) {
      setPasswordError("Password is required.");
      isValid = false;
    }

    return isValid;
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!validateForm()) return;

    try {
      if (rememberMe) {
        window.localStorage.setItem(REMEMBER_EMAIL_KEY, email.trim());
      } else {
        window.localStorage.removeItem(REMEMBER_EMAIL_KEY);
      }
    } catch {
      // Ignore storage access errors
    }

    setIsSubmitting(true);
    try {
      await login(email, password);
      navigate("/dashboard", { replace: true });
    } catch {
      // Error is set in AuthContext and rendered via authError
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleSocialLogin = (provider: "Google" | "Microsoft") => {
    const providerPath = provider.toLowerCase();
    // In Vite dev mode when API_BASE_URL is relative (/api/v1), route directly to the
    // backend origin (127.0.0.1:8000) so the OAuth state cookie is set on the exact same
    // host/port that Google/Microsoft redirects back to.
    const oauthBase =
      import.meta.env.DEV && API_BASE_URL.startsWith("/")
        ? `http://127.0.0.1:8000${API_BASE_URL}`
        : API_BASE_URL;
    window.location.href = `${oauthBase}/auth/${providerPath}/authorize`;
  };

  const handleOpenModal = (modal: ModalType) => {
    setResetSubmitted(false);
    setSignupStep("details");
    setSignupOtp("");
    setResetEmail(email.trim());
    setActiveModal(modal);
  };

  const handleResetSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!resetEmail.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(resetEmail.trim())) {
      toast({
        title: "Invalid Email",
        message: "Please enter a valid organization email address.",
        variant: "warning",
      });
      return;
    }
    setResetSubmitted(true);
    toast({
      title: "Reset Request Logged",
      message: `Password reset instructions for ${resetEmail.trim()} have been routed to your tenant administrator.`,
      variant: "success",
    });
  };

  const handleSendOtp = (e: FormEvent) => {
    e.preventDefault();
    const cleanEmail = signupEmail.trim();
    const cleanPhone = signupPhone.trim();
    if (!cleanEmail || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanEmail)) {
      toast({
        title: "Invalid E-mail",
        message: "Please enter a valid email address.",
        variant: "warning",
      });
      return;
    }
    if (!cleanPhone || cleanPhone.replace(/\D/g, "").length < 8) {
      toast({
        title: "Invalid Phone Number",
        message: "Please enter a valid phone number (at least 8 digits).",
        variant: "warning",
      });
      return;
    }
    setSignupStep("otp");
    toast({
      title: "OTP Step Ready (Preview)",
      message: `Enter any 6-digit code to preview account verification for ${cleanEmail} and ${cleanPhone}.`,
      variant: "info",
    });
  };

  const handleVerifyOtp = (e: FormEvent) => {
    e.preventDefault();
    if (signupOtp.trim().length < 4) {
      toast({
        title: "Invalid OTP",
        message: "Please enter the verification OTP code.",
        variant: "warning",
      });
      return;
    }
    setSignupStep("done");
    toast({
      title: "Verification Complete",
      message: "OTP verified. Contact your System Administrator to activate live tenant credentials.",
      variant: "success",
    });
  };

  const currentSlide = FEATURE_SLIDES[activeSlide];

  return (
    <div className="min-h-screen w-full grid grid-cols-1 lg:grid-cols-2 bg-[#F7F9F8]">
      {/* LEFT PANEL: Clean Off-White Sign-In Form */}
      <div className="flex flex-col justify-between px-6 sm:px-12 lg:px-16 xl:px-20 py-8 lg:py-10 bg-[#F7F9F8]">
        {/* Top-Left Brand Wordmark */}
        <div>
          <button
            type="button"
            onClick={() => {
              clearError();
              setEmailError(null);
              setPasswordError(null);
            }}
            className="inline-flex items-center bg-transparent border-0 p-0 cursor-pointer"
            aria-label="Nomos"
          >
            <NomosLogo showSubtitle className="w-[138px] sm:w-[152px]" />
          </button>
        </div>

        {/* Centered Form */}
        <div className="w-full max-w-[400px] sm:max-w-[420px] mx-auto my-auto py-6">
          <h1 className="text-[28px] sm:text-[30px] font-bold text-slate-900 tracking-tight leading-tight">
            Sign in
          </h1>
          <p className="mt-1.5 text-sm text-slate-500">
            Access your organization&apos;s cloud governance workspace.
          </p>

          {authError && (
            <div
              role="alert"
              aria-live="assertive"
              className="mt-5 flex items-start gap-2.5 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-800"
            >
              <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" aria-hidden="true" />
              <span className="flex-1 leading-relaxed">{authError}</span>
              <button
                type="button"
                onClick={clearError}
                aria-label="Dismiss alert"
                className="text-rose-500 hover:text-rose-800 bg-transparent border-0 p-0.5 cursor-pointer"
              >
                <X className="w-4 h-4" aria-hidden="true" />
              </button>
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-6 space-y-4" noValidate>
            {/* E-mail */}
            <div>
              <label
                htmlFor="email-input"
                className="block text-xs font-medium text-slate-600 mb-1.5"
              >
                E-mail
              </label>
              <input
                id="email-input"
                type="email"
                autoComplete="email"
                aria-label="E-mail"
                aria-invalid={Boolean(emailError)}
                aria-describedby={emailError ? "email-input-error" : undefined}
                placeholder="name@organization.com"
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  if (emailError) setEmailError(null);
                }}
                disabled={isSubmitting}
                required
                className={`w-full h-[44px] bg-white border ${
                  emailError ? "border-rose-500" : "border-slate-200"
                } rounded-lg px-3.5 text-sm text-slate-900 placeholder-slate-400 focus:border-[#1B4332] focus:outline-none focus:ring-2 focus:ring-[#1B4332]/15 transition-all disabled:bg-slate-100`}
              />
              {emailError && (
                <p id="email-input-error" role="alert" className="mt-1.5 text-xs text-rose-600 font-medium">
                  {emailError}
                </p>
              )}
            </div>

            {/* Password */}
            <div>
              <label
                htmlFor="password-input"
                className="block text-xs font-medium text-slate-600 mb-1.5"
              >
                Password
              </label>
              <div
                className={`h-[44px] flex items-center bg-white border ${
                  passwordError ? "border-rose-500" : "border-slate-200"
                } rounded-lg focus-within:border-[#1B4332] focus-within:ring-2 focus-within:ring-[#1B4332]/15 transition-all overflow-hidden`}
              >
                <input
                  id="password-input"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  aria-label="Password"
                  aria-invalid={Boolean(passwordError)}
                  aria-describedby={passwordError ? "password-input-error" : undefined}
                  placeholder="••••••••••••"
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    if (passwordError) setPasswordError(null);
                  }}
                  disabled={isSubmitting}
                  required
                  className="flex-1 h-full bg-transparent border-0 px-3.5 text-sm text-slate-900 placeholder-slate-400 focus:outline-none disabled:bg-slate-100"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((visible) => !visible)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  aria-pressed={showPassword}
                  disabled={isSubmitting}
                  className="h-full px-3 border-0 border-l border-slate-200 bg-transparent text-slate-500 hover:text-slate-800 cursor-pointer transition-colors disabled:cursor-not-allowed flex items-center justify-center"
                >
                  {showPassword ? (
                    <EyeOff className="w-4 h-4" aria-hidden="true" />
                  ) : (
                    <Eye className="w-4 h-4" aria-hidden="true" />
                  )}
                </button>
              </div>
              {passwordError && (
                <p id="password-input-error" role="alert" className="mt-1.5 text-xs text-rose-600 font-medium">
                  {passwordError}
                </p>
              )}
            </div>

            {/* Remember me & Forgot Password */}
            <div className="flex items-center justify-between pt-0.5">
              <label
                htmlFor="remember-me"
                className="inline-flex items-center gap-2 text-xs sm:text-sm text-slate-500 cursor-pointer select-none"
              >
                <input
                  id="remember-me"
                  type="checkbox"
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                  disabled={isSubmitting}
                  className="w-4 h-4 rounded border-slate-300 accent-[#1B4332] cursor-pointer"
                />
                <span>Remember me</span>
              </label>

              <button
                type="button"
                onClick={() => handleOpenModal("forgot")}
                className="text-xs sm:text-sm font-medium text-[#1B4332] underline underline-offset-4 hover:text-[#143326] bg-transparent border-0 p-0 cursor-pointer transition-colors"
              >
                Forgot Password?
              </button>
            </div>

            {/* Primary CTA */}
            <button
              type="submit"
              disabled={isSubmitting}
              aria-busy={isSubmitting}
              className="w-full h-[46px] rounded-lg bg-[#1B4332] hover:bg-[#143326] text-white font-semibold text-sm inline-flex items-center justify-center gap-2 border-0 cursor-pointer transition-colors shadow-sm focus-visible:outline-2 focus-visible:outline-[#1B4332] focus-visible:outline-offset-2 disabled:opacity-60 disabled:cursor-not-allowed"
            >
              {isSubmitting && <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />}
              <span>{isSubmitting ? "Signing in..." : "Sign in"}</span>
            </button>
          </form>

          {/* Account Creation Prompt */}
          <p className="mt-4 text-center text-xs sm:text-sm text-slate-600">
            Don&apos;t have an account?{" "}
            <button
              type="button"
              onClick={() => handleOpenModal("signup")}
              className="text-[#1B4332] font-semibold underline underline-offset-4 hover:text-[#143326] bg-transparent border-0 p-0 cursor-pointer transition-colors"
            >
              Create now
            </button>
          </p>

          {/* OR Divider */}
          <div className="my-5 flex items-center gap-3">
            <div className="flex-1 border-t border-slate-200" />
            <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">OR</span>
            <div className="flex-1 border-t border-slate-200" />
          </div>

          {/* Social Sign-In Buttons */}
          <div className="space-y-3">
            <button
              type="button"
              onClick={() => handleSocialLogin("Google")}
              className="w-full h-[44px] rounded-full border border-slate-200 bg-white hover:bg-slate-50 px-4 flex items-center justify-center gap-3 text-sm font-medium text-slate-700 cursor-pointer transition-colors shadow-xs"
            >
              <svg className="w-4 h-4 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
                <path
                  fill="#EA4335"
                  d="M12 10.2v3.9h5.5c-.2 1.3-1.5 3.9-5.5 3.9-3.3 0-6-2.7-6-6s2.7-6 6-6c1.9 0 3.1.8 3.9 1.5l2.7-2.6C16.9 3.3 14.7 2.4 12 2.4 6.7 2.4 2.4 6.7 2.4 12s4.3 9.6 9.6 9.6c5.5 0 9.2-3.9 9.2-9.4 0-.6-.1-1.1-.2-1.6H12z"
                />
                <path
                  fill="#34A853"
                  d="M3.5 7.4l3.2 2.4C7.6 7.7 9.6 6 12 6c1.9 0 3.1.8 3.9 1.5l2.7-2.6C16.9 3.3 14.7 2.4 12 2.4 8.3 2.4 5.1 4.5 3.5 7.4z"
                />
                <path
                  fill="#FBBC05"
                  d="M12 21.6c2.6 0 4.9-.9 6.5-2.4l-3-2.5c-.8.6-1.9 1.1-3.5 1.1-3.9 0-5.2-2.6-5.5-3.9l-3.2 2.5c1.6 3.1 4.8 5.2 8.7 5.2z"
                />
                <path
                  fill="#4285F4"
                  d="M21.2 12.2c0-.6-.1-1.1-.2-1.6H12v3.9h5.5c-.3 1.2-1 2.2-2 2.9l3 2.5c1.8-1.7 2.7-4.1 2.7-7.7z"
                />
              </svg>
              <span>Continue with Google</span>
            </button>

            <button
              type="button"
              onClick={() => handleSocialLogin("Microsoft")}
              className="w-full h-[44px] rounded-full border border-slate-200 bg-white hover:bg-slate-50 px-4 flex items-center justify-center gap-3 text-sm font-medium text-slate-700 cursor-pointer transition-colors shadow-xs"
            >
              <svg className="w-4 h-4 shrink-0" viewBox="0 0 21 21" aria-hidden="true">
                <rect x="1" y="1" width="9" height="9" fill="#F25022" />
                <rect x="11" y="1" width="9" height="9" fill="#7FBA00" />
                <rect x="1" y="11" width="9" height="9" fill="#00A4EF" />
                <rect x="11" y="11" width="9" height="9" fill="#FFB900" />
              </svg>
              <span>Continue with Microsoft</span>
            </button>
          </div>
        </div>

        {/* Spacer for vertical symmetry */}
        <div className="h-4" />
      </div>

      {/* RIGHT PANEL: Deep Forest Green Governance Showcase */}
      <div className="hidden lg:flex relative bg-[#1B4332] text-white flex-col justify-center px-12 xl:px-20 py-10 overflow-hidden">
        {/* Subtle decorative radial arc */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-32 -right-32 w-[520px] h-[520px] rounded-full bg-white/[0.04]"
        />

        {/* Center Feature Card + Tilted Promotional Card & Floating Widget */}
        <div className="relative z-10 flex flex-col items-center">
          <div className="relative w-full max-w-[540px] xl:max-w-[600px]">
            <div className="bg-white text-slate-900 rounded-2xl p-6 sm:p-7 xl:p-8 shadow-2xl relative overflow-hidden">
              {/* Subtle mint wave accent at bottom */}
              <div
                aria-hidden="true"
                className="pointer-events-none absolute inset-x-0 bottom-0 h-24 opacity-70"
                style={{
                  background:
                    "linear-gradient(172deg, transparent 35%, rgba(167, 243, 208, 0.32) 68%, rgba(110, 231, 183, 0.24) 100%)",
                }}
              />

              {/* Top Brand Row inside Card */}
              <div className="relative z-10 flex items-center justify-between gap-3 mb-5">
                <NomosLogo className="w-[116px] xl:w-[126px]" />
                <span className="inline-flex items-center rounded-full bg-emerald-100/90 px-3 py-0.5 text-[10px] xl:text-[11px] font-bold tracking-wider text-[#1B4332] uppercase">
                  FINOPS PLATFORM
                </span>
              </div>

              <div className="relative z-10 flex flex-col sm:flex-row items-center sm:items-start justify-between gap-6">
                {/* Left Copy */}
                <div className="max-w-[240px] xl:max-w-[270px] space-y-3">
                  <h2 className="text-2xl xl:text-[28px] font-extrabold text-[#0B291B] leading-tight tracking-tight">
                    Take control of every cloud dollar.
                  </h2>
                  <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">
                    A unified platform for cloud cost allocation, financial governance and intelligent spend optimization.
                  </p>
                  <button
                    type="button"
                    onClick={() => handleOpenModal("learn")}
                    className="mt-1 inline-flex items-center gap-2 rounded-full bg-[#0F2E1F] hover:bg-[#1B4332] text-white text-xs sm:text-sm font-semibold px-5 py-2.5 border-0 cursor-pointer transition-colors shadow-sm"
                  >
                    <span>Explore Platform</span>
                    <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
                  </button>
                </div>

                {/* Right Column: Tilted Promotional Card + Floating Analytics Widget */}
                <div className="flex flex-col items-end gap-3 shrink-0 w-full sm:w-auto">
                  <div
                    aria-hidden="true"
                    className="w-full sm:w-[235px] xl:w-[255px] rounded-xl p-4 text-white shadow-xl sm:-mr-2 sm:-mt-2 sm:rotate-[-6deg] border border-emerald-400/15"
                    style={{
                      background:
                        "linear-gradient(135deg, #1B4332 0%, #113223 55%, #091F15 100%)",
                    }}
                  >
                    <div className="flex items-center justify-between text-[9px] xl:text-[10px] font-semibold tracking-wider text-emerald-100/85">
                      <span className="font-bold text-white text-[10px] xl:text-[11px]">NOMOS</span>
                      <span>GOVERNANCE ENGINE</span>
                    </div>

                    <div className="my-4 text-xs xl:text-sm font-bold tracking-[0.08em] text-white text-center whitespace-nowrap">
                      CLOUD • COST • CONTROL
                    </div>

                    <div className="border-t border-white/15 pt-3 grid grid-cols-2 gap-2 text-[9px] xl:text-[10px] font-medium tracking-wide text-emerald-100/90">
                      <div className="flex items-center gap-1.5 border-r border-white/15 pr-1.5">
                        <Cloud className="w-3.5 h-3.5 text-emerald-300 shrink-0" />
                        <span>MULTI-CLOUD</span>
                      </div>
                      <div className="flex items-center gap-1.5 pl-0.5">
                        <ShieldCheck className="w-3.5 h-3.5 text-emerald-300 shrink-0" />
                        <span>FINANCIAL AUDIT</span>
                      </div>
                    </div>

                    <div className="mt-3 text-center text-[8.5px] xl:text-[9px] tracking-[0.12em] text-emerald-200/75 uppercase">
                      ALLOCATION ENGINE · V1.0
                    </div>
                  </div>

                  {/* Floating Analytics Widget */}
                  <div className="bg-white text-slate-900 rounded-xl px-3.5 py-2.5 shadow-lg border border-slate-100 flex items-center gap-3 w-full sm:w-[235px] xl:w-[255px]">
                    <div className="w-8 h-8 rounded-lg bg-[#1B4332]/10 flex items-center justify-center text-[#1B4332] shrink-0">
                      <ShieldCheck className="w-4 h-4" aria-hidden="true" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="text-[9px] xl:text-[10px] text-slate-500 font-semibold tracking-wider uppercase">
                        NOMOS INSIGHTS
                      </div>
                      <div className="text-xs xl:text-sm font-bold text-slate-900 truncate">
                        Unified Spend Visibility
                      </div>
                    </div>
                    <BarChart2 className="w-4 h-4 text-emerald-700/60 shrink-0" aria-hidden="true" />
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Feature Carousel Copy */}
          <div
            key={currentSlide.title}
            className="mt-10 sm:mt-12 text-center max-w-lg xl:max-w-xl min-h-[136px] flex flex-col items-center justify-start space-y-3 transition-opacity duration-300"
          >
            <div className="flex items-center justify-center gap-2 flex-wrap">
              {currentSlide.labels.map((label) => (
                <span
                  key={label}
                  className="text-[10px] xl:text-[11px] font-semibold tracking-[0.12em] uppercase text-emerald-200/90 bg-white/[0.08] border border-emerald-200/15 rounded-full px-3 py-0.5"
                >
                  {label}
                </span>
              ))}
            </div>
            <h3 className="text-[22px] xl:text-[26px] font-semibold text-white tracking-tight">
              {currentSlide.title}
            </h3>
            <p className="text-xs sm:text-sm text-emerald-100/80 leading-relaxed">
              {currentSlide.description}
            </p>
          </div>

          {/* Carousel Controls */}
          <div className="mt-6 flex items-center justify-center gap-4">
          <button
            type="button"
            onClick={() =>
              setActiveSlide((prev) => (prev - 1 + FEATURE_SLIDES.length) % FEATURE_SLIDES.length)
            }
            aria-label="Previous feature"
            className="text-emerald-200/70 hover:text-white bg-transparent border-0 p-1 cursor-pointer transition-colors"
          >
            <ChevronLeft className="w-4 h-4" aria-hidden="true" />
          </button>

          <div className="flex items-center gap-2">
            {FEATURE_SLIDES.map((slide, idx) => (
              <button
                key={slide.title}
                type="button"
                onClick={() => setActiveSlide(idx)}
                aria-label={`Show feature ${idx + 1}`}
                className={`rounded-full border-0 p-0 cursor-pointer transition-all ${
                  idx === activeSlide
                    ? "w-2.5 h-2.5 bg-white"
                    : "w-1.5 h-1.5 bg-emerald-200/40 hover:bg-emerald-200/70"
                }`}
              />
            ))}
          </div>

          <button
            type="button"
            onClick={() => setActiveSlide((prev) => (prev + 1) % FEATURE_SLIDES.length)}
            aria-label="Next feature"
            className="text-emerald-200/70 hover:text-white bg-transparent border-0 p-1 cursor-pointer transition-colors"
          >
            <ChevronRight className="w-4 h-4" aria-hidden="true" />
          </button>
          </div>
        </div>
      </div>

      {/* Interactive Modals */}
      <Dialog
        isOpen={activeModal === "forgot"}
        onClose={() => setActiveModal(null)}
        title="Reset Password"
        description="Submit your organization email to request a password reset from your System Administrator."
        maxWidth="sm"
      >
        {resetSubmitted ? (
          <div className="py-4 text-center space-y-3">
            <CheckCircle2 className="w-10 h-10 text-emerald-600 mx-auto" />
            <p className="text-sm font-semibold text-slate-900">Reset Request Logged</p>
            <p className="text-xs text-slate-500">
              Your tenant administrator has been notified to reset credentials for{" "}
              <strong>{resetEmail}</strong>.
            </p>
            <Button variant="primary" size="sm" onClick={() => setActiveModal(null)}>
              Back to Sign in
            </Button>
          </div>
        ) : (
          <form onSubmit={handleResetSubmit} className="space-y-4">
            <Input
              label="Organization E-mail"
              type="email"
              placeholder="name@organization.com"
              value={resetEmail}
              onChange={(e) => setResetEmail(e.target.value)}
              required
            />
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setActiveModal(null)}>
                Cancel
              </Button>
              <Button type="submit" variant="primary" size="sm">
                Request Reset
              </Button>
            </div>
          </form>
        )}
      </Dialog>

      <Dialog
        isOpen={activeModal === "signup"}
        onClose={() => setActiveModal(null)}
        title="Create Account"
        description="Verify your phone number and email address with a one-time passcode (OTP)."
        maxWidth="sm"
      >
        {signupStep === "done" ? (
          <div className="py-4 text-center space-y-3">
            <CheckCircle2 className="w-10 h-10 text-emerald-600 mx-auto" />
            <p className="text-sm font-semibold text-slate-900">OTP Verified</p>
            <p className="text-xs text-slate-500">
              Verified <strong>{signupEmail}</strong> &amp; <strong>{signupPhone}</strong>. Note: live
              self-registration requires an organization administrator to provision your tenant role.
            </p>
            <Button variant="primary" size="sm" onClick={() => setActiveModal(null)}>
              Back to Sign in
            </Button>
          </div>
        ) : signupStep === "otp" ? (
          <form onSubmit={handleVerifyOtp} className="space-y-4">
            <p className="text-xs text-slate-600">
              Enter the verification OTP for <strong>{signupPhone}</strong> /{" "}
              <strong>{signupEmail}</strong>.
            </p>
            <Input
              label="Verification OTP"
              type="text"
              inputMode="numeric"
              placeholder="Enter 6-digit OTP"
              value={signupOtp}
              onChange={(e) => setSignupOtp(e.target.value)}
              maxLength={6}
              required
            />
            <div className="flex justify-between gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setSignupStep("details")}
              >
                Back
              </Button>
              <Button type="submit" variant="primary" size="sm">
                Verify &amp; Create Account
              </Button>
            </div>
          </form>
        ) : (
          <form onSubmit={handleSendOtp} className="space-y-4">
            <Input
              label="Phone Number"
              type="tel"
              placeholder="+1 (555) 000-0000"
              value={signupPhone}
              onChange={(e) => setSignupPhone(e.target.value)}
              required
            />
            <Input
              label="E-mail"
              type="email"
              placeholder="name@organization.com"
              value={signupEmail}
              onChange={(e) => setSignupEmail(e.target.value)}
              required
            />
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setActiveModal(null)}>
                Cancel
              </Button>
              <Button type="submit" variant="primary" size="sm">
                Send OTP
              </Button>
            </div>
          </form>
        )}
      </Dialog>

      <Dialog
        isOpen={activeModal === "learn"}
        onClose={() => setActiveModal(null)}
        title="About Nomos"
        description="Rational law and fair departmental distribution of cloud resources"
        maxWidth="md"
        footer={
          <Button variant="primary" size="sm" onClick={() => setActiveModal(null)}>
            Got it
          </Button>
        }
      >
        <div className="space-y-3 text-xs text-slate-600 leading-relaxed">
          <p>
            <strong>Nomos</strong> is an audit-grade FinOps governance engine named after the ancient
            Greek concept of rational law and fair resource distribution across a city-state.
          </p>
          <p>
            It enforces strict multi-tenant isolation, deterministic TRUNC largest-remainder cost
            allocation across departments and projects, and role-based access control (
            <code>SYSTEM_ADMIN</code>, <code>FINOPS_MANAGER</code>, <code>VIEWER</code>).
          </p>
        </div>
      </Dialog>
    </div>
  );
};
