'use client';

import { useEffect, useState, type FormEvent } from 'react';
import { Save } from 'lucide-react';
import { PortalLoading, PortalSectionBanner } from '../../../components/property-officer/PortalUI';

type Profile = {
  fullName: string;
  email: string;
  phone: string;
  securityDeposit: number;
  utilityDeposits: { name: string; amount: number; utilityType: string }[];
  moveInDate: string | null;
  unitCode: string | null;
  floor: string | null;
};

type DepositEntry = {
  id: number;
  entry_type: string;
  amount: string;
  reference: string;
  description: string;
  created_at: string;
};

type TenantDeposit = {
  balance: string;
  target_amount: string;
  entries: DepositEntry[];
} | null;

type ApiError = { error?: string; detail?: string };

const currency = new Intl.NumberFormat('en-KE', {
  style: 'currency',
  currency: 'KES',
  maximumFractionDigits: 2,
});

function formatDate(value: string | null) {
  if (!value) return 'Not recorded';
  return new Date(`${value.slice(0, 10)}T00:00:00`).toLocaleDateString('en-KE', {
    dateStyle: 'medium',
    timeZone: 'Africa/Nairobi',
  });
}

export default function TenantProfilePage() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [deposit, setDeposit] = useState<TenantDeposit>(null);
  const [hasDepositAccount, setHasDepositAccount] = useState(false);
  const [form, setForm] = useState({ fullName: '', email: '', phone: '' });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    const loadProfile = async () => {
      setLoading(true);
      setError('');
      try {
        const [profileResponse, dashboardResponse] = await Promise.all([
          fetch('/api/tenant/profile', { cache: 'no-store', signal: controller.signal }),
          fetch('/api/tenant/invoices', { cache: 'no-store', signal: controller.signal }),
        ]);
        const [profilePayload, dashboardPayload] = await Promise.all([
          profileResponse.json() as Promise<{ profile?: Profile } & ApiError>,
          dashboardResponse.json() as Promise<{
            deposit?: TenantDeposit;
          } & ApiError>,
        ]);
        if (!profileResponse.ok) {
          throw new Error(profilePayload.detail || profilePayload.error || 'Unable to load your tenant profile.');
        }
        if (!dashboardResponse.ok) {
          throw new Error(dashboardPayload.detail || dashboardPayload.error || 'Unable to load your deposit ledger.');
        }
        if (!profilePayload.profile) {
          throw new Error('The tenant profile response was incomplete.');
        }

        setProfile(profilePayload.profile);
        setForm({
          fullName: profilePayload.profile.fullName,
          email: profilePayload.profile.email,
          phone: profilePayload.profile.phone,
        });
        setDeposit(dashboardPayload.deposit ?? null);
        setHasDepositAccount(dashboardPayload.deposit != null);
      } catch (cause) {
        if (cause instanceof Error && cause.name === 'AbortError') return;
        setError(cause instanceof Error ? cause.message : 'Unable to load your profile.');
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    };

    void loadProfile();
    return () => controller.abort();
  }, []);

  const save = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setMessage('');
    setError('');
    setSaving(true);
    try {
      const response = await fetch('/api/tenant/profile', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form),
      });
      const payload = await response.json() as ApiError & { message?: string };
      if (!response.ok) {
        throw new Error(payload.detail || payload.error || 'Unable to save your profile.');
      }
      setProfile((current) => current ? { ...current, ...form } : current);
      setMessage(payload.message || 'Your contact details were updated.');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to save your profile.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <PortalSectionBanner
        eyebrow="Your account"
        title="Tenant profile"
        description="Review your contact details, current tenancy, move-in date, and recorded deposit account."
      />

      {loading ? (
        <PortalLoading label="Loading your tenancy and deposit details" rows={3} />
      ) : error && !profile ? (
        <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </p>
      ) : profile ? (
        <>
          <section aria-label="Tenancy overview" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[
              ['Property unit', profile.unitCode || 'Not linked'],
              ['Move-in date', formatDate(profile.moveInDate)],
              ['Deposit account balance', hasDepositAccount ? currency.format(Number(deposit?.balance || 0)) : 'No account'],
              ['Deposit target', hasDepositAccount ? currency.format(Number(deposit?.target_amount || 0)) : 'No account'],
            ].map(([label, value]) => (
              <article key={label} data-portal-card className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <p className="text-sm font-medium text-slate-500">{label}</p>
                <p className="mt-2 text-xl font-bold tracking-tight text-slate-900">{value}</p>
                {label === 'Property unit' && (
                  <p className="mt-1 text-xs text-slate-500">{profile.floor || 'Floor not recorded'}</p>
                )}
              </article>
            ))}
          </section>

          <section className="grid gap-6 lg:grid-cols-[1fr_0.9fr]">
            <form onSubmit={save} className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="mb-5">
                <h2 className="text-lg font-bold text-slate-900">Tenant details</h2>
                <p className="mt-1 text-sm text-slate-500">Update the contact information used by your property team.</p>
              </div>
              {message && <p role="status" className="mb-4 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{message}</p>}
              {error && <p role="alert" className="mb-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="grid gap-1 text-sm font-medium text-slate-700">
                  Full name
                  <input required maxLength={120} value={form.fullName} onChange={(event) => setForm({ ...form, fullName: event.target.value })} className="rounded-lg border border-slate-300 px-3 py-2" />
                </label>
                <label className="grid gap-1 text-sm font-medium text-slate-700">
                  Email address
                  <input required type="email" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} className="rounded-lg border border-slate-300 px-3 py-2" />
                </label>
                <label className="grid gap-1 text-sm font-medium text-slate-700 sm:col-span-2">
                  Phone number
                  <input required value={form.phone} onChange={(event) => setForm({ ...form, phone: event.target.value })} className="rounded-lg border border-slate-300 px-3 py-2" />
                </label>
              </div>
              <button type="submit" disabled={saving} className="mt-5 inline-flex items-center gap-2 rounded-lg bg-emerald-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-60">
                <Save size={16} aria-hidden="true" />
                {saving ? 'Saving…' : 'Save contact details'}
              </button>
            </form>

            <div className="space-y-6">
              <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                <h2 className="text-lg font-bold text-slate-900">Move-in deposit details</h2>
                <p className="mt-1 text-sm text-slate-500">Configured amounts are separate from the current deposit-account balance.</p>
                <dl className="mt-5 space-y-4 text-sm">
                  <div className="flex justify-between gap-4 border-b border-slate-100 pb-3">
                    <dt className="text-slate-500">Security deposit configured</dt>
                    <dd className="font-semibold text-slate-900">{currency.format(profile.securityDeposit)}</dd>
                  </div>
                  {profile.utilityDeposits.length > 0 ? profile.utilityDeposits.map((item) => (
                    <div key={`${item.name}-${item.utilityType}`} className="flex justify-between gap-4 border-b border-slate-100 pb-3">
                      <dt className="text-slate-500">{item.name}</dt>
                      <dd className="font-semibold text-slate-900">{currency.format(item.amount)}</dd>
                    </div>
                  )) : (
                    <div className="flex justify-between gap-4 border-b border-slate-100 pb-3">
                      <dt className="text-slate-500">Utility deposits</dt>
                      <dd className="font-semibold text-slate-500">Not configured</dd>
                    </div>
                  )}
                  <div className="flex justify-between gap-4">
                    <dt className="text-slate-500">Move-in date</dt>
                    <dd className="font-semibold text-slate-900">{formatDate(profile.moveInDate)}</dd>
                  </div>
                </dl>
              </section>

              <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
                <div className="border-b border-slate-100 px-5 py-4">
                  <h2 className="font-bold text-slate-900">Recent deposit activity</h2>
                  <p className="mt-1 text-xs text-slate-500">Entries recorded against your tenancy deposit account.</p>
                </div>
                {!hasDepositAccount ? (
                  <p className="p-5 text-sm text-slate-500">No deposit account is linked to the active tenancy.</p>
                ) : deposit?.entries.length ? (
                  <ul className="divide-y divide-slate-100">
                    {deposit.entries.slice(0, 5).map((entry) => (
                      <li key={entry.id} className="flex flex-wrap items-start justify-between gap-3 px-5 py-4">
                        <div>
                          <p className="font-semibold capitalize text-slate-900">{entry.entry_type.replaceAll('_', ' ')}</p>
                          <p className="mt-1 text-xs text-slate-500">{entry.description || entry.reference}</p>
                          <p className="mt-1 text-xs text-slate-400">{formatDate(entry.created_at)}</p>
                        </div>
                        <p className="whitespace-nowrap text-sm font-semibold text-slate-900">{currency.format(Number(entry.amount))}</p>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="p-5 text-sm text-slate-500">No deposit entries have been recorded.</p>
                )}
              </section>
            </div>
          </section>
        </>
      ) : null}
    </div>
  );
}
