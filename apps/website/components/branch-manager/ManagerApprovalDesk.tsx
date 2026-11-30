'use client';

import { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, CircleAlert, LoaderCircle, RefreshCw, ShieldCheck, XCircle } from 'lucide-react';
import AgreementTermApprovals from './AgreementTermApprovals';

type ApprovalTab = 'remittances' | 'move-outs' | 'waivers' | 'blacklist' | 'agreement-terms';
type Summary = Record<string, string>;
type RemittanceProperty = {
  property_id: number;
  property_name?: string;
  property?: string;
  base_rent_collected?: string;
  commission_amount?: string;
  expenses_amount?: string;
  mri_withheld?: string;
  vat_amount?: string;
  opening_deficit?: string;
  closing_deficit?: string;
  net_payout?: string;
};
type Remittance = {
  id: number;
  landlord: { id: number; name: string };
  branch_name: string;
  period_start: string;
  period_end: string;
  revision: number;
  summary: Summary;
  properties: RemittanceProperty[];
  prepared_by_name: string;
  can_review: boolean;
};
type InspectionPhoto = { index: number; caption: string; content_type: string | null };
type MoveOutRefund = {
  id: number;
  property_name: string;
  branch_name: string;
  tenant_name: string;
  unit_code: string;
  actual_move_out_date: string;
  deposit_balance: string;
  arrears_amount: string;
  utility_amount: string;
  damages_amount: string;
  deduction_from_deposit: string;
  refund_amount: string;
  shortfall_amount: string;
  prepared_by_name: string;
  can_review: boolean;
  exit_inspection: {
    id: number;
    title: string;
    findings: string;
    recommendations: string;
    checklist: Array<{ title?: string; status?: string; notes?: string }>;
    photos: InspectionPhoto[];
  };
  damage_items: Array<{ description?: string; amount?: string }>;
  final_readings: Array<{ utility_type?: string; current_value?: string }>;
};
type Waiver = {
  id: number;
  invoice_number: string | null;
  property_name: string;
  branch_name: string;
  unit_code: string;
  tenant_name: string | null;
  period_start: string;
  amount: string;
  reason: string;
  requested_by_name: string;
  can_review: boolean;
};
type BlacklistReview = {
  id: number;
  tenant_id: number;
  tenant_name: string;
  branch_name: string;
  reason: string;
  evidence_summary: string;
  documents: Array<{ id: number; name: string; document_type: string }>;
  requested_by_name: string;
  can_review: boolean;
};
type ApprovalQueue = {
  remittance_runs: Remittance[];
  move_out_refunds: MoveOutRefund[];
  waivers: Waiver[];
  blacklist_reviews: BlacklistReview[];
};

const currency = new Intl.NumberFormat('en-KE', {
  style: 'currency',
  currency: 'KES',
  maximumFractionDigits: 2,
});
const tabs: Array<{ id: ApprovalTab; label: string }> = [
  { id: 'remittances', label: 'Landlord remittances' },
  { id: 'move-outs', label: 'Move-out refunds' },
  { id: 'waivers', label: 'Waivers & credit notes' },
  { id: 'blacklist', label: 'Tenant blacklist reviews' },
  { id: 'agreement-terms', label: 'Commission / rent edits' },
];

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...init });
  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    throw new Error(`The approval service returned an invalid response (HTTP ${response.status}).`);
  }
  if (!response.ok) {
    const data = payload as { error?: unknown; detail?: unknown; title?: unknown } | null;
    const message = typeof data?.error === 'string'
      ? data.error
      : typeof data?.detail === 'string'
        ? data.detail
        : typeof data?.title === 'string'
          ? data.title
          : `Approval request failed (HTTP ${response.status}).`;
    throw new Error(message);
  }
  return payload as T;
}

function amount(value?: string | null) {
  return currency.format(Number(value || 0));
}

function DecisionBar({
  id,
  category,
  canReview,
  reason,
  busy,
  onReason,
  onDecision,
}: {
  id: string;
  category: ApprovalTab;
  canReview: boolean;
  reason: string;
  busy: boolean;
  onReason: (value: string) => void;
  onDecision: (category: ApprovalTab, id: string, action: 'approve' | 'reject', reason: string) => void;
}) {
  if (!canReview) {
    return <p className="mt-4 rounded-lg bg-amber-50 p-3 text-xs font-semibold text-amber-900">You submitted this request or have a personal interest in it. Another manager must review it.</p>;
  }
  return (
    <div className="mt-4 grid gap-2 border-t border-slate-100 pt-4 sm:grid-cols-[minmax(0,1fr)_auto]">
      <label className="text-xs font-semibold text-slate-600">
        Decision reason (required)
        <textarea
          className="mt-1 min-h-16 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-normal text-slate-900 outline-none focus:border-emerald-700"
          value={reason}
          onChange={(event) => onReason(event.target.value)}
          maxLength={1000}
          required
        />
      </label>
      <div className="flex items-end gap-2">
        <button
          type="button"
          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-800 px-3 py-2 text-sm font-bold text-white disabled:opacity-50"
          disabled={busy || !reason.trim()}
          onClick={() => onDecision(category, id, 'approve', reason)}
        >
          {busy ? <LoaderCircle size={15} className="animate-spin" /> : <CheckCircle2 size={15} />} Approve
        </button>
        <button
          type="button"
          className="inline-flex items-center gap-1.5 rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm font-bold text-red-800 disabled:opacity-50"
          disabled={busy || !reason.trim()}
          onClick={() => onDecision(category, id, 'reject', reason)}
        >
          <XCircle size={15} /> Reject
        </button>
      </div>
    </div>
  );
}

export default function ManagerApprovalDesk({ branchId }: { branchId?: string } = {}) {
  const [activeTab, setActiveTab] = useState<ApprovalTab>('remittances');
  const [queue, setQueue] = useState<ApprovalQueue>({
    remittance_runs: [],
    move_out_refunds: [],
    waivers: [],
    blacklist_reviews: [],
  });
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadQueue = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const query = branchId ? `?branch_id=${encodeURIComponent(branchId)}` : '';
      const result = await requestJson<ApprovalQueue>(`/api/manager/approvals${query}`);
      setQueue(result);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Unable to load branch approvals.');
    } finally {
      setLoading(false);
    }
  }, [branchId]);

  useEffect(() => {
    void loadQueue();
  }, [loadQueue]);

  async function decide(
    category: ApprovalTab,
    id: string,
    action: 'approve' | 'reject',
    reason: string,
  ) {
    const key = `${category}:${id}`;
    setBusyKey(key);
    setError(null);
    setNotice(null);
    const body = JSON.stringify(
      category === 'waivers'
        || category === 'blacklist'
        ? { decision: action === 'approve' ? 'approved' : 'rejected', reason: reason.trim() }
        : { action, review_note: reason.trim(), reason: reason.trim() },
    );
    const endpoint = category === 'remittances'
      ? `/api/landlord/remittances/${id}/decision`
      : category === 'move-outs'
        ? `/api/move-outs/settlements/${id}/decision`
        : category === 'blacklist'
          ? `/api/manager/tenant-blacklist-reviews/${id}/decision`
          : `/api/property-officer/billing/waivers/${id}`;
    try {
      await requestJson(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body,
      });
      const label = category === 'remittances'
        ? 'Remittance'
        : category === 'move-outs'
          ? 'Move-out refund'
          : category === 'blacklist'
            ? 'Tenant blacklist review'
            : 'Waiver';
      setNotice(`${label} ${action === 'approve' ? 'approved' : 'rejected'}.`);
      await loadQueue();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Unable to record the approval decision.');
    } finally {
      setBusyKey(null);
    }
  }

  const pendingCount = queue.remittance_runs.length
    + queue.move_out_refunds.length
    + queue.waivers.length
    + queue.blacklist_reviews.length;
  const tabCount = (tab: ApprovalTab) => (
    tab === 'remittances' ? queue.remittance_runs.length
      : tab === 'move-outs' ? queue.move_out_refunds.length
      : tab === 'waivers' ? queue.waivers.length
        : tab === 'blacklist' ? queue.blacklist_reviews.length
          : undefined
  );

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs font-bold uppercase tracking-widest text-emerald-800">Branch Manager · Checker</p>
          <h1 className="mt-1 text-2xl font-bold text-slate-950">Approval desk</h1>
          <p className="mt-1 text-sm text-slate-600">Review requests within your authorized branch scope. The requester cannot approve or reject their own request.</p>
        </div>
        <div className="flex items-center gap-3">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-2 text-xs font-bold text-emerald-900"><ShieldCheck size={15} /> {pendingCount} pending operational requests</span>
          <button type="button" onClick={() => void loadQueue()} disabled={loading} className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 disabled:opacity-50">
            <RefreshCw size={15} className={loading ? 'animate-spin' : ''} /> Refresh
          </button>
        </div>
      </header>

      {error && <div role="alert" className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-900"><CircleAlert size={17} className="mt-0.5 shrink-0" />{error}</div>}
      {notice && <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">{notice}</div>}

      <nav className="flex gap-2 overflow-x-auto border-b border-slate-200" aria-label="Approval categories">
        {tabs.map((tab) => (
          <button
            type="button"
            key={tab.id}
            className={`whitespace-nowrap border-b-2 px-3 py-3 text-sm font-semibold ${activeTab === tab.id ? 'border-emerald-800 text-emerald-900' : 'border-transparent text-slate-600 hover:text-slate-900'}`}
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label}{tabCount(tab.id) !== undefined ? ` (${tabCount(tab.id)})` : ''}
          </button>
        ))}
      </nav>

      {activeTab === 'agreement-terms' ? (
        <AgreementTermApprovals />
      ) : loading ? (
        <div className="flex items-center gap-2 rounded-xl bg-white p-5 text-sm text-slate-600"><LoaderCircle size={17} className="animate-spin" /> Loading approvals…</div>
      ) : activeTab === 'remittances' ? (
        queue.remittance_runs.length === 0 ? <EmptyState>No landlord remittance runs are awaiting review.</EmptyState> : (
          <div className="space-y-3">
            {queue.remittance_runs.map((item) => {
              const key = `remittances:${item.id}`;
              return (
                <article key={item.id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h2 className="font-bold text-slate-950">{item.landlord.name} · {item.branch_name}</h2>
                      <p className="mt-1 text-xs text-slate-500">{item.period_start} to {item.period_end} · Revision {item.revision} · Prepared by {item.prepared_by_name}</p>
                    </div>
                    <strong className="text-lg text-slate-950">{amount(item.summary.net_payout)}</strong>
                  </div>
                  <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
                    <Metric label="Collections" value={item.summary.collected_invoice_allocations} />
                    <Metric label="Commission" value={item.summary.commission} />
                    <Metric label="Expenses" value={item.summary.expenses} />
                    <Metric label="VAT" value={item.summary.vat} />
                    <Metric label="MRI withheld" value={item.summary.tax} />
                  </div>
                  <details className="mt-3 rounded-lg bg-slate-50 p-3">
                    <summary className="cursor-pointer text-sm font-semibold text-slate-800">Inspect property calculations ({item.properties.length})</summary>
                    <div className="mt-3 space-y-2">
                      {item.properties.map((property) => (
                        <div key={property.property_id} className="rounded-md border border-slate-200 bg-white p-3">
                          <strong className="text-sm">{property.property_name || property.property || `Property #${property.property_id}`}</strong>
                          <div className="mt-2 grid gap-2 text-xs sm:grid-cols-2 lg:grid-cols-4">
                            <Metric label="Collected rent" value={property.base_rent_collected} />
                            <Metric label="Commission" value={property.commission_amount} />
                            <Metric label="Expenses" value={property.expenses_amount} />
                            <Metric label="MRI" value={property.mri_withheld} />
                            <Metric label="VAT" value={property.vat_amount} />
                            <Metric label="Opening deficit" value={property.opening_deficit} />
                            <Metric label="Closing deficit" value={property.closing_deficit} />
                            <Metric label="Net payout" value={property.net_payout} />
                          </div>
                        </div>
                      ))}
                    </div>
                  </details>
                  <DecisionBar
                    id={String(item.id)}
                    category="remittances"
                    canReview={item.can_review}
                    reason={reasons[key] || ''}
                    busy={busyKey === key}
                    onReason={(value) => setReasons((current) => ({ ...current, [key]: value }))}
                    onDecision={decide}
                  />
                </article>
              );
            })}
          </div>
        )
      ) : activeTab === 'move-outs' ? (
        queue.move_out_refunds.length === 0 ? <EmptyState>No move-out deposit refunds are awaiting review.</EmptyState> : (
          <div className="space-y-3">
            {queue.move_out_refunds.map((item) => {
              const key = `move-outs:${item.id}`;
              return (
                <article key={item.id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h2 className="font-bold text-slate-950">{item.tenant_name} · {item.property_name} / {item.unit_code}</h2>
                      <p className="mt-1 text-xs text-slate-500">{item.branch_name} · Move-out {item.actual_move_out_date} · Prepared by {item.prepared_by_name}</p>
                    </div>
                    <strong className="text-lg text-slate-950">Refund {amount(item.refund_amount)}</strong>
                  </div>
                  <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
                    <Metric label="Deposit held" value={item.deposit_balance} />
                    <Metric label="Arrears" value={item.arrears_amount} />
                    <Metric label="Utilities" value={item.utility_amount} />
                    <Metric label="Damages" value={item.damages_amount} />
                    <Metric label="Shortfall" value={item.shortfall_amount} />
                  </div>
                  <details className="mt-3 rounded-lg bg-slate-50 p-3">
                    <summary className="cursor-pointer text-sm font-semibold text-slate-800">Inspect exit evidence</summary>
                    <div className="mt-3 space-y-3">
                      <div>
                        <h3 className="text-xs font-bold uppercase text-slate-600">{item.exit_inspection.title}</h3>
                        <p className="mt-1 whitespace-pre-wrap text-sm text-slate-700">{item.exit_inspection.findings || 'No findings provided.'}</p>
                        {item.exit_inspection.recommendations && <p className="mt-1 text-xs text-slate-600">Recommendations: {item.exit_inspection.recommendations}</p>}
                      </div>
                      {item.damage_items.length > 0 && (
                        <ul className="list-inside list-disc text-xs text-slate-700">
                          {item.damage_items.map((damage, index) => <li key={`${damage.description}-${index}`}>{damage.description} · {amount(damage.amount)}</li>)}
                        </ul>
                      )}
                      {item.exit_inspection.checklist.length > 0 && (
                        <ul className="grid gap-1 text-xs text-slate-700 sm:grid-cols-2">
                          {item.exit_inspection.checklist.map((check, index) => <li key={`${check.title}-${index}`}>{check.title}: {check.status}{check.notes ? ` · ${check.notes}` : ''}</li>)}
                        </ul>
                      )}
                      {item.exit_inspection.photos.length > 0 && (
                        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                          {item.exit_inspection.photos.map((photo) => (
                            <figure key={photo.index} className="overflow-hidden rounded-lg border border-slate-200 bg-white">
                              <img
                                src={`/api/manager/approvals/inspections/${item.exit_inspection.id}/photos/${photo.index}`}
                                alt={photo.caption || `Exit inspection photo ${photo.index + 1}`}
                                className="h-48 w-full object-cover"
                              />
                              {photo.caption && <figcaption className="p-2 text-xs text-slate-600">{photo.caption}</figcaption>}
                            </figure>
                          ))}
                        </div>
                      )}
                    </div>
                  </details>
                  <DecisionBar
                    id={String(item.id)}
                    category="move-outs"
                    canReview={item.can_review}
                    reason={reasons[key] || ''}
                    busy={busyKey === key}
                    onReason={(value) => setReasons((current) => ({ ...current, [key]: value }))}
                    onDecision={decide}
                  />
                </article>
              );
            })}
          </div>
        )
      ) : activeTab === 'waivers' ? (
        queue.waivers.length === 0 ? <EmptyState>No waivers or credit notes are awaiting review.</EmptyState> : (
          <div className="space-y-3">
            {queue.waivers.map((item) => {
              const key = `waivers:${item.id}`;
              return (
                <article key={item.id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h2 className="font-bold text-slate-950">{item.tenant_name || 'Tenant'} · {item.property_name} / {item.unit_code}</h2>
                      <p className="mt-1 text-xs text-slate-500">{item.branch_name} · {item.period_start} · {item.invoice_number ? `Invoice ${item.invoice_number} · ` : ''}Requested by {item.requested_by_name}</p>
                    </div>
                    <strong className="text-lg text-slate-950">{amount(item.amount)}</strong>
                  </div>
                  <div className="mt-3 rounded-lg bg-slate-50 p-3">
                    <p className="text-xs font-bold uppercase text-slate-600">Justification</p>
                    <p className="mt-1 whitespace-pre-wrap text-sm text-slate-800">{item.reason}</p>
                  </div>
                  <DecisionBar
                    id={String(item.id)}
                    category="waivers"
                    canReview={item.can_review}
                    reason={reasons[key] || ''}
                    busy={busyKey === key}
                    onReason={(value) => setReasons((current) => ({ ...current, [key]: value }))}
                    onDecision={decide}
                  />
                </article>
              );
            })}
          </div>
        )
      ) : (
        queue.blacklist_reviews.length === 0 ? <EmptyState>No tenant blacklist reviews are awaiting decision.</EmptyState> : (
          <div className="space-y-3">
            {queue.blacklist_reviews.map((item) => {
              const key = `blacklist:${item.id}`;
              return (
                <article key={item.id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h2 className="font-bold text-slate-950">{item.tenant_name} · {item.branch_name}</h2>
                      <p className="mt-1 text-xs text-slate-500">Requested by {item.requested_by_name}</p>
                    </div>
                    <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-bold text-amber-900">Former tenant review</span>
                  </div>
                  <div className="mt-3 grid gap-3 md:grid-cols-2">
                    <div className="rounded-lg bg-slate-50 p-3">
                      <h3 className="text-xs font-bold uppercase text-slate-600">Reason</h3>
                      <p className="mt-1 whitespace-pre-wrap text-sm text-slate-800">{item.reason}</p>
                    </div>
                    <div className="rounded-lg bg-slate-50 p-3">
                      <h3 className="text-xs font-bold uppercase text-slate-600">Documented history</h3>
                      <p className="mt-1 whitespace-pre-wrap text-sm text-slate-800">{item.evidence_summary}</p>
                    </div>
                  </div>
                  {item.documents.length > 0 && (
                    <ul className="mt-3 flex flex-wrap gap-2">
                      {item.documents.map((document) => (
                        <li key={document.id}>
                          <a
                            className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-emerald-900 underline"
                            href={`/api/property-officer/tenants/${item.tenant_id}/documents/${document.id}`}
                          >
                            {document.name}
                          </a>
                        </li>
                      ))}
                    </ul>
                  )}
                  <DecisionBar
                    id={String(item.id)}
                    category="blacklist"
                    canReview={item.can_review}
                    reason={reasons[key] || ''}
                    busy={busyKey === key}
                    onReason={(value) => setReasons((current) => ({ ...current, [key]: value }))}
                    onDecision={decide}
                  />
                </article>
              );
            })}
          </div>
        )
      )}
    </div>
  );
}

function Metric({ label, value }: { label: string; value?: string }) {
  return (
    <div className="rounded-lg bg-slate-50 p-2.5">
      <span className="block text-xs capitalize text-slate-500">{label}</span>
      <strong className="text-sm">{value == null ? '—' : amount(value)}</strong>
    </div>
  );
}

function EmptyState({ children }: { children: string }) {
  return <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">{children}</div>;
}
