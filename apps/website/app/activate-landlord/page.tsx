'use client';

import { useEffect } from 'react';

export default function ActivateLandlordPage() {
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    params.set('accountType', 'landlord');
    window.location.replace(`/activate?${params.toString()}`);
  }, []);

  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-4 text-sm text-slate-600">
      Opening the shared account activation page…
    </main>
  );
}
