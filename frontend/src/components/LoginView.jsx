import React, { useState, useEffect } from 'react';
import { 
  Waves, 
  Lock, 
  Mail, 
  Eye, 
  EyeOff, 
  User, 
  Building2, 
  ArrowRight, 
  AlertCircle, 
  CheckCircle2, 
  Compass,
  Database,
  Sparkles
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';

export default function LoginView() {
  const { login, register } = useAuth();

  // Mode: 'login' | 'register' | 'forgot'
  const [mode, setMode] = useState('login');
  const [hasUsers, setHasUsers] = useState(true);
  const [isCheckingStatus, setIsCheckingStatus] = useState(true);

  // Form Fields
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [institution, setInstitution] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  // Status & Feedback
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState(null);
  const [successMessage, setSuccessMessage] = useState(null);

  // Check whether any users currently exist on startup
  useEffect(() => {
    const checkStatus = async () => {
      try {
        const res = await api.getAuthStatus();
        if (res && res.has_users === false) {
          setHasUsers(false);
          setMode('register'); // Automatically prompt for first administrator setup
        } else {
          setHasUsers(true);
        }
      } catch {
        // Fallback: default to login
        setHasUsers(true);
      } finally {
        setIsCheckingStatus(false);
      }
    };
    checkStatus();
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErrorMessage(null);
    setSuccessMessage(null);
    setIsSubmitting(true);

    try {
      if (mode === 'login') {
        if (!email.trim() || !password) {
          throw new Error('Please provide both email and password.');
        }
        await login(email.trim(), password);
      } else if (mode === 'register') {
        if (!email.trim() || !password) {
          throw new Error('Please fill in all required fields.');
        }
        if (password.length < 8) {
          throw new Error('Password must be at least 8 characters long.');
        }
        await register({
          email: email.trim(),
          password,
          full_name: fullName.trim() || undefined,
          institution: institution.trim() || undefined,
          role: hasUsers ? 'researcher' : 'admin',
        });
      } else if (mode === 'forgot') {
        if (!email.trim()) {
          throw new Error('Please enter your registered email address.');
        }
        const res = await api.forgotPassword(email.trim());
        setSuccessMessage(
          res.reset_token
            ? `Password reset token generated: ${res.reset_token.substring(0, 20)}... Instructions logged.`
            : 'If your email is registered, recovery instructions have been dispatched.'
        );
      }
    } catch (err) {
      let msg = 'Authentication failed. Please verify your credentials.';
      if (err.response) {
        if (err.response.status === 401) {
          msg = 'Invalid email address or password. Please verify and try again.';
        } else if (err.response.status === 404) {
          msg = 'Authentication endpoint not found (404). Please ensure the backend server is running and proxy is active.';
        } else if (err.response.status === 422) {
          const detail = err.response.data?.detail;
          if (Array.isArray(detail)) {
            msg = detail.map((d) => d.msg || d.message || JSON.stringify(d)).join('. ');
          } else {
            msg = typeof detail === 'string' ? detail : 'Invalid request format. Please check your inputs.';
          }
        } else if (err.response.status >= 500) {
          msg = err.response.data?.detail
            || `Server error (${err.response.status}): The backend encountered an unexpected error. Please restart the backend server and try again.`;
        } else {
          msg = err.response.data?.detail || err.message || msg;
        }
      } else if (err.request) {
        msg = 'Unable to connect to the backend server. Please verify the API server is running on port 8000.';
      } else {
        msg = err.message || msg;
      }
      setErrorMessage(msg);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 flex flex-col justify-center items-center px-4 relative overflow-hidden select-none">
      {/* Background Decorative Ocean Gradients */}
      <div className="absolute top-1/4 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[600px] h-[600px] bg-cyan-900/10 rounded-full blur-3xl pointer-events-none" />
      <div className="absolute bottom-10 right-10 w-[400px] h-[400px] bg-teal-900/10 rounded-full blur-3xl pointer-events-none" />

      {/* Main Authentication Card */}
      <div className="w-full max-w-md bg-slate-900/90 border border-slate-800 rounded-2xl shadow-2xl backdrop-blur-xl p-8 relative z-10 animate-fadeIn">
        {/* Platform Header Branding */}
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center p-3 rounded-2xl bg-cyan-950/80 border border-cyan-800/80 text-cyan-400 mb-4 shadow-inner shadow-cyan-500/20">
            <Waves className="w-7 h-7" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-white flex items-center justify-center space-x-1.5 font-mono">
            <span>OceanBio</span>
            <span className="text-cyan-400">.AI</span>
          </h1>
          <p className="text-xs text-slate-400 mt-2 font-medium tracking-wide max-w-xs mx-auto">
            Unified Oceanographic, Fisheries &amp; Biodiversity Intelligence Platform
          </p>
        </div>

        {/* Initial Administrator Setup Alert */}
        {!hasUsers && mode === 'register' && !isCheckingStatus && (
          <div className="mb-6 p-3.5 rounded-xl bg-cyan-950/40 border border-cyan-800/70 text-cyan-300 text-xs flex items-start space-x-2.5">
            <Sparkles className="w-4 h-4 flex-shrink-0 mt-0.5 text-cyan-400" />
            <div>
              <span className="font-semibold text-white">Initial Administrator Setup:</span> No user accounts exist on the platform yet. Register now to initialize your administrator credentials.
            </div>
          </div>
        )}

        {/* Mode Selector Tabs (when users exist) */}
        {hasUsers && mode !== 'forgot' && (
          <div className="flex border-b border-slate-800 mb-6">
            <button
              type="button"
              onClick={() => {
                setMode('login');
                setErrorMessage(null);
                setSuccessMessage(null);
              }}
              className={`flex-1 pb-3 text-xs font-semibold tracking-wider transition-colors uppercase font-mono ${
                mode === 'login'
                  ? 'text-cyan-400 border-b-2 border-cyan-400'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register');
                setErrorMessage(null);
                setSuccessMessage(null);
              }}
              className={`flex-1 pb-3 text-xs font-semibold tracking-wider transition-colors uppercase font-mono ${
                mode === 'register'
                  ? 'text-cyan-400 border-b-2 border-cyan-400'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Register Researcher
            </button>
          </div>
        )}

        {/* Feedback Alerts */}
        {errorMessage && (
          <div className="mb-5 p-3 rounded-xl bg-red-950/40 border border-red-800/80 text-red-300 text-xs flex items-start space-x-2 animate-fadeIn">
            <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
            <span>{errorMessage}</span>
          </div>
        )}

        {successMessage && (
          <div className="mb-5 p-3 rounded-xl bg-emerald-950/40 border border-emerald-800/80 text-emerald-300 text-xs flex items-start space-x-2 animate-fadeIn">
            <CheckCircle2 className="w-4 h-4 flex-shrink-0 mt-0.5" />
            <span>{successMessage}</span>
          </div>
        )}

        {/* Authentication Form */}
        <form onSubmit={handleSubmit} className="space-y-4">
          {/* Full Name Field (Register Mode Only) */}
          {mode === 'register' && (
            <div>
              <label className="block text-xs font-mono uppercase tracking-wider text-slate-300 mb-1.5">
                Full Name
              </label>
              <div className="relative">
                <User className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Dr. Eleanor Vance"
                  className="w-full bg-slate-950/80 border border-slate-700 rounded-xl pl-10 pr-4 py-2.5 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500 focus:ring-1 focus:ring-cyan-500/30 transition-all font-sans"
                />
              </div>
            </div>
          )}

          {/* Email Address */}
          <div>
            <label className="block text-xs font-mono uppercase tracking-wider text-slate-300 mb-1.5">
              Email Address
            </label>
            <div className="relative">
              <Mail className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="researcher@marine-institute.org"
                className="w-full bg-slate-950/80 border border-slate-700 rounded-xl pl-10 pr-4 py-2.5 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500 focus:ring-1 focus:ring-cyan-500/30 transition-all font-mono"
              />
            </div>
          </div>

          {/* Institution Field (Register Mode Only) */}
          {mode === 'register' && (
            <div>
              <label className="block text-xs font-mono uppercase tracking-wider text-slate-300 mb-1.5">
                Research Institution <span className="text-slate-500 font-sans lowercase">(optional)</span>
              </label>
              <div className="relative">
                <Building2 className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={institution}
                  onChange={(e) => setInstitution(e.target.value)}
                  placeholder="Scripps / NIO / NBFGR / CMFRI"
                  className="w-full bg-slate-950/80 border border-slate-700 rounded-xl pl-10 pr-4 py-2.5 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500 focus:ring-1 focus:ring-cyan-500/30 transition-all font-sans"
                />
              </div>
            </div>
          )}

          {/* Password Field (Login & Register Modes) */}
          {mode !== 'forgot' && (
            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="block text-xs font-mono uppercase tracking-wider text-slate-300">
                  Password
                </label>
                {mode === 'login' && (
                  <button
                    type="button"
                    onClick={() => {
                      setMode('forgot');
                      setErrorMessage(null);
                      setSuccessMessage(null);
                    }}
                    className="text-[11px] text-cyan-400 hover:text-cyan-300 hover:underline transition-colors"
                  >
                    Forgot Password?
                  </button>
                )}
              </div>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type={showPassword ? 'text' : 'password'}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••••••"
                  className="w-full bg-slate-950/80 border border-slate-700 rounded-xl pl-10 pr-10 py-2.5 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500 focus:ring-1 focus:ring-cyan-500/30 transition-all font-mono"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3.5 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-300 transition-colors"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
              {mode === 'register' && (
                <p className="text-[10px] text-slate-500 mt-1 font-mono">
                  Minimum 8 characters with secure PBKDF2-HMAC-SHA256 salt.
                </p>
              )}
            </div>
          )}

          {/* Submit Action Button */}
          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full mt-2 inline-flex items-center justify-center space-x-2 px-5 py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-teal-500 hover:from-cyan-400 hover:to-teal-400 disabled:opacity-50 text-slate-950 font-bold text-xs tracking-wider uppercase font-mono shadow-lg shadow-cyan-500/20 transition-all"
          >
            {isSubmitting ? (
              <span>Authenticating...</span>
            ) : (
              <>
                <span>
                  {mode === 'login'
                    ? 'Sign In to Platform'
                    : mode === 'register'
                    ? hasUsers
                      ? 'Create Research Account'
                      : 'Initialize Administrator Account'
                    : 'Send Reset Instructions'}
                </span>
                <ArrowRight className="w-4 h-4" />
              </>
            )}
          </button>
        </form>

        {/* Forgot Password Cancel Button */}
        {mode === 'forgot' && (
          <div className="mt-4 text-center">
            <button
              type="button"
              onClick={() => {
                setMode('login');
                setErrorMessage(null);
                setSuccessMessage(null);
              }}
              className="text-xs text-slate-400 hover:text-white transition-colors"
            >
              &larr; Back to Sign In
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
