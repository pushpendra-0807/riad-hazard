import React, { useState } from 'react';
import { X, Shield, Loader2 } from 'lucide-react';
import { apiFetch, setStoredToken, User } from '../lib/api';

export function AuthModal({
  onClose,
  onSuccess,
}: {
  onClose: () => void;
  onSuccess: (user: User) => void;
}) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [fullName, setFullName] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const path = mode === 'login' ? '/api/v1/auth/login' : '/api/v1/auth/register';
      const body =
        mode === 'login'
          ? { username, password }
          : { username, email, full_name: fullName, password };
      const res = await apiFetch<{ token: string; user: User }>(path, {
        method: 'POST',
        body: JSON.stringify(body),
      });
      setStoredToken(res.token);
      onSuccess(res.user);
      onClose();
    } catch (err: any) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="rg-card w-full max-w-md p-6 relative shadow-2xl">
        <button
          onClick={onClose}
          className="absolute right-4 top-4 text-slate-400 hover:text-white"
          aria-label="Close"
        >
          <X className="w-5 h-5" />
        </button>

        <div className="flex items-center gap-2.5 mb-5">
          <div className="w-10 h-10 rounded-xl bg-amber-500/15 border border-amber-500/40 flex items-center justify-center">
            <Shield className="w-5 h-5 text-amber-400" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-white">
              {mode === 'login' ? 'Sign In to ROADGUARD AI' : 'Create Operator Account'}
            </h2>
            <p className="text-xs text-slate-400">
              Secure role-based access for hazard intelligence &amp; backups
            </p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3.5">
          <div>
            <label className="rg-label">Username {mode === 'login' ? 'or Email' : ''}</label>
            <input
              className="rg-input"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder={mode === 'login' ? 'admin or operator' : 'field_operator'}
              required
            />
          </div>

          {mode === 'register' && (
            <>
              <div>
                <label className="rg-label">Full Name</label>
                <input
                  className="rg-input"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Field Inspector"
                />
              </div>
              <div>
                <label className="rg-label">Email</label>
                <input
                  type="email"
                  className="rg-input"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="operator@roadguard.local"
                  required
                />
              </div>
            </>
          )}

          <div>
            <label className="rg-label">Password</label>
            <input
              type="password"
              className="rg-input"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              required
              minLength={6}
            />
          </div>

          {error && (
            <div className="text-xs text-red-300 bg-red-500/10 border border-red-500/30 rounded-lg px-3 py-2">
              {error}
            </div>
          )}

          <button type="submit" disabled={loading} className="rg-btn-primary w-full py-2.5">
            {loading && <Loader2 className="w-4 h-4 animate-spin" />}
            {mode === 'login' ? 'Sign In' : 'Create Account'}
          </button>
        </form>

        <div className="mt-4 pt-4 border-t border-[#243044] text-center text-xs text-slate-400">
          {mode === 'login' ? (
            <>
              Need an operator account?{' '}
              <button
                type="button"
                onClick={() => {
                  setMode('register');
                  setError('');
                }}
                className="text-amber-400 hover:underline font-medium"
              >
                Register
              </button>
            </>
          ) : (
            <>
              Already registered?{' '}
              <button
                type="button"
                onClick={() => {
                  setMode('login');
                  setError('');
                }}
                className="text-amber-400 hover:underline font-medium"
              >
                Sign In
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
