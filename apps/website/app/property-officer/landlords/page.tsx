'use client';

import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react';
import { Mail, RefreshCw, Search, UserPlus } from 'lucide-react';
import { usePropertyOfficerPortal } from '../../../components/property-officer/PortalShell';
import ExistingAccountPicker, {
  type ExistingAccount,
} from '../../../components/property-officer/ExistingAccountPicker';
import { PortalLoading, PortalPagination, usePortalPagination } from '../../../components/property-officer/PortalUI';

type Branch = { id: number; name: string; town: string };
type PropertyOption = {
  id: number;
  name: string;
  branch_id: number;
  branch_name: string;
  landlord_id: number | null;
  landlord_name: string | null;
};
type LandlordAccount = {
  id: number;
  name: string;
  email: string;
  phone: string;
  kra_pin: string | null;
  kra_pin_on_file: boolean;
  payout_destination_on_file: boolean;
  payout_destination_verified: boolean;
  payout_method: 'bank_eft' | 'mpesa_b2c' | null;
  payout_destination: {
    bank_name: string | null;
    account_name: string | null;
    account_number_last4: string | null;
    phone_last4: string | null;
  } | null;
  branch: Branch;
  account_status: 'not_invited' | 'pending_activation' | 'active';
};
type LandlordResponse = {
  landlords: LandlordAccount[];
  branches: Branch[];
  properties?: PropertyOption[];
  default_commission_rate?: string;
};

type PayoutDraft = {
  method: 'bank_eft' | 'mpesa_b2c';
  bankName: string;
  accountName: string;
  accountNumber: string;
  phone: string;
  verified: boolean;
};

const STATUS_LABELS: Record<LandlordAccount['account_status'], string> = {
  not_invited: 'Not invited',
  pending_activation: 'Pending activation',
  active: 'Active',
};

function responseError(payload: { detail?: unknown; error?: unknown }, fallback: string) {
  if (typeof payload.detail === 'string') return payload.detail;
  if (typeof payload.error === 'string') return payload.error;
  return fallback;
}

export default function LandlordOnboardingPage() {
  const { agency } = usePropertyOfficerPortal();
  const [accounts, setAccounts] = useState<LandlordAccount[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [properties, setProperties] = useState<PropertyOption[]>([]);
  const [branchId, setBranchId] = useState('');
  const [propertyId, setPropertyId] = useState('');
  const [filterBranchId, setFilterBranchId] = useState('all');
  const [filterStatus, setFilterStatus] = useState<'all' | LandlordAccount['account_status']>('all');
  const [filterPropertyId, setFilterPropertyId] = useState('all');
  const [search, setSearch] = useState('');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [identity, setIdentity] = useState('');
  const [kraPin, setKraPin] = useState('');
  const [payoutMethod, setPayoutMethod] = useState<'bank_eft' | 'mpesa_b2c'>('bank_eft');
  const [bankName, setBankName] = useState('');
  const [accountName, setAccountName] = useState('');
  const [accountNumber, setAccountNumber] = useState('');
  const [payoutPhone, setPayoutPhone] = useState('');
  const [payoutVerified, setPayoutVerified] = useState(false);
  const [selectedAccountId, setSelectedAccountId] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [busyLandlordId, setBusyLandlordId] = useState<number | null>(null);
  const [busyTaxLandlordId, setBusyTaxLandlordId] = useState<number | null>(null);
  const [kraPinDrafts, setKraPinDrafts] = useState<Record<number, string>>({});
  const [payoutDrafts, setPayoutDrafts] = useState<Record<number, PayoutDraft>>({});
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const loadAccounts = useCallback(async () => {
    if (!agency) return;
    setLoading(true);
    setError('');
    try {
      const response = await fetch(
        `/api/property-officer/landlords?agency_id=${encodeURIComponent(String(agency.id))}`,
        { cache: 'no-store' },
      );
      const payload = await response.json();
      if (!response.ok) throw new Error(responseError(payload, 'Unable to load landlord accounts.'));
      const result = payload as LandlordResponse;
      setAccounts(result.landlords);
      setBranches(result.branches);
      setProperties(result.properties ?? []);
      setBranchId((current) => current || String(result.branches[0]?.id ?? ''));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to load landlord accounts.');
    } finally {
      setLoading(false);
    }
  }, [agency]);

  useEffect(() => {
    void loadAccounts();
  }, [loadAccounts]);

  const visibleAccounts = useMemo(() => {
    const query = search.trim().toLowerCase();
    return accounts.filter((account) => {
      const matchesBranch = filterBranchId === 'all' || String(account.branch.id) === filterBranchId;
      const matchesStatus = filterStatus === 'all' || account.account_status === filterStatus;
      const landlordProperties = properties.filter((property) => property.landlord_id === account.id);
      const matchesProperty = filterPropertyId === 'all'
        || (filterPropertyId === 'unassigned'
          ? landlordProperties.length === 0
          : landlordProperties.some((property) => String(property.id) === filterPropertyId));
      const matchesSearch = !query || [account.name, account.email, account.phone, account.branch.name]
        .some((value) => value.toLowerCase().includes(query));
      return matchesBranch && matchesStatus && matchesProperty && matchesSearch;
    });
  }, [accounts, filterBranchId, filterPropertyId, filterStatus, properties, search]);
  const accountPagination = usePortalPagination(visibleAccounts);
  const branchProperties = properties.filter((property) => String(property.branch_id) === branchId);

  async function getCsrfToken() {
    const response = await fetch('/api/auth/csrf', { cache: 'no-store' });
    const payload = await response.json();
    if (!response.ok || typeof payload.csrfToken !== 'string') {
      throw new Error('Unable to prepare a secure request. Please try again.');
    }
    return payload.csrfToken as string;
  }

  async function createLandlord(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    setNotice('');
    if (!branchId) {
      setError('Select one of your assigned branches.');
      return;
    }
    setSaving(true);
    try {
      const csrfToken = await getCsrfToken();
      const response = await fetch('/api/property-officer/landlords', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify({
          branch_id: branchId,
          property_id: propertyId || null,
          existing_user_id: selectedAccountId,
          name,
          email,
          phone,
          id_or_registration_number: identity,
          kra_pin: kraPin,
          payout_details: payoutMethod === 'bank_eft'
            ? {
              method: payoutMethod,
              bank_name: bankName,
              account_name: accountName,
              account_number: accountNumber,
              verified: payoutVerified,
            }
            : {
              method: payoutMethod,
              phone: payoutPhone,
              verified: payoutVerified,
            },
        }),
      });
      const payload = await response.json();
      if (!response.ok) {
        await loadAccounts();
        throw new Error(responseError(payload, 'Unable to create the landlord account.'));
      }
      setName('');
      setEmail('');
      setPhone('');
      setIdentity('');
      setKraPin('');
      setBankName('');
      setAccountName('');
      setAccountNumber('');
      setPayoutPhone('');
      setPayoutVerified(false);
      setSelectedAccountId(null);
      setPropertyId('');
      const deliveryUpdates = [
        payload.activation_sms_queued
          ? `Activation code SMS queued for ${phone.trim()}.`
          : '',
      ].filter(Boolean);
      setNotice(
        `${deliveryUpdates.join(' ')}${selectedAccountId ? ' The landlord account will be linked after identity confirmation.' : ''}`,
      );
      if (typeof payload.delivery_warning === 'string' && payload.delivery_warning) {
        setError(payload.delivery_warning);
      }
      await loadAccounts();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to create the landlord account.');
    } finally {
      setSaving(false);
    }
  }

  async function sendActivation(landlord: LandlordAccount) {
    setError('');
    setNotice('');
    setBusyLandlordId(landlord.id);
    try {
      const csrfToken = await getCsrfToken();
      const endpoint = landlord.account_status === 'not_invited'
        ? '/api/property-officer/landlords'
        : `/api/property-officer/landlords/${landlord.id}/resend-activation`;
      const response = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify(landlord.account_status === 'not_invited' ? { landlord_id: landlord.id } : {}),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(responseError(payload, 'Unable to send the activation SMS.'));
      const deliveryUpdates = [
        payload.activation_sms_queued
          ? `Activation code SMS queued for ${landlord.phone}.`
          : '',
      ].filter(Boolean);
      setNotice(deliveryUpdates.join(' '));
      if (typeof payload.delivery_warning === 'string' && payload.delivery_warning) {
        setError(payload.delivery_warning);
      }
      await loadAccounts();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to send the activation SMS.');
    } finally {
      setBusyLandlordId(null);
    }
  }

  async function saveKraPin(landlord: LandlordAccount, clear = false) {
    setError('');
    setNotice('');
    if (!clear && !(kraPinDrafts[landlord.id] ?? '').trim()) {
      setError('Enter the landlord KRA PIN before saving.');
      return;
    }
    setBusyTaxLandlordId(landlord.id);
    try {
      const csrfToken = await getCsrfToken();
      const response = await fetch('/api/property-officer/landlords', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify({
          landlord_id: landlord.id,
          kra_pin: clear ? '' : kraPinDrafts[landlord.id] ?? '',
        }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(responseError(payload, 'Unable to save landlord tax details.'));
      setAccounts((current) => current.map((account) => account.id === landlord.id
        ? {
          ...account,
          kra_pin: payload.landlord?.kra_pin ?? null,
          kra_pin_on_file: Boolean(payload.landlord?.kra_pin_on_file),
        }
        : account));
      setKraPinDrafts((current) => ({ ...current, [landlord.id]: '' }));
      setNotice(`KRA PIN ${payload.landlord?.kra_pin_on_file ? 'saved' : 'cleared'} for ${landlord.name}.`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to save landlord tax details.');
    } finally {
      setBusyTaxLandlordId(null);
    }
  }

  async function savePayoutDestination(landlord: LandlordAccount, draft: PayoutDraft) {
    setError('');
    setNotice('');
    const destinationIncomplete = draft.method === 'bank_eft'
      ? !draft.bankName.trim() || !draft.accountName.trim() || !draft.accountNumber.trim()
      : !draft.phone.trim();
    if (destinationIncomplete || !draft.verified) {
      setError('Complete the payout details and confirm that the destination was verified with the landlord.');
      return;
    }
    setBusyTaxLandlordId(landlord.id);
    try {
      const csrfToken = await getCsrfToken();
      const payoutDetails = draft.method === 'bank_eft'
        ? {
          method: draft.method,
          bank_name: draft.bankName,
          account_name: draft.accountName,
          account_number: draft.accountNumber,
          verified: true,
        }
        : { method: draft.method, phone: draft.phone, verified: true };
      const response = await fetch('/api/property-officer/landlords', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify({
          landlord_id: landlord.id,
          kra_pin: kraPinDrafts[landlord.id] ?? landlord.kra_pin ?? '',
          payout_details: payoutDetails,
        }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(responseError(payload, 'Unable to save landlord payout details.'));
      setAccounts((current) => current.map((account) => account.id === landlord.id
        ? {
          ...account,
          kra_pin: payload.landlord?.kra_pin ?? account.kra_pin,
          kra_pin_on_file: Boolean(payload.landlord?.kra_pin_on_file),
          payout_destination_on_file: Boolean(payload.landlord?.payout_destination_on_file),
          payout_destination_verified: Boolean(payload.landlord?.payout_destination_verified),
          payout_method: payload.landlord?.payout_method ?? null,
          payout_destination: payload.landlord?.payout_destination ?? null,
        }
        : account));
      setPayoutDrafts((current) => {
        const next = { ...current };
        delete next[landlord.id];
        return next;
      });
      setNotice(`Verified payout destination saved for ${landlord.name}.`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to save landlord payout details.');
    } finally {
      setBusyTaxLandlordId(null);
    }
  }

  if (!agency) {
    return (
      <main className="p-6 lg:p-9">
        <div className="rounded-2xl border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900">
          No active Property Officer agency is available for this account.
        </div>
      </main>
    );
  }

  return (
    <main className="space-y-7 p-5 lg:p-9">
      <header className="flex justify-end">
        <button onClick={() => void loadAccounts()} disabled={loading}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold hover:bg-slate-50 disabled:opacity-50">
          <RefreshCw size={16} className={loading ? 'animate-spin' : ''} /> Refresh
        </button>
      </header>

      {error && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</p>}
      {notice && <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">{notice}</p>}

      <section className="grid gap-6 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,1.5fr)]">
        <form onSubmit={createLandlord} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center gap-3">
            <span className="grid h-10 w-10 place-items-center rounded-xl bg-emerald-50 text-emerald-800"><UserPlus size={19} /></span>
            <div>
              <h2 className="font-bold">Create landlord account</h2>
              <p className="text-xs text-slate-500">The landlord receives a one-time activation code by SMS and can enter it on the shared activation page or through WhatsApp.</p>
            </div>
          </div>
          <ExistingAccountPicker
            agencyId={agency.id}
            selectedId={selectedAccountId}
            excludeRole="landlord"
            onSelect={(account: ExistingAccount | null) => {
              setSelectedAccountId(account?.id ?? null);
              if (account) {
                setName(account.name);
                setEmail(account.email);
                setPhone(account.phone);
                if (account.id_or_registration_number) {
                  setIdentity(account.id_or_registration_number);
                }
              }
            }}
          />
          <label className="block text-sm font-semibold">Assigned branch
            <select required value={branchId} onChange={(event) => {
              setBranchId(event.target.value);
              setPropertyId('');
            }}
              className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5">
              <option value="" disabled>Select branch</option>
              {branches.map((branch) => <option key={branch.id} value={branch.id}>{branch.name} · {branch.town}</option>)}
            </select>
          </label>
          <label className="block text-sm font-semibold">Property <span className="font-normal text-slate-500">optional</span>
            <select value={propertyId} onChange={(event) => setPropertyId(event.target.value)}
              className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5">
              <option value="">No property assignment</option>
              {branchProperties.map((property) => (
                <option key={property.id} value={property.id} disabled={property.landlord_id !== null}>
                  {property.name} · {property.branch_name}
                  {property.landlord_name ? ` · assigned to ${property.landlord_name}` : ''}
                </option>
              ))}
            </select>
            <span className="mt-1 block text-xs font-normal text-slate-500">
              Existing properties in this branch are listed; properties already assigned to another landlord cannot be selected.
            </span>
          </label>
          <label className="block text-sm font-semibold">Full name
            <input required value={name} onChange={(event) => setName(event.target.value)} autoComplete="name"
              readOnly={selectedAccountId !== null}
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2.5" />
          </label>
          <label className="block text-sm font-semibold">Email
            <input required type="email" value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="email"
              readOnly={selectedAccountId !== null}
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2.5" />
          </label>
          <label className="block text-sm font-semibold">Phone
            <input required type="tel" value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="07XX XXX XXX"
              autoComplete="tel" readOnly={selectedAccountId !== null}
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2.5" />
          </label>
          <label className="block text-sm font-semibold">ID or registration number
            <input required value={identity} onChange={(event) => setIdentity(event.target.value)}
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2.5" />
          </label>
          <label className="block text-sm font-semibold">Landlord KRA PIN
            <input required maxLength={20} value={kraPin} onChange={(event) => setKraPin(event.target.value)}
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2.5" />
          </label>
          <section className="space-y-3 rounded-xl border border-slate-200 p-4" aria-label="Verified landlord payout destination">
            <div>
              <h3 className="text-sm font-bold">Payout destination</h3>
              <p className="mt-1 text-xs font-normal text-slate-500">Enter the landlord's verified destination for remittances.</p>
            </div>
            <label className="block text-sm font-semibold">Payout method
              <select required value={payoutMethod} onChange={(event) => setPayoutMethod(event.target.value as typeof payoutMethod)}
                className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5">
                <option value="bank_eft">Bank EFT</option>
                <option value="mpesa_b2c">M-Pesa B2C</option>
              </select>
            </label>
            {payoutMethod === 'bank_eft' ? (
              <>
                <label className="block text-sm font-semibold">Bank name
                  <input required maxLength={120} value={bankName} onChange={(event) => setBankName(event.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2.5" />
                </label>
                <label className="block text-sm font-semibold">Account name
                  <input required maxLength={120} value={accountName} onChange={(event) => setAccountName(event.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2.5" />
                </label>
                <label className="block text-sm font-semibold">Account number
                  <input required maxLength={64} value={accountNumber} onChange={(event) => setAccountNumber(event.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2.5" />
                </label>
              </>
            ) : (
              <label className="block text-sm font-semibold">M-Pesa B2C phone
                <input required type="tel" value={payoutPhone} onChange={(event) => setPayoutPhone(event.target.value)}
                  placeholder="07XX XXX XXX" className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2.5" />
              </label>
            )}
            <label className="flex items-start gap-2 text-sm font-medium text-slate-700">
              <input required type="checkbox" checked={payoutVerified} onChange={(event) => setPayoutVerified(event.target.checked)} className="mt-1" />
              <span>I have verified this payout destination with the landlord.</span>
            </label>
          </section>
          <button type="submit" disabled={saving || !branches.length}
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-800 px-4 py-3 font-bold text-white hover:bg-emerald-900 disabled:opacity-50">
            <Mail size={17} /> {saving ? 'Creating account…' : 'Create account & send activation'}
          </button>
        </form>

        <section data-portal-card className="min-w-0 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-bold">Landlord accounts</h2>
              <p className="mt-1 text-xs text-slate-500">{visibleAccounts.length} matching of {accounts.length} records</p>
            </div>
            <label className="relative min-w-48 flex-1 sm:max-w-64">
              <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
              <input aria-label="Search landlords" value={search} onChange={(event) => setSearch(event.target.value)}
                placeholder="Search landlords" className="w-full rounded-xl border border-slate-300 py-2.5 pl-9 pr-3 text-sm" />
            </label>
          </div>
          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            <label className="text-xs font-semibold text-slate-600">Branch
              <select value={filterBranchId} onChange={(event) => setFilterBranchId(event.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800">
                <option value="all">All assigned branches</option>
                {branches.map((branch) => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
              </select>
            </label>
            <label className="text-xs font-semibold text-slate-600">Portal status
              <select value={filterStatus} onChange={(event) => setFilterStatus(event.target.value as typeof filterStatus)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800">
                <option value="all">All account statuses</option>
                <option value="active">Active</option>
                <option value="pending_activation">Pending activation</option>
                <option value="not_invited">Not invited</option>
              </select>
            </label>
            <label className="text-xs font-semibold text-slate-600">Property assignment
              <select value={filterPropertyId} onChange={(event) => setFilterPropertyId(event.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800">
                <option value="all">All property assignments</option>
                <option value="unassigned">No property assigned</option>
                {properties.filter((property) => property.landlord_id !== null).map((property) => (
                  <option key={property.id} value={property.id}>{property.name} · {property.branch_name}</option>
                ))}
              </select>
            </label>
          </div>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
                <tr><th className="px-3 py-3 font-semibold">Landlord</th><th className="px-3 py-3 font-semibold">Branch</th><th className="px-3 py-3 font-semibold">Tax details</th><th className="px-3 py-3 font-semibold">Portal access</th><th className="px-3 py-3 text-right font-semibold">Action</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {loading ? (
                  <tr><td colSpan={5} className="p-4"><PortalLoading label="Loading landlord accounts…" rows={3} /></td></tr>
                ) : accountPagination.pageRecords.map((account) => (
                  <tr key={account.id} className="align-top">
                    <td className="px-3 py-4">
                      <p className="font-semibold text-slate-900">{account.name}</p>
                      <p className="mt-1 text-xs text-slate-500">{account.email} · {account.phone}</p>
                    </td>
                    <td className="px-3 py-4 text-slate-600">{account.branch.name}</td>
                    <td className="px-3 py-4">
                      <p className="mb-1 text-xs text-slate-500">
                        {account.kra_pin_on_file ? 'KRA PIN on file' : 'No KRA PIN on file'}
                        {' · '}
                        {account.payout_destination_verified ? `Verified ${account.payout_method === 'bank_eft' ? 'Bank EFT' : 'M-Pesa B2C'} destination` : 'No verified payout destination'}
                      </p>
                      <div className="flex items-center gap-2">
                        <input
                          aria-label={`KRA PIN for ${account.name}`}
                          value={kraPinDrafts[account.id] ?? ''}
                          onChange={(event) => setKraPinDrafts((current) => ({ ...current, [account.id]: event.target.value }))}
                          maxLength={20}
                          placeholder="Enter KRA PIN"
                          className="w-36 rounded-lg border border-slate-300 px-2 py-1.5 text-xs"
                        />
                        <button
                          type="button"
                          onClick={() => void saveKraPin(account)}
                          disabled={busyTaxLandlordId === account.id || !(kraPinDrafts[account.id] ?? '').trim()}
                          className="rounded-lg border border-emerald-800 px-2 py-1.5 text-xs font-bold text-emerald-900 disabled:opacity-50"
                        >
                          {busyTaxLandlordId === account.id ? 'Saving…' : 'Save'}
                        </button>
                        {account.kra_pin_on_file && (
                          <button
                            type="button"
                            onClick={() => void saveKraPin(account, true)}
                            disabled={busyTaxLandlordId === account.id}
                            className="rounded-lg border border-red-300 px-2 py-1.5 text-xs font-bold text-red-800 disabled:opacity-50"
                          >
                            Clear
                          </button>
                        )}
                      </div>
                      {!account.payout_destination_verified && (() => {
                        const draft = payoutDrafts[account.id] ?? {
                          method: 'bank_eft' as const,
                          bankName: '',
                          accountName: '',
                          accountNumber: '',
                          phone: '',
                          verified: false,
                        };
                        return (
                          <div className="mt-3 space-y-2 rounded-lg bg-slate-50 p-2">
                            <label className="block text-xs font-semibold">Payout method
                              <select value={draft.method} onChange={(event) => setPayoutDrafts((current) => ({
                                ...current,
                                [account.id]: { ...draft, method: event.target.value as PayoutDraft['method'] },
                              }))} className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1.5">
                                <option value="bank_eft">Bank EFT</option>
                                <option value="mpesa_b2c">M-Pesa B2C</option>
                              </select>
                            </label>
                            {draft.method === 'bank_eft' ? (
                              <>
                                <input aria-label={`Bank name for ${account.name}`} placeholder="Bank name" maxLength={120}
                                  value={draft.bankName} onChange={(event) => setPayoutDrafts((current) => ({
                                    ...current,
                                    [account.id]: { ...draft, bankName: event.target.value },
                                  }))} className="w-full rounded border border-slate-300 px-2 py-1.5 text-xs" />
                                <input aria-label={`Account name for ${account.name}`} placeholder="Account name" maxLength={120}
                                  value={draft.accountName} onChange={(event) => setPayoutDrafts((current) => ({
                                    ...current,
                                    [account.id]: { ...draft, accountName: event.target.value },
                                  }))} className="w-full rounded border border-slate-300 px-2 py-1.5 text-xs" />
                                <input aria-label={`Account number for ${account.name}`} placeholder="Account number" maxLength={64}
                                  value={draft.accountNumber} onChange={(event) => setPayoutDrafts((current) => ({
                                    ...current,
                                    [account.id]: { ...draft, accountNumber: event.target.value },
                                  }))} className="w-full rounded border border-slate-300 px-2 py-1.5 text-xs" />
                              </>
                            ) : (
                              <input aria-label={`M-Pesa B2C phone for ${account.name}`} placeholder="M-Pesa B2C phone"
                                value={draft.phone} onChange={(event) => setPayoutDrafts((current) => ({
                                  ...current,
                                  [account.id]: { ...draft, phone: event.target.value },
                                }))} className="w-full rounded border border-slate-300 px-2 py-1.5 text-xs" />
                            )}
                            <label className="flex items-start gap-2 text-xs">
                              <input type="checkbox" checked={draft.verified}
                                onChange={(event) => setPayoutDrafts((current) => ({
                                  ...current,
                                  [account.id]: { ...draft, verified: event.target.checked },
                                }))} />
                              <span>Verified with landlord</span>
                            </label>
                            <button type="button" onClick={() => void savePayoutDestination(account, draft)}
                              disabled={busyTaxLandlordId === account.id}
                              className="rounded border border-emerald-800 px-2 py-1.5 text-xs font-bold text-emerald-900 disabled:opacity-50">
                              {busyTaxLandlordId === account.id ? 'Saving…' : 'Save payout destination'}
                            </button>
                          </div>
                        );
                      })()}
                    </td>
                    <td className="px-3 py-4">
                      <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ${account.account_status === 'active' ? 'bg-emerald-100 text-emerald-800' : account.account_status === 'pending_activation' ? 'bg-amber-100 text-amber-800' : 'bg-slate-100 text-slate-700'}`}>
                        {STATUS_LABELS[account.account_status]}
                      </span>
                    </td>
                    <td className="px-3 py-4 text-right">
                      {account.account_status !== 'active' && account.email && (
                        <button onClick={() => void sendActivation(account)} disabled={busyLandlordId === account.id}
                          className="rounded-lg border border-emerald-800 px-3 py-2 text-xs font-bold text-emerald-900 hover:bg-emerald-50 disabled:opacity-50">
                          {busyLandlordId === account.id ? 'Sending…' : account.account_status === 'not_invited' ? 'Invite' : 'Resend'}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
                {!loading && visibleAccounts.length === 0 && (
                  <tr><td colSpan={5} className="px-3 py-10 text-center text-sm text-slate-500">No landlord records match this filter.</td></tr>
                )}
              </tbody>
            </table>
          </div>
          {!loading && <PortalPagination {...accountPagination} total={visibleAccounts.length} onPageChange={accountPagination.setPage} onPageSizeChange={accountPagination.setPageSize} />}
        </section>
      </section>
    </main>
  );
}
