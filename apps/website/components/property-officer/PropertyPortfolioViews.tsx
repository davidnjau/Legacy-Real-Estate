'use client';

import { useMemo, useState } from 'react';
import Link from 'next/link';
import { Building2 } from 'lucide-react';
import { PortalPagination, usePortalPagination } from './PortalUI';

export type PropertyProfile = {
  id: number;
  name: string;
  propertyType: string;
  location: string;
  address: string | null;
  branchName: string;
  landlordName: string | null;
  taxClassification?: string | null;
  agreement?: {
    effectiveFrom: string;
    effectiveTo: string | null;
    commissionModel: string;
    commissionRate: string | null;
    fixedFee: string | null;
    payoutDay: number | null;
    mriEnabled: boolean;
    mriMode: string | null;
  } | null;
  unitCount: number;
  expectedUnitCount: number | null;
  rentDueDay?: number | null;
  defaultUnitType?: string;
  defaultRent?: string;
  amenities: string[];
  houseRules: string[];
  handoverItems: { name: string; quantity: number }[];
  caretakers: { id: number; name: string; phone: string; email: string }[];
  unitTypes: {
    id: number;
    name: string;
    unitCount: number;
    monthlyRent: string;
    securityDeposit: string;
    utilities: {
      name: string;
      utilityType: string;
      billingMethod: string;
      fixedAmount: string | null;
      ratePerUnit: string | null;
      depositAmount: string | null;
    }[];
  }[];
};

export type PropertyPeriodSummary = {
  invoiced: string;
  monthlyInvoiced?: string;
  moveInInvoiced: string;
  monthlyPaid?: string;
  moveInPaid?: string;
  moveOutRefunded?: string;
  paid: string;
  waived: string;
  monthlyBalance?: string;
  expenses: string;
  balance: string;
};

export type PropertyTenancyRecord = {
  id: number;
  tenantName: string;
  tenancyType: string;
  startDate: string;
  status: string;
  invoiced: string;
  paid: string;
  waived: string;
  balance: string;
  paymentStatus: string;
};

export type PropertyUnitRecord = {
  id: number;
  code: string;
  unitType: string;
  status: string;
  tenancies: PropertyTenancyRecord[];
};

export function propertyRuleStatements(value: unknown): string[] {
  if (typeof value !== 'object' || value === null || Array.isArray(value) || !('statements' in value)) {
    return [];
  }
  return Array.isArray(value.statements)
    ? value.statements.filter((statement): statement is string => typeof statement === 'string')
    : [];
}

function label(value: string | null | undefined, fallback = 'Not set') {
  return typeof value === 'string' && value.trim()
    ? value.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
    : fallback;
}

function amount(value: string | null | undefined) {
  return `KES ${Number(value || 0).toLocaleString('en-KE', { maximumFractionDigits: 2 })}`;
}

function utilityDescription(utility: PropertyProfile['unitTypes'][number]['utilities'][number]) {
  const charge = utility.billingMethod === 'fixed'
    ? `${amount(utility.fixedAmount)}/month`
    : `KES ${Number(utility.ratePerUnit || 0).toLocaleString('en-KE', { maximumFractionDigits: 4 })}/unit`;
  return `${label(utility.utilityType)} — ${utility.name} (${label(utility.billingMethod)} · ${charge}${utility.depositAmount ? ` · ${amount(utility.depositAmount)} deposit` : ''})`;
}

export function PropertyProfileCard({
  property,
  href,
  children,
}: {
  property: PropertyProfile;
  href?: string;
  children?: React.ReactNode;
}) {
  return (
    <article data-portal-card className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md sm:p-7">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-bold tracking-tight text-slate-900">{property.name}</h2>
            <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide text-emerald-900">
              {property.propertyType || 'Property'}
            </span>
          </div>
          <p className="mt-2 text-sm text-slate-600">{property.location}</p>
          {property.address && <p className="mt-1 text-xs text-slate-500">{property.address}</p>}
        </div>
        <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-[#edf4e9] text-emerald-800">
          <Building2 size={22} />
        </span>
      </div>
      <div className="mt-5 grid gap-2 border-y border-slate-100 py-4 text-xs sm:grid-cols-2">
        <PropertyCardFact label="Branch" value={property.branchName || 'Branch'} />
        <PropertyCardFact label="Landlord" value={property.landlordName || 'Not assigned'} />
        {property.taxClassification !== undefined && (
          <PropertyCardFact label="Tax classification" value={label(property.taxClassification)} />
        )}
        {property.agreement !== undefined && (
          <PropertyCardFact
            label="Management agreement"
            value={property.agreement
              ? `${label(property.agreement.commissionModel)} commission · ${property.agreement.effectiveFrom}${property.agreement.effectiveTo ? ` to ${property.agreement.effectiveTo}` : ' onward'}`
              : 'No active agreement'}
          />
        )}
        {property.rentDueDay != null && <PropertyCardFact label="Rent due" value={`Day ${property.rentDueDay} of each month`} />}
        <PropertyCardFact
          label="Unit inventory"
          value={`${property.unitCount} recorded · ${property.expectedUnitCount ?? 'Not set'} expected`}
        />
      </div>
      {property.unitTypes.length > 0 ? (
        <div className="mt-4 space-y-2 border-t border-slate-100 pt-3">
          <p className="text-xs font-bold uppercase tracking-wide text-slate-500">Saved unit types</p>
          {property.unitTypes.map((unitType) => (
            <div key={unitType.id} className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
              <p className="font-semibold text-slate-800">
                {unitType.name} · {unitType.unitCount} units · {amount(unitType.monthlyRent)} rent · {amount(unitType.securityDeposit)} security deposit
              </p>
              {unitType.utilities.length > 0 && (
                <p className="mt-1">Utilities: {unitType.utilities.map(utilityDescription).join('; ')}</p>
              )}
            </div>
          ))}
        </div>
      ) : property.defaultUnitType ? (
        <p className="mt-3 text-xs text-slate-500">
          Legacy default: {property.defaultUnitType} · {amount(property.defaultRent)} monthly
        </p>
      ) : null}
      {property.amenities.length > 0 && (
        <p className="mt-3 text-xs text-slate-500">Amenities: {property.amenities.join(', ')}</p>
      )}
      {property.houseRules.length > 0 && (
        <div className="mt-3 text-xs text-slate-500">
          <p className="font-semibold">House rules</p>
          <ul className="mt-1 list-disc space-y-1 pl-5">
            {property.houseRules.map((rule, index) => <li key={`${index}-${rule}`}>{rule}</li>)}
          </ul>
        </div>
      )}
      {property.handoverItems.length > 0 && (
        <div className="mt-3 text-xs text-slate-500">
          <p className="font-semibold">Handover items</p>
          <ul className="mt-1 list-disc space-y-1 pl-5">
            {property.handoverItems.map((item, index) => <li key={`${index}-${item.name}`}>{item.name} · {item.quantity}</li>)}
          </ul>
        </div>
      )}
      {children}
      {href && (
        <Link
          href={href}
          className="mt-5 inline-flex rounded-lg bg-emerald-50 px-3 py-2.5 text-xs font-bold text-emerald-900 transition hover:bg-emerald-100"
        >
          View property details →
        </Link>
      )}
    </article>
  );
}

function PropertyCardFact({ label: factLabel, value }: { label: string; value: string }) {
  return (
    <span className="rounded-xl bg-slate-50 px-3 py-2.5">
      <span className="block text-[10px] font-bold uppercase tracking-wide text-slate-400">{factLabel}</span>
      <span className="mt-1 block font-semibold text-slate-700">{value}</span>
    </span>
  );
}

export function PropertyDetailView({
  property,
  period,
  month,
  summary,
  units,
  onMonthChange,
  backHref,
}: {
  property: PropertyProfile;
  period: { from: string; to: string };
  month: string;
  summary: PropertyPeriodSummary;
  units: PropertyUnitRecord[];
  onMonthChange: (month: string) => void;
  backHref: string;
}) {
  const [search, setSearch] = useState('');
  const [unitType, setUnitType] = useState('all');
  const [unitStatus, setUnitStatus] = useState('all');
  const [tenancyType, setTenancyType] = useState('all');
  const [paymentStatus, setPaymentStatus] = useState('all');

  const rows = useMemo(
    () => units.flatMap((unit) => (unit.tenancies.length
      ? unit.tenancies.map((tenancy) => ({ unit, tenancy }))
      : [{ unit, tenancy: null }])),
    [units],
  );
  const unitTypes = useMemo(
    () => [...new Set(units.map((unit) => unit.unitType).filter(Boolean))].sort(),
    [units],
  );
  const unitStatuses = useMemo(
    () => [...new Set(units.map((unit) => unit.status).filter(Boolean))].sort(),
    [units],
  );
  const tenancyTypes = useMemo(
    () => [...new Set(rows.map(({ tenancy }) => tenancy?.tenancyType).filter((value): value is string => Boolean(value)))].sort(),
    [rows],
  );
  const filteredRows = useMemo(() => {
    const query = search.trim().toLowerCase();
    return rows.filter(({ unit, tenancy }) => {
      const matchesSearch = !query || [
        unit.code,
        unit.unitType,
        tenancy?.tenantName || '',
      ].join(' ').toLowerCase().includes(query);
      const matchesPayment = paymentStatus === 'all'
        || (tenancy !== null && paymentStatus === 'not_paid' && ['not_paid', 'unpaid', 'not_invoiced'].includes(tenancy.paymentStatus))
        || (tenancy !== null && paymentStatus === normalizePaymentStatus(tenancy.paymentStatus));
      return matchesSearch
        && (unitType === 'all' || unit.unitType === unitType)
        && (unitStatus === 'all' || unit.status === unitStatus)
        && (tenancyType === 'all' || tenancy?.tenancyType === tenancyType)
        && matchesPayment;
    });
  }, [paymentStatus, rows, search, tenancyType, unitStatus, unitType]);
  const pagination = usePortalPagination(filteredRows);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link href={backHref} className="text-sm font-semibold text-emerald-800 hover:underline">← Back to properties</Link>
        <label className="grid gap-1 text-xs font-semibold text-slate-600">
          Reporting month
          <input
            type="month"
            max={new Date().toISOString().slice(0, 7)}
            value={month}
            onChange={(event) => onMonthChange(event.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
          />
        </label>
      </div>

      <section className="rounded-2xl bg-[#173b2e] px-6 py-7 text-white shadow-[0_16px_40px_rgba(23,59,46,0.13)] sm:px-8">
        <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#c5e1b4]">{property.branchName} · {property.propertyType || 'Property'}</p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight">{property.name}</h1>
        <p className="mt-2 text-sm text-white/70">{property.location}{property.address ? ` · ${property.address}` : ''}</p>
        <p className="mt-1 text-xs text-white/55">Reporting period: {period.from} to {period.to}</p>
      </section>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        <PropertyMetric label="Monthly invoices billed" value={summary.monthlyInvoiced ?? summary.invoiced} />
        <PropertyMetric label="Move-in invoices" value={summary.moveInInvoiced} />
        <PropertyMetric label="Monthly invoices collected" value={summary.monthlyPaid ?? summary.paid} />
        <PropertyMetric label="Move-in invoices collected" value={summary.moveInPaid ?? '0.00'} />
        <PropertyMetric label="Move-out refunds paid" value={summary.moveOutRefunded ?? '0.00'} />
        <PropertyMetric label="Total waived" value={summary.waived} />
        <PropertyMetric label="Total expenses" value={summary.expenses} />
        <PropertyMetric label="Monthly balance" value={summary.monthlyBalance ?? summary.balance} />
      </div>

      <section className="grid gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:grid-cols-2">
        <div className="space-y-4">
          <dl className="grid gap-3 sm:grid-cols-2">
            <PropertyDetailFact label="Branch" value={property.branchName} />
            <PropertyDetailFact label="Landlord" value={property.landlordName || 'Not assigned'} />
            {property.taxClassification !== undefined && (
              <PropertyDetailFact label="Tax classification" value={label(property.taxClassification)} />
            )}
            {property.agreement !== undefined && (
              <PropertyDetailFact
                label="Management agreement"
                value={property.agreement
                  ? `${label(property.agreement.commissionModel)} · ${property.agreement.effectiveFrom}${property.agreement.effectiveTo ? ` to ${property.agreement.effectiveTo}` : ' onward'}`
                  : 'No active agreement'}
              />
            )}
            {property.agreement && (
              <>
                <PropertyDetailFact
                  label="Commission terms"
                  value={property.agreement.commissionRate
                    ? `${property.agreement.commissionRate}%`
                    : property.agreement.fixedFee
                      ? amount(property.agreement.fixedFee)
                      : 'Not set'}
                />
                <PropertyDetailFact
                  label="MRI treatment"
                  value={property.agreement.mriMode
                    ? label(property.agreement.mriMode)
                    : property.agreement.mriEnabled
                      ? 'Enabled by tax policy'
                      : 'Not enabled'}
                />
              </>
            )}
            <PropertyDetailFact label="Units" value={`${property.unitCount} recorded · ${property.expectedUnitCount ?? 'Not set'} expected`} />
            {property.rentDueDay != null && <PropertyDetailFact label="Rent due" value={`Day ${property.rentDueDay} of each month`} />}
          </dl>
          <div>
            <h2 className="text-sm font-bold text-slate-900">Assigned caretakers</h2>
            {property.caretakers.length ? (
              <ul className="mt-2 space-y-2 text-sm text-slate-700">
                {property.caretakers.map((caretaker) => (
                  <li key={caretaker.id}>
                    <span className="font-semibold">{caretaker.name || caretaker.email}</span>
                    {caretaker.phone && <span className="ml-2 text-slate-500">{caretaker.phone}</span>}
                  </li>
                ))}
              </ul>
            ) : <p className="mt-2 text-sm text-slate-500">No caretaker is assigned.</p>}
          </div>
        </div>
        <div className="space-y-4">
          <div>
            <h2 className="text-sm font-bold text-slate-900">Unit types and charges</h2>
            {property.unitTypes.length ? (
              <div className="mt-2 space-y-2">
                {property.unitTypes.map((type) => (
                  <div key={type.id} className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
                    <p className="font-semibold text-slate-800">{type.name} · {type.unitCount} units · {amount(type.monthlyRent)} rent</p>
                    {type.utilities.length > 0 && <p className="mt-1">Utilities: {type.utilities.map(utilityDescription).join('; ')}</p>}
                  </div>
                ))}
              </div>
            ) : property.defaultUnitType ? (
              <p className="mt-2 text-sm text-slate-600">{property.defaultUnitType} · {amount(property.defaultRent)} monthly</p>
            ) : <p className="mt-2 text-sm text-slate-500">No unit types are configured.</p>}
          </div>
          {property.houseRules.length > 0 && (
            <div>
              <h2 className="text-sm font-bold text-slate-900">House rules</h2>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-600">{property.houseRules.map((rule, i) => <li key={`${i}-${rule}`}>{rule}</li>)}</ul>
            </div>
          )}
          {property.handoverItems.length > 0 && (
            <div>
              <h2 className="text-sm font-bold text-slate-900">Handover items</h2>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-600">{property.handoverItems.map((item, i) => <li key={`${i}-${item.name}`}>{item.name} · {item.quantity}</li>)}</ul>
            </div>
          )}
        </div>
        {property.amenities.length > 0 && (
          <div className="lg:col-span-2">
            <h2 className="text-sm font-bold text-slate-900">Amenities</h2>
            <p className="mt-1 text-sm text-slate-600">{property.amenities.join(', ')}</p>
          </div>
        )}
      </section>

      <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
        <div className="border-b border-slate-100 p-4">
          <h2 className="text-sm font-bold text-slate-900">Unit and tenancy records</h2>
          <p className="mt-1 text-xs text-slate-500">Financial figures are for invoices covering the selected service month.</p>
        </div>
        <div className="grid gap-3 border-b border-slate-100 bg-slate-50 p-4 sm:grid-cols-2 xl:grid-cols-5">
          <FilterField label="Search">
            <input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Unit, type, or tenant" className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal" />
          </FilterField>
          <FilterSelect label="Unit type" value={unitType} onChange={setUnitType} options={unitTypes} />
          <FilterSelect label="Unit status" value={unitStatus} onChange={setUnitStatus} options={unitStatuses} />
          <FilterSelect label="Tenancy type" value={tenancyType} onChange={setTenancyType} options={tenancyTypes} />
          <label className="grid gap-1 text-xs font-semibold text-slate-600">
            Payment status
            <select value={paymentStatus} onChange={(event) => setPaymentStatus(event.target.value)} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal">
              <option value="all">All payment statuses</option>
              <option value="fully_paid">Fully paid</option>
              <option value="partially_paid">Partially paid</option>
              <option value="not_paid">Not paid</option>
            </select>
          </label>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-white text-left text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th scope="col" className="px-4 py-3">Unit code</th>
                <th scope="col" className="px-4 py-3">Unit type</th>
                <th scope="col" className="px-4 py-3">Unit status</th>
                <th scope="col" className="px-4 py-3">Tenant / tenancy</th>
                <th scope="col" className="px-4 py-3">Billed</th>
                <th scope="col" className="px-4 py-3">Waived</th>
                <th scope="col" className="px-4 py-3">Paid</th>
                <th scope="col" className="px-4 py-3">Balance / payment status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {pagination.pageRecords.map(({ unit, tenancy }, index) => (
                <tr key={`${unit.id}-${tenancy?.id ?? 'vacant'}-${index}`} className="align-top text-slate-700">
                  <th scope="row" className="whitespace-nowrap px-4 py-4 text-left font-semibold text-slate-900">{unit.code}</th>
                  <td className="whitespace-nowrap px-4 py-4">{label(unit.unitType, 'Not set')}</td>
                  <td className="whitespace-nowrap px-4 py-4">{label(unit.status, 'Unknown')}</td>
                  <td className="min-w-48 px-4 py-4">
                    {tenancy ? (
                      <>
                        <p className="font-semibold text-slate-900">{tenancy.tenantName}</p>
                        <p className="mt-1 text-xs text-slate-500">{label(tenancy.tenancyType)} · Moved in {tenancy.startDate}</p>
                      </>
                    ) : '—'}
                  </td>
                  <td className="whitespace-nowrap px-4 py-4">{tenancy ? amount(tenancy.invoiced) : '—'}</td>
                  <td className="whitespace-nowrap px-4 py-4">{tenancy ? amount(tenancy.waived) : '—'}</td>
                  <td className="whitespace-nowrap px-4 py-4">{tenancy ? amount(tenancy.paid) : '—'}</td>
                  <td className="whitespace-nowrap px-4 py-4">
                    {tenancy ? (
                      <>
                        <p className="font-semibold text-slate-900">{amount(tenancy.balance)}</p>
                        <p className="mt-1 text-xs text-slate-500">{paymentLabel(tenancy.paymentStatus)}</p>
                      </>
                    ) : '—'}
                  </td>
                </tr>
              ))}
              {filteredRows.length === 0 && (
                <tr><td className="px-4 py-8 text-center text-sm text-slate-500" colSpan={8}>{units.length ? 'No records match these filters.' : 'No unit records are available.'}</td></tr>
              )}
            </tbody>
          </table>
        </div>
        <PortalPagination
          page={pagination.page}
          pageCount={pagination.pageCount}
          pageSize={pagination.pageSize}
          total={filteredRows.length}
          onPageChange={pagination.setPage}
          onPageSizeChange={pagination.setPageSize}
        />
      </section>
    </div>
  );
}

function normalizePaymentStatus(value: string) {
  if (value === 'fully_paid' || value === 'cleared') return 'fully_paid';
  if (value === 'partially_paid') return 'partially_paid';
  return 'not_paid';
}

function paymentLabel(value: string) {
  if (['not_invoiced', 'not_paid', 'unpaid'].includes(value)) return 'Not paid';
  return label(normalizePaymentStatus(value));
}

function PropertyMetric({ label: metricLabel, value }: { label: string; value: string }) {
  return (
    <article data-portal-card className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-xs font-medium text-slate-500">{metricLabel}</p>
      <p className="mt-1 text-lg font-bold text-slate-900">{amount(value)}</p>
    </article>
  );
}

function PropertyDetailFact({ label: factLabel, value }: { label: string; value: string }) {
  return <div><dt className="text-xs font-semibold text-slate-500">{factLabel}</dt><dd className="mt-1 text-sm font-semibold text-slate-800">{value}</dd></div>;
}

function FilterField({
  label: fieldLabel,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return <label className="grid gap-1 text-xs font-semibold text-slate-600">{fieldLabel}{children}</label>;
}

function FilterSelect({
  label: fieldLabel,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: string[];
}) {
  return (
    <label className="grid gap-1 text-xs font-semibold text-slate-600">
      {fieldLabel}
      <select value={value} onChange={(event) => onChange(event.target.value)} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal">
        <option value="all">All {fieldLabel.toLowerCase()} values</option>
        {options.map((option) => <option key={option} value={option}>{label(option)}</option>)}
      </select>
    </label>
  );
}
