'use client';

import { FormEvent, useCallback, useEffect, useState } from 'react';

type Props = {
  section: 'treasury' | 'deposits' | 'reports';
  treasuryView?: 'all' | 'cash-close' | 'sweeps';
};
type Account = { id: number; code: string; name: string; pot: string; is_bank_account: boolean };
type TreasuryData = {
  accounts: Account[];
  transfers: Array<{ id: number; reference: string; from_account: string; to_account: string; amount: string; transferred_at: string }>;
  cash_close: {
    date: string; expected_cash: string; expected_cheques: string;
    counted_cash: string | null; counted_cheques: string | null;
    banked_cash: string | null; banked_cheques: string | null;
    cash_variance: string | null; cheque_variance: string | null;
    bank_reference: string; notes: string; prepared_by: string | null; closed_at: string | null;
  };
  deposit_refunds: Array<{ id: number; settlement_id: number; tenant: string; property: string; amount: string; move_out_date: string; settlement_status: string }>;
  shortfalls: Array<{ id: number; settlement_id: number; tenant: string; property: string; amount: string; amount_collected: string; balance: string; move_out_date: string }>;
};
type ReportData = {
  period: { from: string; to: string; as_of: string };
  trust_balance_sheet: {
    bank_accounts: Array<{ code: string; name: string; pot: string; balance: string }>;
    cash_by_pot: Record<string, string>;
    liabilities_by_pot: Record<string, string>;
    landlord_trust_solvency: { cash: string; open_payables: string; surplus: string; bank_accounts_configured: boolean };
    deposit_trust_solvency: { cash: string; deposits_held: string; surplus: string; bank_accounts_configured: boolean };
  };
  arrears_ageing: Record<string, { count: number; amount: string }>;
  rent_roll: Array<{ invoice_number: string; tenant: string; property: string; branch: string; unit: string; due_date: string; days_overdue: number; ageing_bucket: string; amount_due: string }>;
  deposits_held: Array<{ tenant_id: number; tenant: string; branch: string; property: string; unit: string; security_deposit: string; utility_deposit: string; unclassified_deposit: string; total_held: string }>;
  arrears_pagination: { page: number; page_size: number; total: number; total_pages: number; has_previous: boolean; has_next: boolean };
  deposits_pagination: { page: number; page_size: number; total: number; total_pages: number; has_previous: boolean; has_next: boolean };
  filter_options: {
    branches: Array<{ id: number; name: string }>;
    properties: Array<{ id: number; name: string; branch_id: number }>;
  };
  operating_statement: Array<{ branch: string; revenue: string; expenses: string; net_operating_profit: string }>;
};

const currency = new Intl.NumberFormat('en-KE', { style: 'currency', currency: 'KES' });
const today = () => new Date().toISOString().slice(0, 10);
const inputClass = 'w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm';
const buttonClass = 'rounded-lg bg-emerald-800 px-3 py-2 text-sm font-bold text-white disabled:opacity-50';
const subheading = 'text-lg font-bold text-slate-900';

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, { credentials: 'same-origin', ...init });
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : body?.error;
    throw new Error(typeof detail === 'string' ? detail : `Request failed (${response.status}).`);
  }
  return body as T;
}

function post(body: object): RequestInit {
  return { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
}

export default function AccountantFinancePanel({ section, treasuryView = 'all' }: Props) {
  const [treasury, setTreasury] = useState<TreasuryData | null>(null);
  const [reports, setReports] = useState<ReportData | null>(null);
  const [from, setFrom] = useState(`${today().slice(0, 7)}-01`);
  const [to, setTo] = useState(today);
  const [branchId, setBranchId] = useState('');
  const [propertyId, setPropertyId] = useState('');
  const [ageBucket, setAgeBucket] = useState('');
  const [arrearsPage, setArrearsPage] = useState(1);
  const [depositsPage, setDepositsPage] = useState(1);
  const [depositSearch, setDepositSearch] = useState('');
  const [depositProperty, setDepositProperty] = useState('');
  const [depositStatus, setDepositStatus] = useState('');
  const [depositFrom, setDepositFrom] = useState('');
  const [depositTo, setDepositTo] = useState('');
  const [depositMinAmount, setDepositMinAmount] = useState('');
  const [depositMaxAmount, setDepositMaxAmount] = useState('');
  const [date, setDate] = useState(today);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const loadTreasury = useCallback(async () => {
    const result = await request<TreasuryData>(`/api/accountant/workflows/treasury?date=${date}`);
    setTreasury(result);
  }, [date]);
  const loadReports = useCallback(async () => {
    const params = new URLSearchParams({
      from,
      to,
      arrears_page: String(arrearsPage),
      deposits_page: String(depositsPage),
      page_size: '25',
    });
    if (branchId) params.set('branch_id', branchId);
    if (propertyId) params.set('property_id', propertyId);
    if (ageBucket) params.set('age_bucket', ageBucket);
    const result = await request<ReportData>(`/api/accountant/workflows/financial-reports?${params}`);
    setReports(result);
  }, [from, to, branchId, propertyId, ageBucket, arrearsPage, depositsPage]);

  function reportExportUrl(report: string) {
    const params = new URLSearchParams({ from, to, format: 'csv', report });
    if (report === 'rent-roll' || report === 'deposits') {
      if (branchId) params.set('branch_id', branchId);
      if (propertyId) params.set('property_id', propertyId);
    }
    if (report === 'rent-roll' && ageBucket) params.set('age_bucket', ageBucket);
    return `/api/accountant/workflows/financial-reports?${params}`;
  }

  useEffect(() => {
    setError(null);
    const load = section === 'treasury' ? loadTreasury : loadReports;
    void load().catch((failure) => setError(failure instanceof Error ? failure.message : 'Unable to load financial records.'));
  }, [section, loadReports, loadTreasury]);

  async function submit(event: FormEvent<HTMLFormElement>, url: string, success: string, refresh: () => Promise<void>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const body = Object.fromEntries(data.entries());
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await request(url, post(body));
      setNotice(success);
      form.reset();
      await refresh();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'The request could not be completed.');
    } finally {
      setBusy(false);
    }
  }

  async function recordRefund(event: FormEvent<HTMLFormElement>, settlementId: number) {
    await submit(
      event,
      `/api/move-outs/settlements/${settlementId}/payout`,
      'Payout reference recorded.',
      loadTreasury,
    );
  }

  const depositProperties = Array.from(new Set([
    ...(treasury?.deposit_refunds ?? []).map((refund) => refund.property),
    ...(treasury?.shortfalls ?? []).map((shortfall) => shortfall.property),
  ])).sort((left, right) => left.localeCompare(right));
  const matchesDepositFilters = (tenant: string, property: string, moveOutDate: string, amount: string) => {
    const search = depositSearch.trim().toLocaleLowerCase();
    const numericAmount = Number(amount);
    return (
      (!search || `${tenant} ${property}`.toLocaleLowerCase().includes(search)) &&
      (!depositProperty || property === depositProperty) &&
      (!depositFrom || moveOutDate >= depositFrom) &&
      (!depositTo || moveOutDate <= depositTo) &&
      (!depositMinAmount || numericAmount >= Number(depositMinAmount)) &&
      (!depositMaxAmount || numericAmount <= Number(depositMaxAmount))
    );
  };
  const filteredRefunds = (treasury?.deposit_refunds ?? []).filter((refund) =>
    (!depositStatus || refund.settlement_status === depositStatus) &&
    matchesDepositFilters(refund.tenant, refund.property, refund.move_out_date, refund.amount),
  );
  const filteredShortfalls = (treasury?.shortfalls ?? []).filter((shortfall) =>
    matchesDepositFilters(shortfall.tenant, shortfall.property, shortfall.move_out_date, shortfall.balance),
  );

  return (
    <div className="space-y-6">
      {notice && <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">{notice}</p>}
      {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-900">{error}</p>}
      {section !== 'reports' ? (
        <>
          {section === 'treasury' && <>
          <section className="grid gap-5 lg:grid-cols-2">
            {treasuryView !== 'sweeps' && <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className={subheading}>Manual cash & cheque close</h2>
              <p className="mt-1 text-sm text-slate-600">Compare cleared receipts with counted funds. Variances require an explanation; deposits require a bank reference.</p>
              <form onSubmit={(event) => void submit(event, '/api/accountant/workflows/cash-close', 'Daily close recorded.', loadTreasury)} className="mt-4 grid gap-3 sm:grid-cols-2">
                <label className="text-xs font-semibold">Close date<input className={inputClass} name="date" type="date" required value={date} onChange={(event) => setDate(event.target.value)} /></label>
                <div className="self-end text-xs text-slate-600">Expected cash: {currency.format(Number(treasury?.cash_close.expected_cash || 0))}<br />Expected cheques: {currency.format(Number(treasury?.cash_close.expected_cheques || 0))}</div>
                <label className="text-xs font-semibold">Counted cash<input className={inputClass} name="counted_cash" type="number" min="0" step="0.01" required /></label>
                <label className="text-xs font-semibold">Counted cheques<input className={inputClass} name="counted_cheques" type="number" min="0" step="0.01" required /></label>
                <label className="text-xs font-semibold">Cash banked<input className={inputClass} name="banked_cash" type="number" min="0" step="0.01" defaultValue="0" /></label>
                <label className="text-xs font-semibold">Cheques banked<input className={inputClass} name="banked_cheques" type="number" min="0" step="0.01" defaultValue="0" /></label>
                <label className="text-xs font-semibold">Bank deposit reference<input className={inputClass} name="bank_reference" maxLength={100} /></label>
                <label className="text-xs font-semibold">Variance explanation<textarea className={inputClass} name="notes" rows={2} /></label>
                <button className={buttonClass} disabled={busy || Boolean(treasury?.cash_close.closed_at)}>{treasury?.cash_close.closed_at ? 'Day closed' : 'Record cash close'}</button>
              </form>
              {treasury?.cash_close.closed_at && <p className="mt-3 text-xs text-emerald-800">Closed by {treasury.cash_close.prepared_by} at {new Date(treasury.cash_close.closed_at).toLocaleString()}.</p>}
            </div>}
            {treasuryView !== 'cash-close' && <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className={subheading}>Inter-pot bank sweep</h2>
              <p className="mt-1 text-sm text-slate-600">Posts a balanced journal and immutable transfer record between distinct agency pots.</p>
              <form onSubmit={(event) => void submit(event, '/api/accountant/workflows/transfers', 'Inter-pot transfer posted to the ledger.', loadTreasury)} className="mt-4 grid gap-3">
                <label className="text-xs font-semibold">From account<select className={inputClass} name="from_account_id" required defaultValue=""><option value="" disabled>Select account</option>{treasury?.accounts.map((account) => <option key={account.id} value={account.id}>{account.code} · {account.name} ({account.pot})</option>)}</select></label>
                <label className="text-xs font-semibold">To account<select className={inputClass} name="to_account_id" required defaultValue=""><option value="" disabled>Select account</option>{treasury?.accounts.map((account) => <option key={account.id} value={account.id}>{account.code} · {account.name} ({account.pot})</option>)}</select></label>
                <div className="grid gap-3 sm:grid-cols-3">
                  <label className="text-xs font-semibold">Amount<input className={inputClass} name="amount" type="number" min="0.01" step="0.01" required /></label>
                  <label className="text-xs font-semibold">Transfer date<input className={inputClass} name="transferred_at" type="date" defaultValue={date} required /></label>
                  <label className="text-xs font-semibold">Reference<input className={inputClass} name="reference" maxLength={100} required /></label>
                </div>
                <button className={buttonClass} disabled={busy}>Post transfer</button>
              </form>
            </div>}
          </section>
          </>}

          {section === 'deposits' && <>
          <section className="rounded-xl border border-slate-200 bg-white p-5">
            <h2 className={subheading}>Pot 3 refunds & exit shortfalls</h2>
            <p className="mt-1 text-sm text-slate-600">Refunds listed here require Manager approval first. Record the external payout reference after payment; this screen does not initiate M-Pesa or bank transfers.</p>
            <div className="mt-4 grid gap-3 rounded-lg bg-slate-50 p-3 sm:grid-cols-2 lg:grid-cols-4">
              <label className="text-xs font-semibold">Search tenant/property<input className={inputClass} value={depositSearch} onChange={(event) => setDepositSearch(event.target.value)} placeholder="Name or property" /></label>
              <label className="text-xs font-semibold">Property<select className={inputClass} value={depositProperty} onChange={(event) => setDepositProperty(event.target.value)}><option value="">All properties</option>{depositProperties.map((property) => <option key={property} value={property}>{property}</option>)}</select></label>
              <label className="text-xs font-semibold">Refund status<select className={inputClass} value={depositStatus} onChange={(event) => setDepositStatus(event.target.value)}><option value="">All statuses</option>{Array.from(new Set((treasury?.deposit_refunds ?? []).map((refund) => refund.settlement_status))).sort().map((status) => <option key={status} value={status}>{status.replaceAll('_', ' ')}</option>)}</select></label>
              <div className="grid grid-cols-2 gap-2">
                <label className="text-xs font-semibold">Move-out from<input className={inputClass} type="date" value={depositFrom} onChange={(event) => setDepositFrom(event.target.value)} /></label>
                <label className="text-xs font-semibold">Move-out to<input className={inputClass} type="date" value={depositTo} onChange={(event) => setDepositTo(event.target.value)} /></label>
              </div>
              <label className="text-xs font-semibold">Minimum amount / balance<input className={inputClass} type="number" min="0" step="0.01" value={depositMinAmount} onChange={(event) => setDepositMinAmount(event.target.value)} /></label>
              <label className="text-xs font-semibold">Maximum amount / balance<input className={inputClass} type="number" min="0" step="0.01" value={depositMaxAmount} onChange={(event) => setDepositMaxAmount(event.target.value)} /></label>
            </div>
            <div className="mt-4 overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full min-w-[900px] text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                  <tr><th className="px-3 py-2">Tenant</th><th className="px-3 py-2">Property</th><th className="px-3 py-2">Move-out</th><th className="px-3 py-2">Refund amount</th><th className="px-3 py-2">Status</th><th className="px-3 py-2">Action</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredRefunds.map((refund) => (
                    <tr key={refund.id}>
                      <td className="px-3 py-3 font-semibold">{refund.tenant}</td>
                      <td className="px-3 py-3">{refund.property}</td>
                      <td className="px-3 py-3">{refund.move_out_date}</td>
                      <td className="px-3 py-3">{currency.format(Number(refund.amount))}</td>
                      <td className="px-3 py-3 capitalize">{refund.settlement_status.replaceAll('_', ' ')}</td>
                      <td className="px-3 py-3">{refund.settlement_status === 'approved' ? <form onSubmit={(event) => void recordRefund(event, refund.settlement_id)} className="flex items-end gap-2"><label className="text-xs">Payout reference<input className={inputClass} name="payout_reference" maxLength={100} required /></label><label className="text-xs">Payout date<input className={inputClass} name="payout_date" type="date" defaultValue={date} required /></label><button className={buttonClass} disabled={busy}>Record payout</button></form> : '—'}</td>
                    </tr>
                  ))}
                  {filteredRefunds.length === 0 && <tr><td colSpan={6} className="px-3 py-5 text-center text-slate-500">{treasury?.deposit_refunds.length ? 'No refunds match these filters.' : 'No approved deposit refunds are awaiting payout.'}</td></tr>}
                </tbody>
              </table>
            </div>
            <div className="mt-5 border-t border-slate-200 pt-4">
              <h3 className="font-bold">Tenant exit shortfalls</h3>
              <div className="mt-3 overflow-x-auto rounded-lg border border-slate-200">
                <table className="w-full min-w-[900px] text-left text-sm">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                    <tr><th className="px-3 py-2">Tenant</th><th className="px-3 py-2">Property</th><th className="px-3 py-2">Move-out</th><th className="px-3 py-2">Original shortfall</th><th className="px-3 py-2">Collected</th><th className="px-3 py-2">Balance</th><th className="px-3 py-2">Action</th></tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredShortfalls.map((shortfall) => (
                      <tr key={shortfall.id}>
                        <td className="px-3 py-3 font-semibold">{shortfall.tenant}</td>
                        <td className="px-3 py-3">{shortfall.property}</td>
                        <td className="px-3 py-3">{shortfall.move_out_date}</td>
                        <td className="px-3 py-3">{currency.format(Number(shortfall.amount))}</td>
                        <td className="px-3 py-3">{currency.format(Number(shortfall.amount_collected))}</td>
                        <td className="px-3 py-3 font-semibold">{currency.format(Number(shortfall.balance))}</td>
                        <td className="px-3 py-3"><form onSubmit={(event) => void submit(event, `/api/accountant/workflows/shortfalls/${shortfall.id}/collections`, 'Shortfall collection posted.', loadTreasury)} className="grid min-w-[360px] gap-2 sm:grid-cols-2"><input className={inputClass} name="amount" type="number" min="0.01" max={shortfall.balance} step="0.01" placeholder="Amount" required /><select className={inputClass} name="account_id" required defaultValue=""><option value="" disabled>Pot 2 account</option>{treasury?.accounts.filter((account) => account.pot === 'landlord_trust').map((account) => <option key={account.id} value={account.id}>{account.code} · {account.name}</option>)}</select><input className={inputClass} name="reference" maxLength={100} placeholder="Payment reference" required /><div className="flex gap-2"><input className={inputClass} name="received_date" type="date" defaultValue={date} required /><button className={buttonClass} disabled={busy}>Record</button></div></form></td>
                      </tr>
                    ))}
                    {filteredShortfalls.length === 0 && <tr><td colSpan={7} className="px-3 py-5 text-center text-slate-500">{treasury?.shortfalls.length ? 'No shortfalls match these filters.' : 'No outstanding exit shortfalls.'}</td></tr>}
                  </tbody>
                </table>
              </div>
            </div>
          </section>
          </>}
          {section === 'treasury' && treasuryView !== 'cash-close' && <>
          <section className="rounded-xl border border-slate-200 bg-white p-5">
            <h2 className={subheading}>Recent inter-pot transfers</h2>
            <div className="mt-3 divide-y divide-slate-100">{treasury?.transfers.map((transfer) => <p key={transfer.id} className="py-2 text-sm">{transfer.transferred_at.slice(0, 10)} · {transfer.from_account} → {transfer.to_account} · {currency.format(Number(transfer.amount))} · {transfer.reference}</p>)}{treasury?.transfers.length === 0 && <p className="text-sm text-slate-500">No transfers recorded.</p>}</div>
          </section>
          </>}
        </>
      ) : (
        <section className="space-y-5">
          <form onSubmit={(event) => { event.preventDefault(); void loadReports().catch((failure) => setError(failure instanceof Error ? failure.message : 'Unable to load reports.')); }} className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-4">
            <label className="text-xs font-semibold">From<input className={inputClass} type="date" value={from} onChange={(event) => setFrom(event.target.value)} /></label>
            <label className="text-xs font-semibold">To<input className={inputClass} type="date" value={to} onChange={(event) => setTo(event.target.value)} /></label>
            <label className="text-xs font-semibold">Branch
              <select className={inputClass} value={branchId} onChange={(event) => { setBranchId(event.target.value); setPropertyId(''); setArrearsPage(1); setDepositsPage(1); }}>
                <option value="">All branches</option>
                {(reports?.filter_options?.branches ?? []).map((branch) => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
              </select>
            </label>
            <label className="text-xs font-semibold">Property
              <select className={inputClass} value={propertyId} onChange={(event) => { setPropertyId(event.target.value); setArrearsPage(1); setDepositsPage(1); }}>
                <option value="">All properties</option>
                {(reports?.filter_options?.properties ?? []).filter((property) => !branchId || String(property.branch_id) === branchId).map((property) => <option key={property.id} value={property.id}>{property.name}</option>)}
              </select>
            </label>
            <label className="text-xs font-semibold">Arrears age
              <select className={inputClass} value={ageBucket} onChange={(event) => { setAgeBucket(event.target.value); setArrearsPage(1); }}>
                <option value="">All ages</option>
                <option value="current">Current</option>
                <option value="1-30">1–30 days</option>
                <option value="31-60">31–60 days</option>
                <option value="61-90">61–90 days</option>
                <option value="90+">Over 90 days</option>
              </select>
            </label>
            <button className={buttonClass}>Refresh reports</button>
            <div className="flex flex-wrap gap-2">
              {(['trust', 'rent-roll', 'deposits', 'branch-profit'] as const).map((report) => <a key={report} className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-700" href={reportExportUrl(report)}>Export {report}</a>)}
              {(['quickbooks_csv', 'sage_csv', 'xero_csv'] as const).map((format) => <a key={format} className="rounded-lg border border-emerald-700 px-3 py-2 text-sm font-semibold text-emerald-900" href={`/api/accountant/workflows/financial-reports?from=${from}&to=${to}&format=${format}`}>{format.replace('_csv', '')} journals</a>)}
            </div>
          </form>
          <p className="text-xs text-slate-500">Financial summaries and statements cover the selected agency; branch, property, and age filters apply to the arrears and tenant-deposit ledgers.</p>
          {reports && <>
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-200 bg-white p-5"><h2 className={subheading}>Three-pot cash & solvency</h2><p className="mt-2 text-sm">Landlord trust cash {currency.format(Number(reports.trust_balance_sheet.landlord_trust_solvency.cash))} · open payables {currency.format(Number(reports.trust_balance_sheet.landlord_trust_solvency.open_payables))} · surplus {currency.format(Number(reports.trust_balance_sheet.landlord_trust_solvency.surplus))}</p><p className="mt-1 text-sm">Deposit trust cash {currency.format(Number(reports.trust_balance_sheet.deposit_trust_solvency.cash))} · deposits held {currency.format(Number(reports.trust_balance_sheet.deposit_trust_solvency.deposits_held))} · surplus {currency.format(Number(reports.trust_balance_sheet.deposit_trust_solvency.surplus))}</p>{(!reports.trust_balance_sheet.landlord_trust_solvency.bank_accounts_configured || !reports.trust_balance_sheet.deposit_trust_solvency.bank_accounts_configured) && <p className="mt-2 text-xs font-semibold text-amber-800">Configure bank accounts for each trust pot before treating solvency as verified.</p>}</div>
              <div className="rounded-xl border border-slate-200 bg-white p-5"><h2 className={subheading}>Arrears ageing</h2><div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-5">{Object.entries(reports.arrears_ageing).map(([bucket, values]) => <div key={bucket} className="rounded-lg bg-slate-50 p-3"><strong>{bucket}</strong><p className="text-xs">{values.count} invoices</p><p className="text-xs">{currency.format(Number(values.amount))}</p></div>)}</div></div>
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-200 bg-white p-5">
                <h2 className={subheading}>Tenant deposits held as of {reports.period.as_of}</h2>
                <p className="mt-1 text-xs text-slate-500">Balances are grouped by tenant. Older aggregate-only records are shown as unclassified instead of being assigned to a deposit type without evidence.</p>
                <div className="mt-3 overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="bg-slate-50 text-xs uppercase text-slate-600"><tr><th className="p-2">Tenant / unit</th><th className="p-2">Branch / property</th><th className="p-2 text-right">Security</th><th className="p-2 text-right">Utility</th><th className="p-2 text-right">Unclassified</th><th className="p-2 text-right">Total held</th></tr></thead>
                    <tbody className="divide-y divide-slate-100">
                      {reports.deposits_held.map((row) => <tr key={`${row.tenant_id}-${row.unit}`}><td className="p-2">{row.tenant}<br /><span className="text-xs text-slate-500">{row.unit}</span></td><td className="p-2">{row.branch}<br /><span className="text-xs text-slate-500">{row.property}</span></td><td className="p-2 text-right">{currency.format(Number(row.security_deposit))}</td><td className="p-2 text-right">{currency.format(Number(row.utility_deposit))}</td><td className="p-2 text-right">{currency.format(Number(row.unclassified_deposit))}</td><td className="p-2 text-right font-semibold">{currency.format(Number(row.total_held))}</td></tr>)}
                      {reports.deposits_held.length === 0 && <tr><td className="p-3 text-slate-500" colSpan={6}>No tenant deposit balances are recorded as of this date.</td></tr>}
                    </tbody>
                  </table>
                </div>
                <div className="mt-3 flex items-center justify-between text-xs text-slate-600">
                  <span>{reports.deposits_pagination.total} tenants · page {reports.deposits_pagination.page} of {Math.max(reports.deposits_pagination.total_pages, 1)}</span>
                  <div className="flex gap-2"><button type="button" className="rounded border px-2 py-1 disabled:opacity-40" disabled={!reports.deposits_pagination.has_previous} onClick={() => setDepositsPage((page) => page - 1)}>Previous</button><button type="button" className="rounded border px-2 py-1 disabled:opacity-40" disabled={!reports.deposits_pagination.has_next} onClick={() => setDepositsPage((page) => page + 1)}>Next</button></div>
                </div>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-5"><h2 className={subheading}>Agency operating statement</h2><div className="mt-3 space-y-2">{reports.operating_statement.map((row) => <p key={row.branch} className="border-b border-slate-100 py-2 text-sm">{row.branch} · Revenue {currency.format(Number(row.revenue))} · Expenses {currency.format(Number(row.expenses))} · Net {currency.format(Number(row.net_operating_profit))}</p>)}{reports.operating_statement.length === 0 && <p className="text-sm text-slate-500">No revenue or expense journal lines exist for this period.</p>}</div></div>
            </div>
            <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
              <table className="w-full text-left text-sm"><thead className="bg-slate-50 text-xs uppercase text-slate-600"><tr><th className="p-3">Invoice</th><th className="p-3">Tenant / property</th><th className="p-3">Branch / unit</th><th className="p-3">Due</th><th className="p-3">Age</th><th className="p-3 text-right">Amount</th></tr></thead><tbody className="divide-y divide-slate-100">{reports.rent_roll.map((row) => <tr key={row.invoice_number}><td className="p-3 font-mono">{row.invoice_number}</td><td className="p-3">{row.tenant}<br />{row.property}</td><td className="p-3">{row.branch} / {row.unit}</td><td className="p-3">{row.due_date}</td><td className="p-3">{row.ageing_bucket} · {row.days_overdue}d</td><td className="p-3 text-right">{currency.format(Number(row.amount_due))}</td></tr>)}{reports.rent_roll.length === 0 && <tr><td className="p-4 text-slate-500" colSpan={6}>No outstanding rent balances for this date.</td></tr>}</tbody></table>
              <div className="flex items-center justify-between border-t border-slate-100 p-3 text-xs text-slate-600">
                <span>{reports.arrears_pagination.total} invoices · page {reports.arrears_pagination.page} of {Math.max(reports.arrears_pagination.total_pages, 1)}</span>
                <div className="flex gap-2"><button type="button" className="rounded border px-2 py-1 disabled:opacity-40" disabled={!reports.arrears_pagination.has_previous} onClick={() => setArrearsPage((page) => page - 1)}>Previous</button><button type="button" className="rounded border px-2 py-1 disabled:opacity-40" disabled={!reports.arrears_pagination.has_next} onClick={() => setArrearsPage((page) => page + 1)}>Next</button></div>
              </div>
            </div>
          </>}
        </section>
      )}
    </div>
  );
}
