import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Activity, Moon, Sun, UserPlus } from "lucide-react";
import { extractApiErrorMessage } from "../api/client";
import { AlertBanner } from "../components/common/AlertBanner";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";

export const RegisterPage: React.FC = () => {
  const { register } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState("");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await register({
        email,
        username,
        password,
        full_name: fullName,
      });
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="iridescent-backdrop relative flex min-h-screen items-center justify-center px-4 py-10">
      <button
        type="button"
        onClick={toggleTheme}
        aria-label="Toggle theme"
        className="btn-pearl-secondary fixed right-5 top-5 p-2.5"
      >
        {theme === "dark" ? (
          <Sun className="h-4 w-4 text-[#EBDCC4]" />
        ) : (
          <Moon className="h-4 w-4 text-[#343A40]" />
        )}
      </button>

      <div className="glass-panel-strong w-full max-w-md rounded-3xl p-8">
        <Link to="/" className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-[#B8E8F2] via-[#D5C9F5] to-[#F2D5E5] text-[#20252B] shadow-sm">
            <Activity className="h-5 w-5" />
          </div>
          <div>
            <span className="block text-base font-bold tracking-tight text-[var(--text-primary)]">
              The Logic Detective
            </span>
            <span className="text-[11px] text-[var(--text-secondary)]">
              EEE &amp; Digital Verification Suite
            </span>
          </div>
        </Link>

        <h1 className="text-xl font-bold tracking-tight text-[var(--text-primary)]">
          Create your account
        </h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Start designing digital logic and electrical systems in one workspace.
        </p>

        {error && (
          <div className="mt-4">
            <AlertBanner
              variant="error"
              message={error}
              onDismiss={() => setError(null)}
            />
          </div>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-6 space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-semibold text-[var(--text-secondary)]">
              Full Name
            </label>
            <input
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Ada Lovelace"
              className="pearl-input w-full px-3.5 py-2.5 text-sm"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-[var(--text-secondary)]">
              Username
            </label>
            <input
              type="text"
              required
              minLength={3}
              maxLength={50}
              pattern="[a-zA-Z0-9_.\-]+"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="logic_engineer"
              className="pearl-input w-full px-3.5 py-2.5 text-sm"
            />
            <p className="mt-1 text-[11px] text-[var(--text-muted)]">
              3–50 characters: letters, numbers, dots, underscores, or hyphens.
            </p>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-[var(--text-secondary)]">
              Email Address
            </label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="engineer@example.com"
              className="pearl-input w-full px-3.5 py-2.5 text-sm"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-[var(--text-secondary)]">
              Password (min 8 characters)
            </label>
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="pearl-input w-full px-3.5 py-2.5 text-sm"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="btn-pearl-primary flex w-full items-center justify-center gap-2 px-4 py-2.5 text-sm font-semibold disabled:opacity-50"
          >
            <UserPlus className="h-4 w-4" />
            {loading ? "Creating account..." : "Create Account"}
          </button>
        </form>

        <p className="mt-6 text-center text-sm text-[var(--text-secondary)]">
          Already have an account?{" "}
          <Link
            to="/login"
            className="font-semibold text-[#2C7A94] hover:underline dark:text-[#B8E8F2]"
          >
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
};
