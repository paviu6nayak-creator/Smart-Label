import { useState } from "react";
import { ArrowRight, CheckCircle2, Eye, EyeOff, KeyRound, Leaf, Mail, Sparkles } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import "./LoginPage.css";

const DEMO_EMAIL = "inspector@smartlabel.in";
const DEMO_PASS = "SmartLabel@2026";

export default function LoginPage({ onSuccess }) {
  const { signIn, createAccount, continueAsGuest, signInWithPlaceholder } = useAuth();
  const [mode, setMode] = useState("signin"); // "signin" | "signup"
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [remember, setRemember] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const switchMode = (nextMode) => {
    setMode(nextMode);
    setError("");
    setNotice("");
  };

  const quickFillDemo = () => {
    setMode("signin");
    setEmail(DEMO_EMAIL);
    setPassword(DEMO_PASS);
    setError("");
    setNotice("Demo inspector credentials filled. Click Sign in to continue.");
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    setError("");
    setNotice("");

    const cleanEmail = email.trim();
    if (mode === "signup" && fullName.trim().length < 2) {
      setError("Please enter your full name (at least 2 characters).");
      return;
    }
    if (!cleanEmail || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanEmail)) {
      setError("Please enter a valid email address.");
      return;
    }
    if (password.length < 6) {
      setError("Password must be at least 6 characters.");
      return;
    }

    const nextUser =
      mode === "signup"
        ? createAccount({ fullName, email: cleanEmail, remember })
        : signIn({ email: cleanEmail, remember });
    onSuccess?.(nextUser);
  };

  const handleGuest = () => {
    const nextUser = continueAsGuest();
    onSuccess?.(nextUser);
  };

  const handlePlaceholderAuth = (providerName) => {
    setError("");
    const nextUser = signInWithPlaceholder(providerName, email);
    onSuccess?.(nextUser);
  };

  return (
    <div className="login-shell">
      <aside className="login-left" aria-label="Smart-Label Audit Overview">
        <div className="login-left-inner">
          <div className="login-brand">
            <Leaf size={32} aria-hidden="true" />
            <span className="login-brand-name">Smart Product Verification System</span>
          </div>

          <span className="login-pill">FSSAI · LEGAL METROLOGY</span>

          <h1 className="login-headline">
            Inspect Indian food labels with speed and precision.
          </h1>
          <p className="login-lead">
            Scan barcodes, run local OCR on multi-panel photos, and verify every FSSAI &amp; Legal Metrology declaration in seconds.
          </p>

          <div className="login-preview-card" aria-label="Sample label audit preview">
            <span className="scan-beam" aria-hidden="true" />
            <div className="preview-top">
              <div>
                <span className="preview-label">Sample Inspection</span>
                <h2 className="preview-title">Whole Wheat Digestive Biscuits</h2>
              </div>
              <span className="veg-mark" title="Vegetarian symbol" aria-label="Vegetarian symbol">
                <span className="veg-dot" />
              </span>
            </div>

            <div className="preview-meta">
              <span className="mono-id">EAN 8901058000290</span>
              <span className="detected-badge">
                <CheckCircle2 size={12} />
                Verified
              </span>
            </div>

            <div className="preview-rows">
              <div className="preview-row">
                <span>MRP (Incl. of all taxes)</span>
                <span className="mono-val">₹ 40.00</span>
                <span className="detected-badge badge-step-1">
                  <CheckCircle2 size={12} />
                  Detected
                </span>
              </div>
              <div className="preview-row">
                <span>FSSAI Lic. No.</span>
                <span className="mono-val">10012011000168</span>
                <span className="detected-badge badge-step-2">
                  <CheckCircle2 size={12} />
                  Detected
                </span>
              </div>
              <div className="preview-row">
                <span>Allergen Declaration</span>
                <span className="mono-val">Wheat, Milk</span>
                <span className="detected-badge badge-step-3">
                  <CheckCircle2 size={12} />
                  Detected
                </span>
              </div>
            </div>
          </div>
        </div>
      </aside>

      <main className="login-right">
        <section className="auth-card" aria-label="Authentication">
          <div className="auth-toggle" role="tablist" aria-label="Authentication mode">
            <button
              type="button"
              role="tab"
              aria-selected={mode === "signin"}
              className={`auth-tab ${mode === "signin" ? "active" : ""}`}
              onClick={() => switchMode("signin")}
            >
              Sign in
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === "signup"}
              className={`auth-tab ${mode === "signup" ? "active" : ""}`}
              onClick={() => switchMode("signup")}
            >
              Create account
            </button>
          </div>

          <div className="auth-header">
            <h2>{mode === "signin" ? "Inspector Sign in" : "Create Inspector Account"}</h2>
            <p>
              {mode === "signin"
                ? "Sign in to your label verification desk or launch the demo workspace."
                : "Set up your local inspector profile with your name, email, and password."}
            </p>
          </div>

          <form className="auth-form" onSubmit={handleSubmit} noValidate>
            {mode === "signup" && (
              <div className="field-group">
                <label htmlFor="auth-fullname">Full Name</label>
                <input
                  id="auth-fullname"
                  type="text"
                  autoComplete="name"
                  placeholder="Ananya Rao"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                />
              </div>
            )}

            <div className="field-group">
              <label htmlFor="auth-email">Email address</label>
              <input
                id="auth-email"
                type="email"
                autoComplete="email"
                placeholder="inspector@smartlabel.in"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>

            <div className="field-group">
              <div className="label-row">
                <label htmlFor="auth-password">Password</label>
                <button
                  type="button"
                  className="inline-action-btn"
                  onClick={quickFillDemo}
                >
                  <Sparkles size={13} />
                  Quick Fill Demo
                </button>
              </div>
              <div className="password-wrap">
                <input
                  id="auth-password"
                  type={showPassword ? "text" : "password"}
                  autoComplete={mode === "signin" ? "current-password" : "new-password"}
                  placeholder="Enter at least 6 characters"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
                <button
                  type="button"
                  className="eye-btn"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  onClick={() => setShowPassword((prev) => !prev)}
                >
                  {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
                </button>
              </div>
            </div>

            <div className="remember-row">
              <label className="checkbox-label">
                <input
                  type="checkbox"
                  checked={remember}
                  onChange={(e) => setRemember(e.target.checked)}
                />
                <span>Remember me on this device</span>
              </label>
            </div>

            {error && (
              <div className="auth-feedback error" role="alert">
                {error}
              </div>
            )}
            {notice && !error && (
              <div className="auth-feedback notice" role="status">
                {notice}
              </div>
            )}

            <button type="submit" className="btn-primary-violet">
              {mode === "signin" ? "Sign in as Inspector" : "Create Account & Continue"}
              <ArrowRight size={17} />
            </button>
          </form>

          <button type="button" className="btn-guest-green" onClick={handleGuest}>
            Continue as Guest (Demo Workspace) →
          </button>

          <div className="auth-divider">
            <span>or continue with</span>
          </div>

          <div className="provider-row">
            <button
              type="button"
              className="btn-outline-provider"
              onClick={() => handlePlaceholderAuth("Google")}
            >
              <KeyRound size={15} />
              Continue with Google
            </button>
            <button
              type="button"
              className="btn-outline-provider"
              onClick={() => handlePlaceholderAuth("Magic Link")}
            >
              <Mail size={15} />
              Email magic link
            </button>
          </div>
        </section>
      </main>
    </div>
  );
}
