// app/forgot-password/page.tsx
'use client';
import { useState } from 'react';
import Link from 'next/link';
import { Mail, ArrowRight, CheckCircle } from 'lucide-react';
import { AuthPageFrame } from '../../components/auth/AuthPageFrame';
import { AgencyMark } from '../../components/brand/AgencyBrand';

export default function ForgotPasswordPage() {
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);
  const [email, setEmail] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    setError('');
    setSuccess(false);

    try {
      const response = await fetch('/api/auth/password-reset', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email }),
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.error || 'Failed to send reset link. Please try again.');
      }

      setSuccess(true);
      setEmail('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong. Please try again.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <AuthPageFrame>
    <div className="min-h-screen bg-transparent flex items-center justify-center p-4 pb-12 pt-24">
      <div className="max-w-md w-full bg-white rounded-2xl shadow-xl border border-slate-100 overflow-hidden">
        <div className="bg-[#123b2c] p-8 text-center">
          <span className="mx-auto mb-4 inline-flex"><AgencyMark /></span>
          <h1 className="text-2xl font-bold text-white tracking-tight">Reset Password</h1>
          <p className="text-slate-400 mt-2 text-sm">Enter your email address and we'll send you a link to reset your password.</p>
        </div>

        <div className="p-8">
          {success ? (
            <div className="text-center py-8">
              <div className="flex justify-center mb-4">
                <CheckCircle className="w-16 h-16 text-emerald-500" />
              </div>
              <h2 className="text-xl font-bold text-slate-900 mb-2">Check Your Email</h2>
              <p className="text-slate-600 mb-6">
                We've sent a password reset link to your email address. Please follow the link to create a new password.
              </p>
              <Link href="/login" className="inline-flex items-center gap-2 bg-[#123b2c] hover:bg-[#0e3024] text-white font-bold py-2 px-4 rounded-lg transition-colors">
                Back to Login
                <ArrowRight size={18} />
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-5">
              {error && (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                  {error}
                </div>
              )}
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-2">Email Address</label>
                <div className="relative">
                  <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                    <Mail size={18} className="text-slate-400" />
                  </div>
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                    className="block w-full pl-10 pr-3 py-2.5 border border-slate-300 rounded-lg outline-none focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 transition-all text-sm"
                    placeholder="you@example.com"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={isLoading}
                className="w-full flex items-center justify-center gap-2 bg-[#123b2c] hover:bg-[#0e3024] text-white font-bold py-3 px-4 rounded-lg transition-colors disabled:opacity-70"
              >
                {isLoading ? 'Sending Reset Link...' : 'Send Reset Link'}
                {!isLoading && <ArrowRight size={18} />}
              </button>

              <div className="text-center">
                <p className="text-sm text-slate-600">
                  Remember your password?{' '}
                  <Link href="/login" className="font-bold text-slate-900 hover:text-emerald-600 transition-colors">
                    Back to login
                  </Link>
                </p>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
    </AuthPageFrame>
  );
}
