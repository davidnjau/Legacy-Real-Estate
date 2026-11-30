import Link from 'next/link';
import { Building2, ArrowRight } from 'lucide-react';

export default function ExistingTenantPage() {
  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
      <div className="max-w-md w-full bg-white rounded-2xl shadow-xl border border-slate-100 overflow-hidden">
        <div className="bg-slate-900 p-8 text-center">
          <Building2 className="w-12 h-12 text-emerald-400 mx-auto mb-4" />
          <h1 className="text-2xl font-bold text-white">Existing Tenant Sign-In</h1>
          <p className="text-slate-400 mt-2 text-sm">
            Your account is ready. Sign in with your registered phone number.
          </p>
        </div>

        <div className="p-8 space-y-4">
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-4">
            <div className="flex gap-3">
              <div>
              <h2 className="font-bold text-amber-900">Sign in with your phone</h2>
                <p className="text-sm text-amber-800 mt-1">
                We will text a one-time code to the phone number registered to your tenancy. You can also link your account to WhatsApp.
                </p>
              </div>
            </div>
          <Link href="/login?mode=phone-otp" className="mt-4 w-full inline-flex items-center justify-center gap-2 bg-amber-600 hover:bg-amber-700 text-white font-bold py-2.5 rounded-lg">
            Continue to sign in <ArrowRight size={18} />
            </Link>
          </div>

          <p className="text-center text-sm text-slate-600">
            New tenant with a landlord-provided setup code?{' '}
            <Link href="/register" className="font-bold text-emerald-600 hover:text-emerald-500">Register here</Link>
          </p>
        </div>
      </div>
    </div>
  );
}