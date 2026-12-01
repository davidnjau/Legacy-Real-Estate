'use client';

import { RefreshCw } from 'lucide-react';

export type MoveOutSettlement = {
  id: number;
  property_name: string;
  unit_code: string;
  paybill_number: string | null;
  actual_move_out_date: string;
  notice_status: string;
  inspection_completed_at: string | null;
  settlement_reviewed_at: string | null;
  deposit_balance: string;
  arrears_amount: string;
  utility_amount: string;
  damages_amount: string;
  deduction_from_deposit: string;
  refund_amount: string;
  shortfall_amount: string;
  shortfall_balance: string;
  final_readings: {
    utility_type: string;
    name: string;
    current_value: string;
    amount: string;
  }[];
  damage_items: { description: string; amount: string }[];
  maintenance_required: boolean;
  inspection_photos: { index: number; caption: string }[];
  status: string;
  payout_reference: string | null;
  payout_date: string | null;
  rejection_reason: string;
};

type Props = {
  settlements: MoveOutSettlement[];
  dedicated?: boolean;
  refreshing?: boolean;
  onRefresh?: () => void;
};

const currency = new Intl.NumberFormat('en-KE', {
  style: 'currency',
  currency: 'KES',
  maximumFractionDigits: 0,
});

function formatDate(value: string | null) {
  if (!value) return '—';
  return new Date(`${value.slice(0, 10)}T00:00:00`).toLocaleDateString('en-KE', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

function SettlementCards({ settlements }: Pick<Props, 'settlements'>) {
  return (
    <div className="space-y-4">
      {settlements.map((settlement) => {
        const payoutRecorded = settlement.status === 'paid';
        const milestones = [
          ['Notice recorded', true],
          ['Exit inspection', Boolean(settlement.inspection_completed_at)],
          ['Ledger reconciliation', ['awaiting_approval', 'approved', 'paid'].includes(settlement.status)],
          ['Management approval', settlement.status === 'approved' || payoutRecorded],
          [
            Number(settlement.refund_amount) > 0 ? 'Refund payout recorded' : 'Settlement recorded',
            payoutRecorded,
          ],
        ] as const;

        return (
          <article key={settlement.id} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <header className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="font-semibold text-slate-900">{settlement.property_name} · {settlement.unit_code}</h2>
                <p className="mt-1 text-sm text-slate-500">
                  Moved out {formatDate(settlement.actual_move_out_date)} · {settlement.status.replaceAll('_', ' ')}
                </p>
              </div>
              <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-800">
                {settlement.maintenance_required ? 'Under maintenance' : 'Vacancy processing'}
              </span>
            </header>
            <ol className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
              {milestones.map(([label, complete]) => (
                <li key={label} className={`rounded-lg p-3 text-sm ${complete ? 'bg-emerald-50 text-emerald-800' : 'bg-slate-50 text-slate-500'}`}>
                  <span className="block text-xs font-semibold uppercase">{complete ? 'Complete' : 'Pending'}</span>
                  <span className="mt-1 block font-medium">{label}</span>
                </li>
              ))}
            </ol>
            <dl className="grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
              <div><dt className="text-slate-500">Deposit held</dt><dd className="font-semibold">{currency.format(Number(settlement.deposit_balance))}</dd></div>
              <div><dt className="text-slate-500">Arrears</dt><dd className="font-semibold">{currency.format(Number(settlement.arrears_amount))}</dd></div>
              <div><dt className="text-slate-500">Final utilities</dt><dd className="font-semibold">{currency.format(Number(settlement.utility_amount))}</dd></div>
              <div><dt className="text-slate-500">Damage deductions</dt><dd className="font-semibold">{currency.format(Number(settlement.damages_amount))}</dd></div>
              <div><dt className="text-slate-500">Deducted from deposit</dt><dd className="font-semibold">{currency.format(Number(settlement.deduction_from_deposit))}</dd></div>
              <div><dt className="text-slate-500">Refund due</dt><dd className="font-semibold text-emerald-700">{currency.format(Number(settlement.refund_amount))}</dd></div>
              <div><dt className="text-slate-500">Outstanding shortfall</dt><dd className="font-semibold text-red-700">{currency.format(Number(settlement.shortfall_balance))}</dd></div>
              <div><dt className="text-slate-500">Payout reference</dt><dd className="font-mono text-xs">{settlement.payout_reference || '—'}</dd></div>
            </dl>
            {settlement.damage_items.length > 0 && (
              <div>
                <h3 className="text-sm font-semibold text-slate-800">Itemized damage findings</h3>
                <ul className="mt-2 space-y-1 text-sm text-slate-600">
                  {settlement.damage_items.map((item, index) => (
                    <li key={`${item.description}-${index}`} className="flex justify-between gap-3">
                      <span>{item.description}</span><span>{currency.format(Number(item.amount))}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {settlement.final_readings.length > 0 && (
              <div>
                <h3 className="text-sm font-semibold text-slate-800">Final utility readings</h3>
                <ul className="mt-2 space-y-1 text-sm text-slate-600">
                  {settlement.final_readings.map((reading) => (
                    <li key={reading.utility_type}>
                      {reading.name}: {reading.current_value} · {currency.format(Number(reading.amount))}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {settlement.inspection_photos.length > 0 && (
              <div>
                <h3 className="text-sm font-semibold text-slate-800">Exit inspection photos</h3>
                <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {settlement.inspection_photos.map((photo) => (
                    <a
                      key={photo.index}
                      href={`/api/tenant/move-out-settlements/${settlement.id}/photos/${photo.index}`}
                      target="_blank"
                      rel="noreferrer"
                      className="rounded-lg border border-slate-200 p-2 text-sm text-emerald-800 hover:bg-emerald-50"
                    >
                      {photo.caption}
                    </a>
                  ))}
                </div>
              </div>
            )}
            {Number(settlement.shortfall_balance) > 0 && (
              <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
                A remaining balance of {currency.format(Number(settlement.shortfall_balance))} is due. {settlement.paybill_number ? `Pay via Paybill ${settlement.paybill_number}` : 'Contact the Property Officer for the property Paybill'} using unit {settlement.unit_code} as the account reference, or contact the Property Officer to arrange debt clearance.
              </p>
            )}
            {settlement.rejection_reason && (
              <p className="text-sm text-red-700">Settlement review note: {settlement.rejection_reason}</p>
            )}
            <a
              href={`/api/tenant/move-out-settlements/${settlement.id}/statement`}
              className="inline-flex items-center gap-2 rounded-lg border border-emerald-700 px-3 py-2 text-sm font-semibold text-emerald-800 hover:bg-emerald-50"
            >
              Download final settlement statement
            </a>
          </article>
        );
      })}
    </div>
  );
}

export function MoveOutSettlementTracker({
  settlements,
  dedicated = false,
  refreshing = false,
  onRefresh,
}: Props) {
  if (dedicated) {
    return (
      <main className="mx-auto min-h-screen max-w-5xl space-y-6 p-4 sm:p-8">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-sm font-semibold uppercase tracking-wide text-emerald-700">Tenant account</p>
            <h1 className="mt-1 text-2xl font-bold text-slate-900">Move-out settlement tracker</h1>
            <p className="mt-2 max-w-2xl text-sm text-slate-600">
              This is a read-only view of your move-out settlement. It remains available while a refund or exit balance is outstanding.
            </p>
          </div>
          {onRefresh && (
            <button
              type="button"
              onClick={onRefresh}
              disabled={refreshing}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-700 disabled:opacity-60"
            >
              <RefreshCw size={16} className={refreshing ? 'animate-spin' : ''} />
              Refresh tracker
            </button>
          )}
        </header>
        <SettlementCards settlements={settlements} />
      </main>
    );
  }

  return (
    <section aria-labelledby="refunds-heading" className="space-y-4">
      <div>
        <h2 id="refunds-heading" className="text-xl font-bold text-slate-900">Move-out settlement tracker</h2>
        <p className="mt-1 text-sm text-slate-500">Follow each unit&apos;s inspection, deposit reconciliation, approval, and payout progress.</p>
      </div>
      <SettlementCards settlements={settlements} />
    </section>
  );
}
