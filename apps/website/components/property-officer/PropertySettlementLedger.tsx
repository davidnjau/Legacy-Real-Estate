'use client';

import { useEffect, useMemo, useState } from 'react';
import { usePropertyOfficerPortal } from './PortalShell';
import { PortalLoading, PortalPagination, usePortalPagination } from './PortalUI';

type PropertyOption = { id: number; branch_id: number; name: string };
type MoveInRecord = {
  id: number;
  invoice_number: string;
  property_id: number;
  property_name: string;
  branch_name: string;
  unit_code: string;
  tenant_name: string;
  move_in_date: string;
  rent: string;
  fixed_utilities: string;
  rent_and_utilities: string;
  security_deposit: string;
  utility_deposits: string;
  deposit_lines: { description: string; amount: string }[];
  total: string;
  paid: string;
  balance: string;
  payment_status: string;
};
type MoveOutRecord = {
  id: number;
  number: string;
  revision: number;
  property_id: number;
  property_name: string;
  branch_name: string;
  unit_code: string;
  tenant_name: string;
  issued_at: string;
  refund_amount: string;
  status: string;
  deduction_from_deposit: string;
  payout_reference: string | null;
  payout_date: string | null;
};
type MoveInSummary = {
  records: number;
  rent_and_utilities: string;
  security_deposits: string;
  utility_deposits: string;
  invoiced: string;
  paid: string;
  balance: string;
};
type MoveOutSummary = {
  issued: string;
  refunded: string;
  issued_count: number;
  paid_count: number;
};
type ApiPayload<T> = T & { detail?: string; error?: string };

const currency = new Intl.NumberFormat('en-KE', {
  style: 'currency',
  currency: 'KES',
  maximumFractionDigits: 2,
});

function currentMonth() {
  const date = new Date();
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`;
}

async function getJson<T>(url: string): Promise<T> {
  const response = await fetch(url, { cache: 'no-store' });
  const contentType = response.headers.get('content-type') || '';
  if (!contentType.includes('json')) {
    throw new Error(`The ledger API returned ${contentType || 'an unknown response'} (HTTP ${response.status}).`);
  }
  const payload = await response.json() as ApiPayload<T>;
  if (!response.ok) throw new Error(payload.detail || payload.error || `Request failed with status ${response.status}.`);
  return payload;
}

function SummaryCard({ label, value }: { label: string; value: string | number }) {
  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <p className="text-xs font-bold uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-2 text-xl font-bold text-slate-900">
        {typeof value === 'number' ? value : currency.format(Number(value))}
      </p>
    </article>
  );
}

export default function PropertySettlementLedger({ mode }: { mode: 'move-in' | 'move-out' }) {
  const { agency, branchIds } = usePropertyOfficerPortal();
  const [properties, setProperties] = useState<PropertyOption[]>([]);
  const [month, setMonth] = useState(currentMonth);
  const [propertyId, setPropertyId] = useState('all');
  const [status, setStatus] = useState('all');
  const [search, setSearch] = useState('');
  const [moveIns, setMoveIns] = useState<MoveInRecord[]>([]);
  const [moveOuts, setMoveOuts] = useState<MoveOutRecord[]>([]);
  const [moveInSummary, setMoveInSummary] = useState<MoveInSummary | null>(null);
  const [moveOutSummary, setMoveOutSummary] = useState<MoveOutSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const branchKey = useMemo(() => [...branchIds].sort((a, b) => a - b).join(','), [branchIds]);

  useEffect(() => {
    if (!agency) return;
    let active = true;
    void getJson<{ properties: PropertyOption[] }>('/api/property-officer/properties')
      .then(({ properties: records }) => {
        if (!active) return;
        const accessible = records.filter((property) => branchIds.has(property.branch_id));
        setProperties(accessible);
        setPropertyId((selected) => selected === 'all' || accessible.some((item) => String(item.id) === selected) ? selected : 'all');
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : 'Unable to load properties.');
      });
    return () => {
      active = false;
    };
  }, [agency, branchIds, branchKey]);

  useEffect(() => {
    if (!agency) return;
    let active = true;
    const query = new URLSearchParams({ month, status });
    branchKey.split(',').filter(Boolean).forEach((id) => query.append('branch_id', id));
    if (propertyId !== 'all') query.set('property_id', propertyId);
    setLoading(true);
    setError('');
    void getJson<{
      ledger: MoveInRecord[] | MoveOutRecord[];
      summary: MoveInSummary | MoveOutSummary;
    }>(`/api/property-officer/${mode}-ledger?${query}`)
      .then((payload) => {
        if (!active) return;
        if (mode === 'move-in') {
          setMoveIns(payload.ledger as MoveInRecord[]);
          setMoveInSummary(payload.summary as MoveInSummary);
        } else {
          setMoveOuts(payload.ledger as MoveOutRecord[]);
          setMoveOutSummary(payload.summary as MoveOutSummary);
        }
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : `Unable to load the ${mode} ledger.`);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [agency, branchKey, mode, month, propertyId, status]);

  const filteredMoveIns = useMemo(() => {
    const query = search.trim().toLowerCase();
    return moveIns.filter((row) => !query || [
      row.invoice_number, row.property_name, row.branch_name, row.unit_code, row.tenant_name,
    ].join(' ').toLowerCase().includes(query));
  }, [moveIns, search]);
  const filteredMoveOuts = useMemo(() => {
    const query = search.trim().toLowerCase();
    return moveOuts.filter((row) => !query || [
      row.number, row.property_name, row.branch_name, row.unit_code, row.tenant_name,
      row.payout_reference || '',
    ].join(' ').toLowerCase().includes(query));
  }, [moveOuts, search]);
  const moveInPagination = usePortalPagination(filteredMoveIns);
  const moveOutPagination = usePortalPagination(filteredMoveOuts);

  return (
    <main className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      <section className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 sm:grid-cols-4">
        <label className="text-xs font-semibold text-slate-600">{mode === 'move-in' ? 'Move-in month' : 'Refund month'}
          <input type="month" max={currentMonth()} value={month} onChange={(event) => setMonth(event.target.value)} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-normal" />
        </label>
        <label className="text-xs font-semibold text-slate-600">Property
          <select value={propertyId} onChange={(event) => setPropertyId(event.target.value)} className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal">
            <option value="all">All properties</option>
            {properties.map((property) => <option key={property.id} value={property.id}>{property.name}</option>)}
          </select>
        </label>
        <label className="text-xs font-semibold text-slate-600">{mode === 'move-in' ? 'Payment status' : 'Refund status'}
          <select value={status} onChange={(event) => setStatus(event.target.value)} className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal">
            <option value="all">All statuses</option>
            {mode === 'move-in' ? (
              <>
                <option value="unpaid">Not paid</option>
                <option value="partial">Partially paid</option>
                <option value="cleared">Cleared</option>
              </>
            ) : (
              <>
                <option value="issued">Issued · awaiting payout</option>
                <option value="paid">Refunded</option>
              </>
            )}
          </select>
        </label>
        <label className="text-xs font-semibold text-slate-600">Search ledger
          <input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Tenant, unit, invoice" className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-normal" />
        </label>
      </section>

      {error && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</p>}
      {loading ? <PortalLoading label={`Loading ${mode} ledger`} rows={5} /> : mode === 'move-in' ? (
        <>
          {moveInSummary && (
            <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <SummaryCard label="Monthly rent + fixed utilities" value={moveInSummary.rent_and_utilities} />
              <SummaryCard label="Security deposits" value={moveInSummary.security_deposits} />
              <SummaryCard label="Utility deposits" value={moveInSummary.utility_deposits} />
              <SummaryCard label="Total move-in invoices" value={moveInSummary.invoiced} />
              <SummaryCard label="Collected" value={moveInSummary.paid} />
              <SummaryCard label="Outstanding" value={moveInSummary.balance} />
              <SummaryCard label="Move-in records" value={moveInSummary.records} />
            </section>
          )}
          <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1150px] text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                  <tr>{['Invoice', 'Move-in', 'Tenant', 'Property / unit', 'Monthly rent', 'Fixed utilities', 'Security deposit', 'Utility deposits', 'Total', 'Paid', 'Balance', 'Status'].map((label) => <th key={label} className="px-3 py-3">{label}</th>)}</tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {moveInPagination.pageRecords.map((row) => (
                    <tr key={row.id}>
                      <td className="px-3 py-3 font-mono font-semibold">{row.invoice_number}</td>
                      <td className="px-3 py-3">{row.move_in_date}</td>
                      <td className="px-3 py-3">{row.tenant_name}</td>
                      <td className="px-3 py-3">{row.property_name} · {row.unit_code}<span className="block text-xs text-slate-500">{row.branch_name}</span></td>
                      <td className="px-3 py-3">{currency.format(Number(row.rent))}</td>
                      <td className="px-3 py-3">{currency.format(Number(row.fixed_utilities))}</td>
                      <td className="px-3 py-3">{currency.format(Number(row.security_deposit))}</td>
                      <td className="px-3 py-3">{row.deposit_lines.filter((line) => !line.description.toLowerCase().includes('security')).map((line) => `${line.description}: ${currency.format(Number(line.amount))}`).join(', ') || currency.format(Number(row.utility_deposits))}</td>
                      <td className="px-3 py-3 font-semibold">{currency.format(Number(row.total))}</td>
                      <td className="px-3 py-3">{currency.format(Number(row.paid))}</td>
                      <td className="px-3 py-3">{currency.format(Number(row.balance))}</td>
                      <td className="px-3 py-3">{row.payment_status.replaceAll('_', ' ')}</td>
                    </tr>
                  ))}
                  {filteredMoveIns.length === 0 && <tr><td colSpan={12} className="px-4 py-8 text-center text-slate-500">No move-in invoices found for this month and scope.</td></tr>}
                </tbody>
              </table>
            </div>
            <PortalPagination {...moveInPagination} total={filteredMoveIns.length} onPageChange={moveInPagination.setPage} onPageSizeChange={moveInPagination.setPageSize} />
          </section>
        </>
      ) : (
        <>
          {moveOutSummary && (
            <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <SummaryCard label="Refund invoices issued" value={moveOutSummary.issued} />
              <SummaryCard label="Refunds paid" value={moveOutSummary.refunded} />
              <SummaryCard label="Invoices issued" value={moveOutSummary.issued_count} />
              <SummaryCard label="Payouts recorded" value={moveOutSummary.paid_count} />
            </section>
          )}
          <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1000px] text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                  <tr>{['Refund invoice', 'Tenant', 'Property / unit', 'Issued', 'Refund', 'Deposit deductions', 'Status', 'Payout date', 'Reference'].map((label) => <th key={label} className="px-3 py-3">{label}</th>)}</tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {moveOutPagination.pageRecords.map((row) => (
                    <tr key={row.id}>
                      <td className="px-3 py-3 font-mono font-semibold">{row.number}<span className="block text-xs font-normal text-slate-500">Revision {row.revision}</span></td>
                      <td className="px-3 py-3">{row.tenant_name}</td>
                      <td className="px-3 py-3">{row.property_name} · {row.unit_code}<span className="block text-xs text-slate-500">{row.branch_name}</span></td>
                      <td className="px-3 py-3">{new Date(row.issued_at).toLocaleDateString()}</td>
                      <td className="px-3 py-3 font-semibold">{currency.format(Number(row.refund_amount))}</td>
                      <td className="px-3 py-3">{currency.format(Number(row.deduction_from_deposit))}</td>
                      <td className="px-3 py-3">{row.status}</td>
                      <td className="px-3 py-3">{row.payout_date || '—'}</td>
                      <td className="px-3 py-3">{row.payout_reference || '—'}</td>
                    </tr>
                  ))}
                  {filteredMoveOuts.length === 0 && <tr><td colSpan={9} className="px-4 py-8 text-center text-slate-500">No move-out refund invoices found for this month and scope.</td></tr>}
                </tbody>
              </table>
            </div>
            <PortalPagination {...moveOutPagination} total={filteredMoveOuts.length} onPageChange={moveOutPagination.setPage} onPageSizeChange={moveOutPagination.setPageSize} />
          </section>
        </>
      )}
    </main>
  );
}
