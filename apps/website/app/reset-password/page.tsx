// app/reset-password/page.tsx
import { Suspense } from 'react';
import { AuthPageFrame } from '../../components/auth/AuthPageFrame';
import { AgencyMark } from '../../components/brand/AgencyBrand';
import ResetPasswordForm from './form';

function ResetPasswordPageContent() {
  return <ResetPasswordForm />;
}

export default function ResetPasswordPage() {
  return (
    <AuthPageFrame>
    <Suspense
      fallback={
        <div className="min-h-screen bg-transparent flex items-center justify-center p-4 py-24">
          <div className="max-w-md w-full bg-white rounded-2xl shadow-xl border border-slate-100 p-8 text-center">
            <span className="mx-auto mb-4 inline-flex"><AgencyMark /></span>
            <h1 className="text-2xl font-bold text-slate-900">Loading...</h1>
          </div>
        </div>
      }
    >
      <ResetPasswordPageContent />
    </Suspense>
    </AuthPageFrame>
  );
}
