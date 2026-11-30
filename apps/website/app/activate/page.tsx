'use client';

import { useEffect } from 'react';
import { AuthPageFrame } from '../../components/auth/AuthPageFrame';

export default function AccountActivationPage() {
  useEffect(() => {
    window.location.replace('/login?mode=phone-otp');
  }, []);

  return (
    <AuthPageFrame>
      <main className="flex min-h-screen items-center justify-center bg-transparent px-4 pt-20 text-sm text-slate-600">
        Opening secure phone activation…
      </main>
    </AuthPageFrame>
  );
}
