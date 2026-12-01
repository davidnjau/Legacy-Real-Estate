'use client';

import { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Download, FileText, LoaderCircle, Save, Upload } from 'lucide-react';

type Filing = {
  id: number;
  tax_type: string;
  due_date: string;
  taxable_amount: string;
  tax_amount: string;
  status: string;
  receipt_reference: string;
  filed_at: string | null;
  payment_status: string;
  payment_prn: string;
  payment_amount: string | null;
  payment_date: string | null;
  payment_source_account: string | null;
  payment_recorded_at: string | null;
  filed_by: string | null;
  has_evidence: boolean;
  has_payment_evidence: boolean;
};

type MriRow = {
  landlord_id: number;
  landlord_name: string;
  kra_pin: string;
  property_id: number;
  property_name: string;
  gross_residential_rent: string;
  mri_tax_deducted: string;
  filing_deadline: string | null;
  kra_pin_missing: boolean;
};

type VatRow = {
  source_type: 'remittance_line' | 'move_in_allocation';
  source_id: number;
  landlord_name: string;
  property_name: string;
  net_fee: string;
  output_vat: string;
  etims_invoice_reference: string;
  fee_type: string;
};

type TaxExportData = {
  period: string;
  mri_schedule: MriRow[];
  vat_schedule: VatRow[];
  filings: Filing[];
  mri_filing_id: number | null;
  vat_filing_id: number | null;
  missing_kra_pin_count: number;
  missing_etims_reference_count: number;
  mri_totals_match: boolean;
  vat_totals_match: boolean;
};

const money = new Intl.NumberFormat('en-KE', {
  style: 'currency',
  currency: 'KES',
  maximumFractionDigits: 2,
});

function previousPeriod() {
  const date = new Date();
  date.setDate(1);
  date.setMonth(date.getMonth() - 1);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`;
}

async function responseError(response: Response) {
  const payload = await response.json().catch(() => ({}));
  return payload.error || payload.detail || `Request failed (${response.status}).`;
}

export default function TaxExportsPanel() {
  const [period, setPeriod] = useState(previousPeriod);
  const [data, setData] = useState<TaxExportData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [etimsReferences, setEtimsReferences] = useState<Record<number, string>>({});

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    fetch(`/api/accountant/tax-exports?period=${encodeURIComponent(period)}`, { cache: 'no-store' })
      .then(async (response) => {
        if (!response.ok) throw new Error(await responseError(response));
        return response.json() as Promise<TaxExportData>;
      })
      .then((payload) => {
        if (active) {
          setData(payload);
          setEtimsReferences({});
        }
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : 'Tax schedules could not be loaded.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [period, feedback]);

  async function submitEvidence(event: React.FormEvent<HTMLFormElement>, filing: Filing) {
    event.preventDefault();
    const form = event.currentTarget;
    const formData = new FormData(form);
    setBusyAction(`filing-${filing.id}`);
    setError(null);
    setFeedback(null);
    try {
      const response = await fetch(`/api/accountant/tax-exports/filings/${filing.id}/evidence`, {
        method: 'POST',
        body: formData,
      });
      if (!response.ok) throw new Error(await responseError(response));
      setFeedback(`${filing.tax_type.replaceAll('_', ' ')} filing evidence recorded.`);
      form.reset();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Filing evidence could not be recorded.');
    } finally {
      setBusyAction(null);
    }
  }

  async function submitPayment(event: React.FormEvent<HTMLFormElement>, filing: Filing) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusyAction(`payment-${filing.id}`);
    setError(null);
    setFeedback(null);
    try {
      const response = await fetch(`/api/accountant/tax-exports/filings/${filing.id}/payment`, {
        method: 'POST',
        body: new FormData(form),
      });
      if (!response.ok) throw new Error(await responseError(response));
      setFeedback(`${filing.tax_type.replaceAll('_', ' ')} payment recorded in the ledger.`);
      form.reset();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Tax payment could not be recorded.');
    } finally {
      setBusyAction(null);
    }
  }

  async function saveEtimsReference(line: VatRow) {
    setBusyAction(`etims-${line.source_id}`);
    setError(null);
    setFeedback(null);
    try {
      const response = await fetch(
        `/api/accountant/tax-exports/${line.source_type === 'move_in_allocation' ? 'move-in-allocations' : 'remittance-lines'}/${line.source_id}/etims-reference`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ reference: etimsReferences[line.source_id] ?? line.etims_invoice_reference }),
        },
      );
      if (!response.ok) throw new Error(await responseError(response));
      setFeedback('eTIMS invoice reference saved.');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'eTIMS reference could not be saved.');
    } finally {
      setBusyAction(null);
    }
  }

  const filingsByType = new Map((data?.filings || []).map((filing) => [filing.tax_type, filing]));
  const currency = (amount: string) => money.format(Number(amount));

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-base font-bold text-slate-900">KRA Tax Schedules & Filing Evidence</h2>
          <p className="mt-1 text-xs text-slate-500">
            Review approved remittance data, export schedules, then record manually filed KRA returns.
          </p>
        </div>
        <label className="text-xs font-semibold text-slate-600">
          Remittance period
          <input
            type="month"
            value={period}
            onChange={(event) => setPeriod(event.target.value)}
            className="mt-1 block rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          />
        </label>
      </div>

      {error && (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800">
          <AlertTriangle size={17} className="mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}
      {feedback && (
        <div role="status" className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">
          <CheckCircle2 size={17} className="mt-0.5 shrink-0" />
          <span>{feedback}</span>
        </div>
      )}

      {loading && (
        <div className="flex items-center gap-2 rounded-xl bg-slate-50 p-5 text-sm text-slate-600">
          <LoaderCircle size={17} className="animate-spin" /> Loading tax schedules…
        </div>
      )}

      {!loading && data && (
        <>
          {data.missing_kra_pin_count > 0 && (
            <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
              <AlertTriangle size={17} className="mt-0.5 shrink-0" />
              <span>
                {data.missing_kra_pin_count} MRI schedule row(s) have no landlord KRA PIN. Complete those landlord
                records before exporting or filing the MRI return.
              </span>
            </div>
          )}

          <TaxFilingCard
            title="MRI withholding return"
            filing={filingsByType.get('mri_withheld')}
            format="mri_csv"
            period={period}
            disabled={
              data.missing_kra_pin_count > 0
              || data.mri_schedule.length === 0
              || !data.mri_totals_match
            }
            busyAction={busyAction}
            onSubmit={submitEvidence}
            onPayment={submitPayment}
          />

          <div className="overflow-hidden rounded-xl border border-slate-200">
            <div className="flex flex-wrap items-center justify-between gap-3 bg-slate-50 px-4 py-3">
              <div>
                <h3 className="text-sm font-bold text-slate-900">MRI schedule by landlord KRA PIN</h3>
                <p className="text-xs text-slate-500">Only approved or manually paid remittance runs are included.</p>
              </div>
              <a
                href={`/api/accountant/tax-exports?period=${encodeURIComponent(period)}&format=mri_csv`}
                aria-disabled={data.mri_schedule.length === 0 || data.missing_kra_pin_count > 0 || !data.mri_totals_match}
                className={`inline-flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-bold ${
                  data.mri_schedule.length === 0 || data.missing_kra_pin_count > 0 || !data.mri_totals_match
                    ? 'pointer-events-none bg-slate-200 text-slate-500'
                    : 'bg-emerald-800 text-white hover:bg-emerald-900'
                }`}
              >
                <Download size={14} /> Export MRI CSV
              </a>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-white text-[11px] uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Landlord / KRA PIN</th>
                    <th className="px-4 py-3">Property</th>
                    <th className="px-4 py-3">Gross rent</th>
                    <th className="px-4 py-3">MRI withheld</th>
                    <th className="px-4 py-3">Filing deadline</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.mri_schedule.map((row) => (
                    <tr key={`${row.landlord_id}-${row.property_id}`}>
                      <td className="px-4 py-3">
                        <div className="font-semibold text-slate-900">{row.landlord_name}</div>
                        <div className={row.kra_pin_missing ? 'text-xs text-red-700' : 'font-mono text-xs text-slate-500'}>
                          {row.kra_pin || 'KRA PIN missing'}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-slate-700">{row.property_name}</td>
                      <td className="whitespace-nowrap px-4 py-3">{currency(row.gross_residential_rent)}</td>
                      <td className="whitespace-nowrap px-4 py-3 font-semibold">{currency(row.mri_tax_deducted)}</td>
                      <td className="whitespace-nowrap px-4 py-3 text-slate-600">{row.filing_deadline || 'Not set'}</td>
                    </tr>
                  ))}
                  {data.mri_schedule.length === 0 && (
                    <tr><td colSpan={5} className="px-4 py-8 text-center text-sm text-slate-500">No approved MRI withholding lines for this period.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <TaxFilingCard
            title="Agency output VAT return"
            filing={filingsByType.get('vat')}
            format="vat_csv"
            period={period}
            disabled={
              data.missing_etims_reference_count > 0
              || data.vat_schedule.length === 0
              || !data.vat_totals_match
            }
            busyAction={busyAction}
            onSubmit={submitEvidence}
            onPayment={submitPayment}
          />

          <div className="overflow-hidden rounded-xl border border-slate-200">
            <div className="flex flex-wrap items-center justify-between gap-3 bg-slate-50 px-4 py-3">
              <div>
                <h3 className="text-sm font-bold text-slate-900">Commission VAT & eTIMS references</h3>
                <p className="text-xs text-slate-500">
                  Output VAT and eTIMS filing belong to Legacy Real Estate as the commission-fee supplier.
                  Each landlord/property row identifies the agency commission invoice; it is not the landlord’s MRI liability.
                </p>
              </div>
              <a
                href={`/api/accountant/tax-exports?period=${encodeURIComponent(period)}&format=vat_csv`}
                aria-disabled={data.vat_schedule.length === 0 || data.missing_etims_reference_count > 0 || !data.vat_totals_match}
                className={`inline-flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-bold ${
                  data.vat_schedule.length === 0 || data.missing_etims_reference_count > 0 || !data.vat_totals_match
                    ? 'pointer-events-none bg-slate-200 text-slate-500'
                    : 'bg-emerald-800 text-white hover:bg-emerald-900'
                }`}
              >
                <Download size={14} /> Export VAT CSV
              </a>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-white text-[11px] uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Landlord / Property</th>
                    <th className="px-4 py-3">Net fee</th>
                    <th className="px-4 py-3">Output VAT</th>
                    <th className="px-4 py-3">eTIMS invoice reference</th>
                    <th className="px-4 py-3">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.vat_schedule.map((row) => (
                    <tr key={`${row.source_type}-${row.source_id}`}>
                      <td className="px-4 py-3">
                        <div className="text-xs font-semibold text-slate-700">{row.fee_type}</div>
                        <div className="font-semibold text-slate-900">{row.landlord_name}</div>
                        <div className="text-xs text-slate-500">{row.property_name}</div>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3">{currency(row.net_fee)}</td>
                      <td className="whitespace-nowrap px-4 py-3 font-semibold">{currency(row.output_vat)}</td>
                      <td className="px-4 py-3">
                        <input
                          value={etimsReferences[row.source_id] ?? row.etims_invoice_reference}
                          onChange={(event) => setEtimsReferences((current) => ({
                            ...current,
                            [row.source_id]: event.target.value,
                          }))}
                          aria-label={`Agency eTIMS commission invoice reference for ${row.property_name}`}
                          className="w-52 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                          maxLength={100}
                        />
                      </td>
                      <td className="px-4 py-3">
                        <button
                          type="button"
                          onClick={() => saveEtimsReference(row)}
                          disabled={busyAction === `etims-${row.source_id}`}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                        >
                          <Save size={13} /> Save
                        </button>
                      </td>
                    </tr>
                  ))}
                  {data.vat_schedule.length === 0 && (
                    <tr><td colSpan={5} className="px-4 py-8 text-center text-sm text-slate-500">No approved VAT lines for this period.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <h3 className="mb-3 text-sm font-bold text-slate-900">Filing status</h3>
            <div className="grid gap-3 md:grid-cols-3">
              {data.filings.map((filing) => (
                <div key={filing.id} className="rounded-lg bg-slate-50 p-3">
                  <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                    <FileText size={15} /> {filing.tax_type.replaceAll('_', ' ')}
                  </div>
                  <p className="mt-1 text-xs text-slate-600">
                    {filing.tax_type === 'mri_self_filed'
                      ? 'Landlord self-files'
                      : filing.status === 'filed'
                        ? filing.payment_status === 'paid'
                          ? 'Filed & paid'
                          : Number(filing.tax_amount) === 0
                            ? 'Filed · no payment due'
                            : 'Filed · payment not recorded'
                        : 'Ready to file'} · Due {filing.due_date}
                  </p>
                  {filing.status === 'filed' && (
                    <>
                      <p className="mt-1 text-xs text-slate-600">Return reference: {filing.receipt_reference}</p>
                      <a
                        href={`/api/accountant/tax-exports/filings/${filing.id}/evidence/download`}
                        className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-emerald-800 underline"
                      >
                        Download return proof
                      </a>
                      {filing.payment_status === 'paid' && filing.has_payment_evidence && (
                        <a
                          href={`/api/accountant/tax-exports/filings/${filing.id}/evidence/download?document=payment`}
                          className="ml-3 mt-2 inline-flex items-center gap-1 text-xs font-semibold text-emerald-800 underline"
                        >
                          Download payment proof
                        </a>
                      )}
                      {filing.payment_status === 'paid' && (
                        <p className="mt-1 text-xs text-slate-600">
                          PRN {filing.payment_prn} · KES {filing.payment_amount} · paid {filing.payment_date}
                        </p>
                      )}
                    </>
                  )}
                </div>
              ))}
              {data.filings.length === 0 && (
                <p className="text-sm text-slate-500">No filing record exists for this period yet. Complete the remittance calculation first.</p>
              )}
            </div>
          </div>
        </>
      )}
    </section>
  );
}

function TaxFilingCard({
  title,
  filing,
  format,
  period,
  disabled,
  busyAction,
  onSubmit,
  onPayment,
}: {
  title: string;
  filing: Filing | undefined;
  format: 'mri_csv' | 'vat_csv';
  period: string;
  disabled: boolean;
  busyAction: string | null;
  onSubmit: (event: React.FormEvent<HTMLFormElement>, filing: Filing) => void;
  onPayment: (event: React.FormEvent<HTMLFormElement>, filing: Filing) => void;
}) {
  if (!filing) {
    return (
      <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 p-4 text-sm text-slate-600">
        {title}: no filing record has been generated for {period}.
      </div>
    );
  }

  if (filing.tax_type === 'mri_self_filed') {
    return (
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-700">
        MRI is designated self-filed for this period. The landlord, not the agency, files this return.
      </div>
    );
  }

  if (filing.status !== 'ready' && filing.status !== 'filed') {
    return (
      <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 p-4 text-sm text-slate-600">
        {title}: filing is not ready for submission yet.
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h3 className="text-sm font-bold text-slate-900">{title}</h3>
          <p className="mt-1 text-xs text-slate-600">
            Taxable amount {money.format(Number(filing.taxable_amount))} · Tax due {money.format(Number(filing.tax_amount))} · Due {filing.due_date}
          </p>
        </div>
        {disabled ? (
          <button
            type="button"
            disabled
            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-100 px-3 py-2 text-xs font-bold text-slate-500"
          >
            <Download size={14} /> Complete schedule first
          </button>
        ) : (
          <a
            href={`/api/accountant/tax-exports?period=${encodeURIComponent(period)}&format=${format}`}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 px-3 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50"
          >
            <Download size={14} /> Download CSV
          </a>
        )}
      </div>
      {filing.status === 'filed' ? (
        filing.payment_status === 'paid' ? (
          <p className="mt-3 flex items-center gap-2 text-sm font-semibold text-emerald-800">
            <CheckCircle2 size={16} /> Filed and payment recorded · {filing.payment_prn}
          </p>
        ) : Number(filing.tax_amount) === 0 ? (
          <p className="mt-3 text-sm font-semibold text-slate-600">Return filed; no tax payment is due.</p>
        ) : (
          <form onSubmit={(event) => onPayment(event, filing)} className="mt-4 flex flex-wrap items-end gap-3">
            <label className="text-xs font-semibold text-slate-600">
              KRA PRN
              <input name="payment_prn" required maxLength={100} className="mt-1 block rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </label>
            <label className="text-xs font-semibold text-slate-600">
              Amount paid (KES)
              <input name="payment_amount" type="number" min="0.01" step="0.01" required defaultValue={filing.tax_amount} className="mt-1 block w-36 rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </label>
            <label className="text-xs font-semibold text-slate-600">
              Payment date
              <input name="payment_date" type="date" required className="mt-1 block rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </label>
            <label className="text-xs font-semibold text-slate-600">
              Payment evidence (PDF/JPEG/PNG, max 10 MB)
              <input name="payment_evidence" type="file" accept="application/pdf,image/jpeg,image/png" required className="mt-1 block max-w-xs text-xs" />
            </label>
            <p className="w-full text-xs text-slate-500">
              Source ledger account: {filing.tax_type === 'mri_withheld' ? '1000 · Landlord trust cash clearing' : '1200 · Agency tax cash clearing'}.
            </p>
            <button type="submit" disabled={disabled || busyAction === `payment-${filing.id}`} className="inline-flex items-center gap-2 rounded-lg bg-emerald-800 px-3 py-2 text-xs font-bold text-white hover:bg-emerald-900 disabled:opacity-50">
              <CheckCircle2 size={14} /> Record payment
            </button>
          </form>
        )
      ) : (
        <form onSubmit={(event) => onSubmit(event, filing)} className="mt-4 flex flex-wrap items-end gap-3">
          <input type="hidden" name="agency_id" value="" />
          <label className="text-xs font-semibold text-slate-600">
            KRA return acknowledgment / receipt reference
            <input
              name="receipt_reference"
              required
              maxLength={100}
              className="mt-1 block rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </label>
          <label className="text-xs font-semibold text-slate-600">
            KRA return acknowledgment (PDF/JPEG/PNG, max 10 MB)
            <input
              name="evidence"
              type="file"
              accept="application/pdf,image/jpeg,image/png"
              required
              className="mt-1 block max-w-xs text-xs"
            />
          </label>
          <button
            type="submit"
            disabled={disabled || busyAction === `filing-${filing.id}`}
            className="inline-flex items-center gap-2 rounded-lg bg-emerald-800 px-3 py-2 text-xs font-bold text-white hover:bg-emerald-900 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Upload size={14} /> Record filing
          </button>
        </form>
      )}
    </div>
  );
}
