'use client';

import { usePathname } from 'next/navigation';
import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity,
  ArrowUpRight,
  AlertCircle,
  Building2,
  CalendarDays,
  CircleDollarSign,
  FileText,
  MapPin,
  TrendingUp,
  type LucideIcon,
} from 'lucide-react';
import StaffManagement from './StaffManagement';
import { useDirectorPortal } from './DirectorPortalShell';
import { PortalLoading, PortalPagination, usePortalPagination } from '../property-officer/PortalUI';
import {
  PropertyDetailView,
  PropertyProfileCard,
  propertyRuleStatements,
  type PropertyPeriodSummary,
  type PropertyProfile,
  type PropertyUnitRecord,
} from '../property-officer/PropertyPortfolioViews';

const currency = new Intl.NumberFormat('en-KE', {
  style: 'currency',
  currency: 'KES',
  maximumFractionDigits: 2,
});

function formatCurrency(value: string | number | null | undefined) {
  if (value === undefined || value === null || value === '') return 'Unavailable';
  const amount = Number(value);
  return Number.isFinite(amount) ? currency.format(amount) : 'Unavailable';
}

type BranchMetric = {
  id: number;
  name: string;
  town: string;
  properties: number;
  units: number;
  occupied_units: number;
  occupancy_rate: number;
  billed: string;
  collected: string;
  move_in_invoiced: string;
  move_in_collected: string;
  move_out_refunded: string;
  arrears: string;
};

type OverviewData = {
  agency: { id: number; name: string };
  period: { from: string; to: string };
  totals: {
    properties: number;
    units: number;
    occupied_units: number;
    occupancy_rate: number;
    billed: string;
    collected: string;
    move_in_invoiced: string;
    move_in_collected: string;
    move_out_refunded: string;
    arrears: string;
  };
  branches: BranchMetric[];
  unmatched_payments: {
    id: number;
    reference: string;
    account_reference: string;
    amount: string;
    received_at: string;
    tenant_name: string | null;
    branch_name: string | null;
  }[];
};

type UnitTypeProfile = {
  id: number;
  name: string;
  unit_count: number;
  monthly_rent: string;
  security_deposit: string;
  utilities: {
    name: string;
    utility_type: string;
    billing_method: string;
    fixed_amount: string | null;
    rate_per_unit: string | null;
    deposit_amount: string | null;
  }[];
};

type DirectorPropertyProfile = {
    id: number;
    name: string;
    property_type: string;
    location: string;
    address: string | null;
    branch: { id: number; name: string; town: string };
    landlord: { id: number; name: string } | null;
    tax_classification: string | null;
    agreement: {
      effective_from: string;
      effective_to: string | null;
      commission_model: string;
      commission_rate: string | null;
      fixed_fee: string | null;
      payout_day: number | null;
      mri_enabled: boolean;
      mri_mode: string | null;
    } | null;
    unit_count: number;
    expected_unit_count: number | null;
    rent_due_day: number;
    default_unit_type: string;
    default_rent: string;
    security_deposit: string;
    move_in_letting_fee: string;
    amenities: unknown;
    house_rules: unknown;
    default_handover_items: unknown;
    caretakers: { id: number; name: string; phone: string; email: string }[];
    unit_types: UnitTypeProfile[];
};

type PropertyData = {
  properties: (DirectorPropertyProfile & {
    occupied_count: number;
    occupancy_rate: number;
    commission_model: string | null;
    commission_rate: string | null;
    agreement_expiry: string | null;
    units: { id: number; code: string; unit_type: string; status: string }[];
  })[];
};

type PropertyDetailData = {
  period: { from: string; to: string };
  property: DirectorPropertyProfile;
  summary: {
    invoice_count: number;
    invoiced: string;
    move_in_invoiced: string;
    monthly_invoiced: string;
    monthly_paid: string;
    monthly_waived: string;
    monthly_balance: string;
    move_in_paid: string;
    move_out_refunded: string;
    other_invoiced: string;
    paid: string;
    waived: string;
    balance: string;
    expenses: string;
  };
  units: {
    id: number;
    code: string;
    unit_type: string;
    status: string;
    monthly_rent: string;
    fixed_utilities: string;
    fixed_utility_items: { name: string; amount: string }[];
    tenancies: {
      id: number;
      tenant_name: string;
      tenancy_type: string;
      start_date: string;
      end_date: string | null;
      status: string;
      invoiced: string;
      paid: string;
      waived: string;
      balance: string;
      payment_status: string;
      invoices: {
        id: number;
        number: string;
        period_start: string;
        period_end: string;
        is_move_in: boolean;
        total: string;
        paid: string;
        waived: string;
        balance: string;
        payment_status: string;
      }[];
    }[];
  }[];
};

type FinancialData = {
  summary: {
    collected_rent: string;
    billed_rent: string;
    gross_rent_expected: string;
    agency_commission_revenue: string;
    agency_net_operating_profit: string;
    vat_due: string;
    mri_withheld: string;
    mri_self_filed: string;
    arrears: string;
    move_in_invoiced: string;
    move_out_refund_issued: string;
    move_out_refund_paid: string;
    paid_payouts: string;
  };
  three_pot_balances?: {
    agency_income: string;
    landlord_trust: string;
    deposit_trust: string;
    tenant_deposit_liability: string;
    scope: 'agency';
  };
  profit_scope: 'agency' | 'branch';
  tax_filings?: {
    id: number;
    tax_type: string;
    period_start: string;
    period_end: string;
    due_date: string;
    taxable_amount: string;
    tax_amount: string;
    status: string;
    receipt_reference: string | null;
    filed_at: string | null;
  }[];

  remittances: {
    id: number;
    landlord_name: string;
    branch_name: string;
    period_start: string;
    period_end: string;
    revision: number;
    collected_amount: string;
    commission_amount: string;
    expenses_amount: string;
    tax_amount: string | null;
    net_payout: string;
    status: string;
    prepared_by: string;
    reviewed_by: string | null;
    rejection_reason: string;
    payout_reference: string;
    payout_date: string | null;
  }[];
};

function normalizeDirectorProperty(
  property: DirectorPropertyProfile,
  unitCount = property.unit_count,
): PropertyProfile {
  return {
    id: property.id,
    name: property.name,
    propertyType: property.property_type || '',
    location: property.location || '',
    address: property.address,
    branchName: property.branch?.name || '',
    landlordName: property.landlord?.name || null,
    taxClassification: property.tax_classification,
    agreement: property.agreement
      ? {
        effectiveFrom: property.agreement.effective_from,
        effectiveTo: property.agreement.effective_to,
        commissionModel: property.agreement.commission_model,
        commissionRate: property.agreement.commission_rate,
        fixedFee: property.agreement.fixed_fee,
        payoutDay: property.agreement.payout_day,
        mriEnabled: property.agreement.mri_enabled,
        mriMode: property.agreement.mri_mode,
      }
      : null,
    unitCount,
    expectedUnitCount: property.expected_unit_count,
    rentDueDay: property.rent_due_day,
    defaultUnitType: property.default_unit_type,
    defaultRent: property.default_rent,
    amenities: Array.isArray(property.amenities) ? property.amenities.map(String) : [],
    houseRules: propertyRuleStatements(property.house_rules),
    handoverItems: Array.isArray(property.default_handover_items)
      ? property.default_handover_items.filter(
        (item): item is { name: string; quantity: number } =>
          typeof item === 'object'
          && item !== null
          && 'name' in item
          && typeof item.name === 'string'
          && 'quantity' in item
          && typeof item.quantity === 'number',
      )
      : [],
    caretakers: Array.isArray(property.caretakers) ? property.caretakers : [],
    unitTypes: Array.isArray(property.unit_types)
      ? property.unit_types.map((unitType) => ({
        id: unitType.id,
        name: unitType.name,
        unitCount: unitType.unit_count,
        monthlyRent: unitType.monthly_rent,
        securityDeposit: unitType.security_deposit,
        utilities: Array.isArray(unitType.utilities)
          ? unitType.utilities.map((utility) => ({
            name: utility.name,
            utilityType: utility.utility_type,
            billingMethod: utility.billing_method,
            fixedAmount: utility.fixed_amount,
            ratePerUnit: utility.rate_per_unit,
            depositAmount: utility.deposit_amount,
          }))
          : [],
      }))
      : [],
  };
}

type AuditData = {
  events: {
    id: number;
    timestamp: string;
    user: string;
    email: string | null;
    action: string;
    entity: string;
    old_values: unknown;
    new_values: unknown;
    ip_address: string | null;
  }[];
};

type SettingsData = {
  settings: {
    mri_tax_rate: string;
    commission_vat_enabled: boolean;
    commission_vat_rate: string;
    grace_period_days: number;
    penalty_type: string;
    penalty_rate: string;
    penalty_flat_fee: string;
    sms_templates: Record<string, string>;
  };
  branches: {
    id: number;
    name: string;
    town: string;
    paybill_numbers: string[];
    grace_period_days: number;
    penalty_type: string;
    penalty_rate: string;
    penalty_flat_fee: string;
  }[];
};

type TaxPolicyValues = {
  effective_from: string;
  vat_registered: boolean;
  vat_rate: string;
  vat_on_commission_mode: 'exclusive' | 'inclusive';
  mri_rate: string;
  default_commission_rate: string;
  default_letting_fee_rate: string;
  monthly_remittance_day: number;
  grace_period_days: number;
};

type TaxPolicyRecord = TaxPolicyValues & {
  id: number | null;
  version: number;
  effective_to: string | null;
  status: 'pending' | 'approved' | 'rejected';
  configured_by: string;
  configured_at: string | null;
};

type TaxPolicyData = {
  active: TaxPolicyRecord | null;
  form_defaults: TaxPolicyValues;
  configurations: TaxPolicyRecord[];
};

type WorkspaceData = OverviewData | PropertyData | PropertyDetailData | FinancialData | AuditData | SettingsData;

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    ...init,
    cache: 'no-store',
    headers: {
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
      ...init?.headers,
    },
  });
  const contentType = response.headers.get('content-type') || 'unknown content type';
  const payload = contentType.includes('json')
    ? await response.json().catch(() => null) as { error?: string; detail?: string } | T | null
    : null;
  if (!response.ok) {
    const message = payload && typeof payload === 'object' && ('error' in payload || 'detail' in payload)
      ? payload.error || payload.detail
      : undefined;
    throw new Error(
      message || `The Director API returned ${contentType} instead of JSON (HTTP ${response.status}).`,
    );
  }
  if (!payload) {
    throw new Error(`The Director API returned ${contentType} instead of JSON (HTTP ${response.status}).`);
  }
  return payload as T;
}

function Metric({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-2xl border border-[#e7ebe5] bg-white p-5 shadow-[0_8px_24px_rgba(27,48,34,0.035)]">
      <p className="text-[11px] font-bold uppercase tracking-[0.13em] text-[#849087]">{label}</p>
      <p className="mt-2 text-2xl font-bold tracking-tight text-[#20372a]">{value}</p>
    </div>
  );
}

function OverviewMetric({
  label,
  value,
  detail,
  icon: Icon,
  accent,
  progress,
}: {
  label: string;
  value: string;
  detail: string;
  icon: LucideIcon;
  accent: 'green' | 'blue' | 'amber' | 'red';
  progress?: number;
}) {
  const accentClasses = {
    green: 'bg-[#eef5e9] text-[#62844e]',
    blue: 'bg-[#edf3f7] text-[#59788d]',
    amber: 'bg-[#fbf4e8] text-[#a47b3d]',
    red: 'bg-[#f9eeee] text-[#ad6960]',
  };
  const progressValue = Math.min(100, Math.max(0, progress ?? 0));
  return (
    <article className="rounded-2xl border border-[#e7ebe5] bg-white p-5 shadow-[0_8px_24px_rgba(27,48,34,0.035)] transition duration-200 hover:-translate-y-0.5 hover:shadow-[0_14px_30px_rgba(27,48,34,0.07)]">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-[0.13em] text-[#849087]">{label}</p>
          <p className="mt-3 text-[26px] font-bold leading-none tracking-tight text-[#20372a]">{value}</p>
        </div>
        <span className={`grid h-10 w-10 shrink-0 place-items-center rounded-xl ${accentClasses[accent]}`}>
          <Icon size={18} strokeWidth={1.9} />
        </span>
      </div>
      <p className="mt-3 text-xs text-[#879188]">{detail}</p>
      {progress !== undefined && (
        <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-[#edf0eb]" role="progressbar" aria-label="Portfolio occupancy" aria-valuenow={progressValue} aria-valuemin={0} aria-valuemax={100}>
          <div className="h-full rounded-full bg-[#82a967] transition-[width]" style={{ width: `${progressValue}%` }} />
        </div>
      )}
    </article>
  );
}

function getGreeting(date: Date) {
  const hour = date.getHours();
  if (hour >= 5 && hour < 12) return 'Good morning';
  if (hour >= 12 && hour < 17) return 'Good afternoon';
  return 'Good evening';
}

function OverviewSection({ data, userName }: { data: OverviewData; userName: string }) {
  const [greeting, setGreeting] = useState('');
  const [unmatchedSearch, setUnmatchedSearch] = useState('');
  const branchPagination = usePortalPagination(data.branches);
  const unmatchedPayments = useMemo(() => {
    const query = unmatchedSearch.trim().toLowerCase();
    return data.unmatched_payments.filter((payment) =>
      !query || [
        payment.reference,
        payment.account_reference,
        payment.tenant_name || '',
        payment.branch_name || '',
      ].join(' ').toLowerCase().includes(query),
    );
  }, [data.unmatched_payments, unmatchedSearch]);
  const paymentPagination = usePortalPagination(unmatchedPayments);
  useEffect(() => {
    const updateGreeting = () => setGreeting(getGreeting(new Date()));
    updateGreeting();
    const timer = window.setInterval(updateGreeting, 60_000);
    return () => window.clearInterval(timer);
  }, []);

  const firstName = userName.trim().split(/\s+/)[0] || 'Director';
  const occupancy = Number(data.totals.occupancy_rate) || 0;
  const branchCount = data.branches.length;
  return (
    <div className="space-y-6">
      <section className="relative isolate overflow-hidden rounded-[26px] bg-[#173b2e] px-6 py-7 text-white shadow-[0_16px_40px_rgba(23,59,46,0.16)] sm:px-8 sm:py-8">
        <div aria-hidden="true" className="pointer-events-none absolute -right-20 -top-32 -z-10 h-80 w-80 rounded-full border-[42px] border-white/[0.035]" />
        <div aria-hidden="true" className="pointer-events-none absolute -bottom-36 right-28 -z-10 h-64 w-64 rounded-full border-[32px] border-[#c5f06e]/[0.07]" />
        <div className="relative flex flex-wrap items-end justify-between gap-6">
          <div className="max-w-2xl">
            <p className="text-sm font-semibold text-[#c5e1b4]">{greeting ? `${greeting}, ${firstName}` : `Welcome, ${firstName}`}</p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-[38px]">A clear view of your portfolio.</h1>
            <p className="mt-3 max-w-xl text-sm leading-relaxed text-white/65">
              {data.agency.name} · Executive overview for {data.period.from} to {data.period.to}.
            </p>
          </div>
          <div className="flex items-center gap-3 rounded-2xl border border-white/10 bg-white/[0.07] px-4 py-3 backdrop-blur-sm">
            <span className="grid h-10 w-10 place-items-center rounded-xl bg-[#c5f06e] text-[#173b2e]"><Building2 size={19} /></span>
            <div>
              <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-white/50">Portfolio</p>
              <p className="mt-0.5 text-sm font-semibold">{data.totals.properties} properties · {data.totals.units} units</p>
            </div>
          </div>
        </div>
      </section>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <OverviewMetric label="Occupancy" value={`${data.totals.occupancy_rate}%`} detail={`${data.totals.occupied_units} of ${data.totals.units} units occupied`} icon={TrendingUp} accent="green" progress={occupancy} />
        <OverviewMetric label="Properties" value={String(data.totals.properties)} detail={`${branchCount} ${branchCount === 1 ? 'branch' : 'branches'} in this view`} icon={Building2} accent="blue" />
        <OverviewMetric label="Billed" value={formatCurrency(data.totals.billed)} detail="Monthly invoices for this period" icon={FileText} accent="blue" />
        <OverviewMetric label="Collected" value={formatCurrency(data.totals.collected)} detail="Payments allocated to monthly invoices" icon={CircleDollarSign} accent="green" />
        <OverviewMetric label="Move-in invoices" value={formatCurrency(data.totals.move_in_invoiced)} detail="Move-in charges for this period" icon={CalendarDays} accent="blue" />
        <OverviewMetric label="Move-out refunds" value={formatCurrency(data.totals.move_out_refunded)} detail="Refunds paid to tenants this period" icon={ArrowUpRight} accent="amber" />
        <OverviewMetric label="Arrears" value={formatCurrency(data.totals.arrears)} detail="Outstanding monthly invoice balances" icon={AlertCircle} accent="red" />
      </div>
      <section className="overflow-hidden rounded-2xl border border-[#e7ebe5] bg-white shadow-[0_8px_24px_rgba(27,48,34,0.035)]">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#edf0eb] px-5 py-5 sm:px-6">
          <div>
            <h2 className="text-base font-bold tracking-tight text-[#243b2c]">Branch performance</h2>
            <p className="mt-1 text-xs text-[#89948c]">A comparative view of occupancy and collection health.</p>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#f3f6f1] px-3 py-1.5 text-[11px] font-semibold text-[#617565]">
            <MapPin size={13} /> {branchCount} {branchCount === 1 ? 'branch' : 'branches'}
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[840px] text-left text-sm">
            <thead className="bg-[#f8faf7] text-[10px] font-bold uppercase tracking-[0.12em] text-[#87938a]">
              <tr>{['Branch', 'Properties', 'Occupied units', 'Occupancy', 'Billed', 'Collected', 'Move-in', 'Move-out refunds', 'Arrears'].map((label) => <th key={label} className="px-5 py-3.5">{label}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-[#f0f2ef]">
              {branchPagination.pageRecords.map((branch) => (
                <tr key={branch.id} className="transition-colors hover:bg-[#fbfcfa]">
                  <td className="px-5 py-4 font-semibold text-[#2b4333]">{branch.name}<span className="mt-0.5 block text-xs font-normal text-[#909a92]">{branch.town}</span></td>
                  <td className="px-5 py-4 text-[#617067]">{branch.properties}</td>
                  <td className="px-5 py-4 text-[#617067]">{branch.occupied_units} / {branch.units}</td>
                  <td className="px-5 py-4"><span className="rounded-full bg-[#f0f5ec] px-2.5 py-1 text-xs font-semibold text-[#587846]">{branch.occupancy_rate}%</span></td>
                  <td className="px-5 py-4 text-[#617067]">{formatCurrency(branch.billed)}</td>
                  <td className="px-5 py-4 font-semibold text-[#2b4333]">{formatCurrency(branch.collected)}</td>
                  <td className="px-5 py-4 text-[#617067]">{formatCurrency(branch.move_in_invoiced)}</td>
                  <td className="px-5 py-4 text-[#617067]">{formatCurrency(branch.move_out_refunded)}</td>
                  <td className="px-5 py-4 text-[#617067]">{formatCurrency(branch.arrears)}</td>
                </tr>
              ))}
              {data.branches.length === 0 && <tr><td className="px-5 py-8 text-center text-sm text-[#89948c]" colSpan={9}>No branches are available in this scope.</td></tr>}
            </tbody>
          </table>
        </div>
        <PortalPagination page={branchPagination.page} pageCount={branchPagination.pageCount} pageSize={branchPagination.pageSize} total={data.branches.length} onPageChange={branchPagination.setPage} onPageSizeChange={branchPagination.setPageSize} />
      </section>
      <section className="overflow-hidden rounded-2xl border border-[#e7ebe5] bg-white shadow-[0_8px_24px_rgba(27,48,34,0.035)]">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#edf0eb] px-5 py-5 sm:px-6">
          <div className="flex items-center gap-3">
            <span className="grid h-9 w-9 place-items-center rounded-xl bg-[#fbf4e8] text-[#a47b3d]"><AlertCircle size={17} /></span>
            <div>
            <h2 className="text-base font-bold tracking-tight text-[#243b2c]">Unmatched payments</h2>
            <p className="mt-0.5 text-xs text-[#89948c]">Payments that need a tenant or account match.</p>
            </div>
          </div>
          <label className="text-xs font-semibold text-[#607267]">Search payments
            <input type="search" value={unmatchedSearch} onChange={(event) => setUnmatchedSearch(event.target.value)} placeholder="Reference, tenant, branch" className="mt-1 block w-full min-w-56 rounded-xl border border-[#dfe5df] bg-white px-3 py-2 text-sm font-normal" />
          </label>
        </div>
        <div className="divide-y divide-[#f0f2ef]">
          {paymentPagination.pageRecords.map((payment) => (
            <div key={payment.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 transition-colors hover:bg-[#fbfcfa] sm:px-6">
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-[#344b3b]">{payment.reference || payment.account_reference || `Payment ${payment.id}`}</p>
                <p className="mt-1 text-xs text-[#89948c]">{payment.tenant_name || 'Unknown tenant'} · {payment.branch_name || 'Unassigned'}</p>
              </div>
              <div className="flex items-center gap-4">
                <div className="text-right">
                  <p className="text-sm font-bold text-[#344b3b]">{currency.format(Number(payment.amount))}</p>
                  <p className="mt-1 text-[11px] text-[#89948c]">{new Date(payment.received_at).toLocaleDateString()}</p>
                </div>
                <span className="rounded-full bg-[#fbf4e8] px-2.5 py-1 text-[10px] font-bold text-[#97713d]">Needs match</span>
              </div>
            </div>
          ))}
          {unmatchedPayments.length === 0 && (
            <div className="flex items-center gap-3 px-5 py-6 sm:px-6">
              <span className="grid h-8 w-8 place-items-center rounded-full bg-[#eff5eb] text-[#6b8d56]"><Activity size={15} /></span>
              <p className="text-sm text-[#78867b]">{data.unmatched_payments.length === 0 ? 'No unmatched payments in this agency.' : 'No payments match this search.'}</p>
            </div>
          )}
        </div>
        <PortalPagination page={paymentPagination.page} pageCount={paymentPagination.pageCount} pageSize={paymentPagination.pageSize} total={unmatchedPayments.length} onPageChange={paymentPagination.setPage} onPageSizeChange={paymentPagination.setPageSize} />
      </section>
    </div>
  );
}

function PropertiesSection({ data }: { data: PropertyData }) {
  const [search, setSearch] = useState('');
  const [branchFilter, setBranchFilter] = useState('all');
  const [typeFilter, setTypeFilter] = useState('all');
  const [occupancyFilter, setOccupancyFilter] = useState('all');
  const branches = useMemo(
    () => [...new Map(data.properties.map((property) => [property.branch.id, property.branch.name])).entries()],
    [data.properties],
  );
  const propertyTypes = useMemo(
    () => [...new Set(data.properties.map((property) => property.property_type).filter(Boolean))].sort(),
    [data.properties],
  );
  const filteredProperties = useMemo(() => {
    const query = search.trim().toLowerCase();
    return data.properties.filter((property) => {
      const matchesSearch = !query || [
        property.name,
        property.property_type,
        property.location,
        property.address,
        property.branch.name,
        property.landlord?.name || '',
      ].join(' ').toLowerCase().includes(query);
      const matchesBranch = branchFilter === 'all' || String(property.branch.id) === branchFilter;
      const matchesType = typeFilter === 'all' || property.property_type === typeFilter;
      const matchesOccupancy = occupancyFilter === 'all'
        || (occupancyFilter === 'no_units' && property.unit_count === 0)
        || (occupancyFilter === 'vacant' && property.unit_count > 0 && property.occupied_count === 0)
        || (occupancyFilter === 'partial' && property.occupied_count > 0 && property.occupied_count < property.unit_count)
        || (occupancyFilter === 'full' && property.unit_count > 0 && property.occupied_count >= property.unit_count);
      return matchesSearch && matchesBranch && matchesType && matchesOccupancy;
    });
  }, [branchFilter, data.properties, occupancyFilter, search, typeFilter]);
  const pagination = usePortalPagination(filteredProperties);

  return (
    <div className="space-y-6">
      <section className="space-y-4">
        <div className="grid gap-3 rounded-2xl border border-[#e7ebe5] bg-white p-4 shadow-[0_6px_18px_rgba(27,48,34,0.025)] sm:grid-cols-2 xl:grid-cols-4">
          <label className="text-xs font-semibold text-[#607267]">Search properties
            <input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Name, location, landlord" className="mt-1 block w-full rounded-xl border border-[#dfe5df] px-3 py-2 text-sm font-normal" />
          </label>
          <label className="text-xs font-semibold text-[#607267]">Branch
            <select value={branchFilter} onChange={(event) => setBranchFilter(event.target.value)} className="mt-1 block w-full rounded-xl border border-[#dfe5df] bg-white px-3 py-2 text-sm font-normal">
              <option value="all">All branches</option>
              {branches.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </select>
          </label>
          <label className="text-xs font-semibold text-[#607267]">Property type
            <select value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)} className="mt-1 block w-full rounded-xl border border-[#dfe5df] bg-white px-3 py-2 text-sm font-normal">
              <option value="all">All property types</option>
              {propertyTypes.map((type) => <option key={type} value={type}>{type}</option>)}
            </select>
          </label>
          <label className="text-xs font-semibold text-[#607267]">Occupancy
            <select value={occupancyFilter} onChange={(event) => setOccupancyFilter(event.target.value)} className="mt-1 block w-full rounded-xl border border-[#dfe5df] bg-white px-3 py-2 text-sm font-normal">
              <option value="all">All occupancy</option>
              <option value="no_units">No units</option>
              <option value="vacant">Vacant</option>
              <option value="partial">Partially occupied</option>
              <option value="full">Fully occupied</option>
            </select>
          </label>
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          {pagination.pageRecords.map((property) => (
            <PropertyProfileCard
              key={property.id}
              property={normalizeDirectorProperty(property)}
              href={`/admin/properties/${property.id}`}
            />
          ))}
          {filteredProperties.length === 0 && (
            <p className="rounded-2xl border border-dashed border-[#dfe5df] bg-white px-5 py-10 text-center text-sm text-[#89948c] lg:col-span-2">
              {data.properties.length === 0 ? 'No properties are available in this scope.' : 'No properties match these filters.'}
            </p>
          )}
        </div>
        <PortalPagination page={pagination.page} pageCount={pagination.pageCount} pageSize={pagination.pageSize} total={filteredProperties.length} onPageChange={pagination.setPage} onPageSizeChange={pagination.setPageSize} />
      </section>
    </div>
  );
}

function PropertyDetailSection({
  data,
  month,
  onMonthChange,
}: {
  data: PropertyDetailData;
  month: string;
  onMonthChange: (month: string) => void;
}) {
  const property = normalizeDirectorProperty(data.property, data.units.length);
  const summary: PropertyPeriodSummary = {
    invoiced: data.summary.invoiced,
    monthlyInvoiced: data.summary.monthly_invoiced,
    moveInInvoiced: data.summary.move_in_invoiced,
    monthlyPaid: data.summary.monthly_paid,
    moveInPaid: data.summary.move_in_paid,
    moveOutRefunded: data.summary.move_out_refunded,
    monthlyBalance: data.summary.monthly_balance,
    paid: data.summary.paid,
    waived: data.summary.monthly_waived,
    expenses: data.summary.expenses,
    balance: data.summary.balance,
  };
  const units: PropertyUnitRecord[] = data.units.map((unit) => ({
    id: unit.id,
    code: unit.code,
    unitType: unit.unit_type || '',
    status: unit.status || '',
    tenancies: (Array.isArray(unit.tenancies) ? unit.tenancies : []).map((tenancy) => ({
      id: tenancy.id,
      tenantName: tenancy.tenant_name || '',
      tenancyType: tenancy.tenancy_type || '',
      startDate: tenancy.start_date || '',
      status: tenancy.status || '',
      invoiced: tenancy.invoiced || '0',
      paid: tenancy.paid || '0',
      waived: tenancy.waived || '0',
      balance: tenancy.balance || '0',
      paymentStatus: tenancy.payment_status || 'not_paid',
    })),
  }));
  return (
    <PropertyDetailView
      property={property}
      period={data.period}
      month={month}
      summary={summary}
      units={units}
      onMonthChange={onMonthChange}
      backHref="/admin/properties"
    />
  );
}

function FinancialsSection({
  data,
}: { data: FinancialData }) {

  const summary = data.summary;
  const profitLabel = data.profit_scope === 'branch'
    ? 'Selected branch net operating profit'
    : 'Agency net operating profit';
  const potBalances = data.three_pot_balances;
  const taxFilings = data.tax_filings ?? [];
  return (
    <div className="space-y-6">
      <p className="text-xs text-slate-500">
        Staff payroll remains deferred and is excluded from operating profit. Branch profit includes expenses allocated to that branch’s properties; unallocated agency overhead is excluded.
      </p>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <Metric
          label="Gross rent collected"
          value={formatCurrency(summary.collected_rent)}
        />
        <Metric label="Gross rent expected" value={formatCurrency(summary.gross_rent_expected)} />
        <Metric label="Move-in invoices" value={formatCurrency(summary.move_in_invoiced)} />
        <Metric label="Move-out refunds issued" value={formatCurrency(summary.move_out_refund_issued)} />
        <Metric label="Move-out refunds paid" value={formatCurrency(summary.move_out_refund_paid)} />
        <Metric label="Net agency commission revenue" value={formatCurrency(summary.agency_commission_revenue)} />
        <Metric label={profitLabel} value={formatCurrency(summary.agency_net_operating_profit)} />
        <Metric label="Landlord payouts disbursed" value={formatCurrency(summary.paid_payouts)} />
        <Metric label="Active portfolio arrears" value={formatCurrency(summary.arrears)} />
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <Metric label="VAT due for selected period" value={formatCurrency(summary.vat_due)} />
        <Metric label="MRI withheld by agency" value={formatCurrency(summary.mri_withheld)} />
        <Metric label="MRI self-filed by landlords" value={formatCurrency(summary.mri_self_filed)} />
      </div>
      <section className="space-y-3">
        <div>
          <h2 className="text-base font-bold text-slate-900">Three-Pot solvency</h2>
          <p className="mt-1 text-xs text-slate-500">
            Posted cash-ledger balances for the whole agency, not revenue for the selected month. A zero means no qualifying cash-clearing balance has been posted to that pot; it does not mean the agency had no collections.
          </p>
        </div>
        {!potBalances ? (
          <p role="status" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
            Cash-pot balances are missing from the Director API response. Restart or rebuild the core API service so it serves the current ledger-balance response.
          </p>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {[
              ['Pot 1 · Agency operating cash', potBalances.agency_income],
              ['Pot 2 · Landlord trust funds', potBalances.landlord_trust],
              ['Pot 3 · Tenant deposit trust cash', potBalances.deposit_trust],
              ['Tenant deposits recorded (subledger)', potBalances.tenant_deposit_liability],
            ].map(([label, amount]) => (
              <Metric key={label} label={label} value={formatCurrency(amount)} />
            ))}
          </div>
        )}
        {potBalances && Number(potBalances.tenant_deposit_liability) > Number(potBalances.deposit_trust) && (
          <p role="status" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
            Tenant deposit balances exceed the posted Pot 3 cash balance. Review deposit receipts and their cash-pot journal postings before treating the subledger amount as cash held.
          </p>
        )}
      </section>
      <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
        <div className="border-b border-slate-100 px-5 py-4">
          <h2 className="font-bold text-slate-900">KRA filing status</h2>
          <p className="mt-1 text-sm text-slate-500">
            Filing records and proof status are agency-wide; the month filter selects the filing period.
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500">
              <tr>{['Tax', 'Period', 'Taxable amount', 'Tax due', 'Deadline', 'Status', 'Filed / receipt'].map((label) => <th key={label} className="px-3 py-3">{label}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {taxFilings.map((filing) => (
                <tr key={filing.id}>
                  <td className="px-3 py-3 font-semibold">{filing.tax_type.replaceAll('_', ' ').toUpperCase()}</td>
                  <td className="px-3 py-3">{filing.period_start} – {filing.period_end}</td>
                  <td className="px-3 py-3">{currency.format(Number(filing.taxable_amount))}</td>
                  <td className="px-3 py-3 font-semibold">{currency.format(Number(filing.tax_amount))}</td>
                  <td className="px-3 py-3">{filing.due_date}</td>
                  <td className="px-3 py-3">
                    <span className={`rounded-full px-2 py-1 text-xs font-semibold ${filing.status === 'filed' ? 'bg-emerald-100 text-emerald-800' : filing.status === 'ready' ? 'bg-amber-100 text-amber-800' : 'bg-slate-100 text-slate-700'}`}>
                      {filing.status.replaceAll('_', ' ')}
                    </span>
                  </td>
                  <td className="px-3 py-3">{filing.filed_at ? new Date(filing.filed_at).toLocaleDateString() : '—'}{filing.receipt_reference && <span className="block text-xs text-slate-500">{filing.receipt_reference}</span>}</td>
                </tr>
              ))}
              {taxFilings.length === 0 && <tr><td colSpan={7} className="px-4 py-6 text-center text-slate-500">No KRA filing records exist for this period.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
      <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
        <div className="border-b border-slate-100 px-5 py-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-bold text-slate-900">Landlord remittance audit</h2>
              <p className="mt-1 text-sm text-slate-500">Read-only status and payout monitoring. Branch Managers own remittance approval.</p>
            </div>
            <a href="/admin/audit" className="text-sm font-semibold text-emerald-800 underline">Open audit trail</a>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            The table reflects statements prepared for the selected period and branch scope.
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500">
              <tr>{['Landlord', 'Branch', 'Period', 'Collected', 'Commission', 'Expenses', 'Tax', 'Net payout', 'Status', 'Payout'].map((label) => <th key={label} className="px-3 py-3">{label}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.remittances.map((item) => (
                <tr key={item.id}>
                  <td className="px-3 py-3 font-semibold">{item.landlord_name}<span className="block text-xs font-normal text-slate-500">Prepared by {item.prepared_by}</span>{item.reviewed_by && <span className="block text-xs font-normal text-slate-500">Checked by {item.reviewed_by}</span>}</td>
                  <td className="px-3 py-3">{item.branch_name}</td>
                  <td className="px-3 py-3">{item.period_start} – {item.period_end}<span className="block text-xs text-slate-500">Revision {item.revision}</span></td>
                  <td className="px-3 py-3">{currency.format(Number(item.collected_amount))}</td>
                  <td className="px-3 py-3">{currency.format(Number(item.commission_amount))}</td>
                  <td className="px-3 py-3">{currency.format(Number(item.expenses_amount))}</td>
                  <td className="px-3 py-3">{item.tax_amount === null ? '—' : currency.format(Number(item.tax_amount))}</td>
                  <td className="px-3 py-3 font-semibold">{currency.format(Number(item.net_payout))}</td>
                  <td className="px-3 py-3">
                    <span className="rounded-full bg-slate-100 px-2 py-1 text-xs">{item.status.replaceAll('_', ' ')}</span>
                    {item.rejection_reason && <span className="mt-1 block max-w-48 text-xs text-red-700">{item.rejection_reason}</span>}
                  </td>
                  <td className="px-3 py-3">
                    {item.payout_date || item.payout_reference
                      ? `${item.payout_date || 'Date unavailable'} · ${item.payout_reference || 'Reference unavailable'}`
                      : 'Not disbursed'}
                  </td>
                </tr>
              ))}
              {data.remittances.length === 0 && <tr><td className="px-4 py-6 text-center text-slate-500" colSpan={10}>No remittances in this period.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function AuditSection({ data }: { data: AuditData }) {
  const [search, setSearch] = useState('');
  const [actionFilter, setActionFilter] = useState('all');
  const [entityFilter, setEntityFilter] = useState('all');
  const actions = useMemo(() => [...new Set(data.events.map((event) => event.action).filter(Boolean))].sort(), [data.events]);
  const entities = useMemo(() => [...new Set(data.events.map((event) => event.entity).filter(Boolean))].sort(), [data.events]);
  const filteredEvents = useMemo(() => {
    const query = search.trim().toLowerCase();
    return data.events.filter((event) => {
      const matchesSearch = !query || [
        event.user,
        event.email || '',
        event.action,
        event.entity,
        event.ip_address || '',
      ].join(' ').toLowerCase().includes(query);
      return matchesSearch
        && (actionFilter === 'all' || event.action === actionFilter)
        && (entityFilter === 'all' || event.entity === entityFilter);
    });
  }, [actionFilter, data.events, entityFilter, search]);
  const pagination = usePortalPagination(filteredEvents);

  return (
    <div className="space-y-6">
      <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
        <div className="grid gap-3 border-b border-slate-100 bg-slate-50 p-4 sm:grid-cols-3">
          <label className="text-xs font-semibold text-slate-600">Search audit events
            <input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="User, action, entity, IP" className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm font-normal" />
          </label>
          <label className="text-xs font-semibold text-slate-600">Action
            <select value={actionFilter} onChange={(event) => setActionFilter(event.target.value)} className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm font-normal">
              <option value="all">All actions</option>
              {actions.map((action) => <option key={action} value={action}>{action}</option>)}
            </select>
          </label>
          <label className="text-xs font-semibold text-slate-600">Entity
            <select value={entityFilter} onChange={(event) => setEntityFilter(event.target.value)} className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm font-normal">
              <option value="all">All entities</option>
              {entities.map((entity) => <option key={entity} value={entity}>{entity}</option>)}
            </select>
          </label>
        </div>
        <div className="divide-y divide-slate-100">
          {pagination.pageRecords.map((event) => (
            <details key={event.id} className="px-5 py-4">
              <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-3 text-sm">
                <span><span className="font-semibold text-slate-900">{event.action}</span><span className="ml-2 text-slate-500">{event.entity}</span><span className="ml-2 text-emerald-800">{event.user}</span></span>
                <span className="text-xs text-slate-500">{new Date(event.timestamp).toLocaleString()} · {event.ip_address || 'IP unavailable'}</span>
              </summary>
              <div className="mt-3 grid gap-3 md:grid-cols-2">
                <div><p className="text-xs font-bold uppercase text-slate-500">Previous values</p><pre className="mt-1 overflow-auto rounded-lg bg-slate-50 p-3 text-xs">{JSON.stringify(event.old_values, null, 2) || '—'}</pre></div>
                <div><p className="text-xs font-bold uppercase text-slate-500">New values</p><pre className="mt-1 overflow-auto rounded-lg bg-slate-50 p-3 text-xs">{JSON.stringify(event.new_values, null, 2) || '—'}</pre></div>
              </div>
            </details>
          ))}
          {filteredEvents.length === 0 && <p className="px-5 py-6 text-sm text-slate-500">{data.events.length === 0 ? 'No agency audit events found.' : 'No audit events match these filters.'}</p>}
        </div>
        <PortalPagination page={pagination.page} pageCount={pagination.pageCount} pageSize={pagination.pageSize} total={filteredEvents.length} onPageChange={pagination.setPage} onPageSizeChange={pagination.setPageSize} />
      </section>
    </div>
  );
}

function TaxPolicySection({ agencyId }: { agencyId: number }) {
  const [data, setData] = useState<TaxPolicyData | null>(null);
  const [values, setValues] = useState<TaxPolicyValues | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function load() {
    setLoading(true);
    setError('');
    try {
      const result = await requestJson<TaxPolicyData>(
        `/api/director/tax-configurations?agency_id=${agencyId}`,
      );
      setData(result);
      setValues(result.form_defaults);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to load tax policies.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, [agencyId]);

  function update<K extends keyof TaxPolicyValues>(key: K, value: TaxPolicyValues[K]) {
    setValues((current) => current ? { ...current, [key]: value } : current);
  }

  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!values) return;
    setSaving(true);
    setError('');
    setNotice('');
    try {
      await requestJson('/api/director/tax-configurations', {
        method: 'POST',
        body: JSON.stringify({
          agency_id: agencyId,
          effective_from: values.effective_from,
          mri_rate: values.mri_rate,
          vat_registered: values.vat_registered,
          vat_rate: values.vat_rate,
          vat_on_commission_mode: values.vat_on_commission_mode,
          default_commission_rate: values.default_commission_rate,
          default_letting_fee_rate: values.default_letting_fee_rate,
          monthly_remittance_day: values.monthly_remittance_day,
          grace_period_days: values.grace_period_days,
        }),
      });
      setNotice('Agency policy settings saved.');
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to save tax policy.');
    } finally {
      setSaving(false);
    }
  }

  const fieldClass = 'mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm';
  const latestConfiguration = data?.configurations.find(
    (configuration) => configuration.status === 'approved',
  ) ?? null;
  return (
    <section className="max-w-5xl space-y-5 rounded-2xl border border-slate-200 bg-white p-5">
      <div>
        <h2 className="text-lg font-bold text-slate-900">Policy settings</h2>
        <p className="mt-1 text-sm text-slate-600">
          Set the agency-wide MRI/VAT rules and commercial defaults used by remittance and tax workflows. Saved policies take effect from {values?.effective_from || 'the first of next month'}.
        </p>
        <p className="mt-2 rounded-lg bg-slate-50 p-3 text-xs text-slate-700">
          Last modified: {latestConfiguration?.configured_at
            ? `${new Date(latestConfiguration.configured_at).toLocaleString()} by ${latestConfiguration.configured_by}`
            : 'No saved policy record'}
        </p>
      </div>

      {loading && <p className="text-sm text-slate-500">Loading policy settings…</p>}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {!loading && values && (
        <form onSubmit={save} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <label className="text-sm font-semibold">MRI rate (%)
              <input className={fieldClass} type="number" min="0" max="100" step="0.01" value={values.mri_rate} onChange={(event) => update('mri_rate', event.target.value)} />
            </label>
            <label className="flex items-center gap-2 text-sm font-semibold">
              <input type="checkbox" checked={values.vat_registered} onChange={(event) => update('vat_registered', event.target.checked)} />
              Agency VAT registered
            </label>
            <label className="text-sm font-semibold">VAT rate (%)
              <input className={fieldClass} type="number" min="0" max="100" step="0.01" value={values.vat_rate} onChange={(event) => update('vat_rate', event.target.value)} />
            </label>
            <label className="text-sm font-semibold">VAT on commission
              <select className={fieldClass} value={values.vat_on_commission_mode} onChange={(event) => update('vat_on_commission_mode', event.target.value as TaxPolicyValues['vat_on_commission_mode'])}>
                <option value="exclusive">VAT exclusive</option>
                <option value="inclusive">VAT inclusive</option>
              </select>
            </label>
            <label className="text-sm font-semibold">Default commission (%)
              <input className={fieldClass} type="number" min="0" max="100" step="0.01" value={values.default_commission_rate} onChange={(event) => update('default_commission_rate', event.target.value)} />
            </label>
            <label className="text-sm font-semibold">Default letting fee (%)
              <input className={fieldClass} type="number" min="0" max="100" step="0.01" value={values.default_letting_fee_rate} onChange={(event) => update('default_letting_fee_rate', event.target.value)} />
            </label>
            <label className="text-sm font-semibold">Monthly remittance day
              <input className={fieldClass} type="number" min="1" max="31" step="1" value={values.monthly_remittance_day} onChange={(event) => update('monthly_remittance_day', Number(event.target.value))} />
            </label>
            <label className="text-sm font-semibold">Late-penalty grace period (days)
              <input className={fieldClass} type="number" min="0" max="365" step="1" value={values.grace_period_days} onChange={(event) => update('grace_period_days', Number(event.target.value))} />
            </label>
          </div>
          {notice && <p role="status" className="text-sm text-emerald-800">{notice}</p>}
          <button disabled={saving} className="rounded-xl bg-emerald-800 px-4 py-2 text-sm font-bold text-white disabled:opacity-50">
            {saving ? 'Saving…' : 'Save agency policy'}
          </button>
        </form>
      )}
    </section>
  );
}

function SettingsSection({ data, agencyId, onSaved }: { data: SettingsData; agencyId: number; onSaved: () => void }) {
  const [values, setValues] = useState(data.settings);
  const [paybills, setPaybills] = useState<Record<number, string>>({});
  const [templatesText, setTemplatesText] = useState(JSON.stringify(data.settings.sms_templates, null, 2));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    setValues(data.settings);
    setTemplatesText(JSON.stringify(data.settings.sms_templates, null, 2));
    setPaybills(Object.fromEntries(data.branches.map((branch) => [branch.id, branch.paybill_numbers.join(', ')])));
  }, [data]);

  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError('');
    setNotice('');
    try {
      const smsTemplates: unknown = JSON.parse(templatesText);
      if (!smsTemplates || typeof smsTemplates !== 'object' || Array.isArray(smsTemplates)) {
        throw new Error('SMS templates must be a JSON object.');
      }
      await requestJson('/api/director/settings', {
        method: 'PATCH',
        body: JSON.stringify({
          agency_id: agencyId,
          grace_period_days: values.grace_period_days,
          penalty_type: values.penalty_type,
          penalty_rate: values.penalty_rate,
          penalty_flat_fee: values.penalty_flat_fee,
          sms_templates: smsTemplates,
          branch_paybills: Object.fromEntries(
            data.branches.map((branch) => [
              String(branch.id),
              (paybills[branch.id] || '').split(',').map((number) => number.trim()).filter(Boolean),
            ]),
          ),
        }),
      });
      setNotice('Agency settings saved.');
      onSaved();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to save agency settings.');
    } finally {
      setSaving(false);
    }
  }

  const fieldClass = 'mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm';
  return (
    <div className="space-y-6">
      <TaxPolicySection agencyId={agencyId} />
      <form onSubmit={save} className="max-w-4xl space-y-6 rounded-2xl border border-slate-200 bg-white p-5">
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="text-sm font-semibold">Grace period (days)
            <input className={fieldClass} type="number" min="0" max="365" step="1" value={values.grace_period_days} onChange={(event) => setValues({ ...values, grace_period_days: Number(event.target.value) })} />
          </label>
          <label className="text-sm font-semibold">Arrears penalty type
            <select className={fieldClass} value={values.penalty_type} onChange={(event) => setValues({ ...values, penalty_type: event.target.value })}>
              <option value="percentage">Percentage</option>
              <option value="flat">Flat fee</option>
            </select>
          </label>
          {values.penalty_type === 'percentage' ? (
            <label className="text-sm font-semibold">Penalty rate (%)
              <input className={fieldClass} type="number" min="0" max="100" step="0.0001" value={values.penalty_rate} onChange={(event) => setValues({ ...values, penalty_rate: event.target.value })} />
            </label>
          ) : (
            <label className="text-sm font-semibold">Penalty flat fee (KES)
              <input className={fieldClass} type="number" min="0" step="0.01" value={values.penalty_flat_fee} onChange={(event) => setValues({ ...values, penalty_flat_fee: event.target.value })} />
            </label>
          )}
        </div>
        <div className="space-y-3">
          <h2 className="font-bold text-slate-900">Branch payment numbers</h2>
          {data.branches.map((branch) => (
            <label key={branch.id} className="block text-sm font-semibold">{branch.name} ({branch.town})
              <input className={fieldClass} value={paybills[branch.id] ?? ''} onChange={(event) => setPaybills({ ...paybills, [branch.id]: event.target.value })} placeholder="Comma-separated Paybill numbers" />
            </label>
          ))}
          {data.branches.length === 0 && <p className="text-sm text-slate-500">No branches are assigned to this agency.</p>}
        </div>
        <label className="block text-sm font-semibold">SMS templates (JSON object)
          <textarea className={`${fieldClass} min-h-32 font-mono`} value={templatesText} onChange={(event) => setTemplatesText(event.target.value)} />
        </label>
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        {notice && <p role="status" className="text-sm text-emerald-800">{notice}</p>}
        <button disabled={saving} className="rounded-xl bg-emerald-800 px-4 py-2 text-sm font-bold text-white disabled:opacity-50">{saving ? 'Saving…' : 'Save agency settings'}</button>
      </form>
    </div>
  );
}

export default function DirectorWorkspace() {
  const pathname = usePathname();
  const { agency, branchId, userName } = useDirectorPortal();
  const propertyDetailMatch = pathname.match(/^\/admin\/properties\/(\d+)\/?$/);
  const propertyId = propertyDetailMatch ? propertyDetailMatch[1] : null;
  const page = pathname.split('/').filter(Boolean).at(-1) || 'dashboard';
  const view = propertyId ? 'property-detail' : page === 'dashboard' ? 'overview' : page;
  const [data, setData] = useState<WorkspaceData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [refreshKey, setRefreshKey] = useState(0);
  const [month, setMonth] = useState(() => new Date().toISOString().slice(0, 7));
  const [financialPeriodMode, setFinancialPeriodMode] = useState<'month' | 'range'>('month');
  const [financialFrom, setFinancialFrom] = useState(() => `${new Date().toISOString().slice(0, 7)}-01`);
  const [financialTo, setFinancialTo] = useState(() => new Date().toISOString().slice(0, 10));
  const [auditAction, setAuditAction] = useState('');
  const [auditUser, setAuditUser] = useState('');
  const [auditFrom, setAuditFrom] = useState('');
  const [auditTo, setAuditTo] = useState('');
  const [auditFilters, setAuditFilters] = useState({ action: '', user: '', from: '', to: '' });

  const query = useMemo(() => {
    const params = new URLSearchParams();
    if (agency) params.set('agency_id', String(agency.id));
    if ((view === 'overview' || view === 'properties' || view === 'financials' || view === 'property-detail') && branchId !== 'all') {
      params.set('branch_id', String(branchId));
    }
    if (view === 'overview' || view === 'property-detail') params.set('month', month);
    if (view === 'financials' && financialPeriodMode === 'month') params.set('month', month);
    if (view === 'financials' && financialPeriodMode === 'range') {
      params.set('from', financialFrom);
      params.set('to', financialTo);
    }
    if (view === 'audit') {
      for (const [key, value] of Object.entries(auditFilters)) if (value) params.set(key, value);
    }
    return params.toString();
  }, [agency, auditFilters, branchId, financialFrom, financialPeriodMode, financialTo, month, view]);

  const load = useCallback(() => setRefreshKey((key) => key + 1), []);

  useEffect(() => {
    if (view === 'staff' || !agency) {
      setData(null);
      setLoading(false);
      return;
    }
    const endpoints: Record<string, string> = {
      overview: 'overview',
      properties: 'properties',
      financials: 'financials',
      'property-detail': `properties/${propertyId}`,
      audit: 'audit-logs',
      settings: 'settings',
    };
    const endpoint = endpoints[view];
    if (!endpoint) return;
    let active = true;
    setLoading(true);
    setError('');
    void requestJson<WorkspaceData>(`/api/director/${endpoint}?${query}`)
      .then((result) => {
        if (active) setData(result);
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : 'Unable to load Director portal data.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [agency, query, refreshKey, view]);

  if (view === 'staff') {
    return <main className="mx-auto max-w-[1440px] space-y-6 px-4 py-8 sm:px-6 lg:px-8"><StaffManagement selectedAgencyId={agency?.id ?? null} /></main>;
  }

  if (!agency) {
    return <main className="p-8"><p role="alert" className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">No active Director agency is selected.</p></main>;
  }

  return (
    <main className="mx-auto max-w-[1440px] space-y-6 px-4 py-7 sm:px-6 lg:px-8 lg:py-9">
      {(view === 'overview' || view === 'financials') && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#e7ebe5] bg-white px-4 py-3 shadow-[0_6px_18px_rgba(27,48,34,0.025)] sm:px-5">
          <div>
            <p className="text-xs font-bold text-[#425849]">Reporting period</p>
            <p className="mt-0.5 text-[11px] text-[#8a968e]">Choose a reporting month or date range.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {view === 'financials' && (
              <label className="text-xs font-semibold text-[#607267]">
                <span className="sr-only">Financial period type</span>
                <select aria-label="Financial period type" className="rounded-xl border border-[#dfe5df] bg-[#fbfcfa] px-3 py-2 text-sm font-semibold text-[#34503d]" value={financialPeriodMode} onChange={(event) => setFinancialPeriodMode(event.target.value as 'month' | 'range')}>
                  <option value="month">Month</option>
                  <option value="range">Date range</option>
                </select>
              </label>
            )}
            {view === 'financials' && financialPeriodMode === 'range' ? (
              <>
                <label className="text-xs font-semibold text-[#607267]">From
                  <input aria-label="Period from" className="ml-2 rounded-xl border border-[#dfe5df] bg-[#fbfcfa] px-3 py-2 text-sm font-semibold text-[#34503d]" type="date" value={financialFrom} onChange={(event) => setFinancialFrom(event.target.value)} />
                </label>
                <label className="text-xs font-semibold text-[#607267]">To
                  <input aria-label="Period to" className="ml-2 rounded-xl border border-[#dfe5df] bg-[#fbfcfa] px-3 py-2 text-sm font-semibold text-[#34503d]" type="date" value={financialTo} onChange={(event) => setFinancialTo(event.target.value)} />
                </label>
              </>
            ) : (
              <label className="text-xs font-semibold text-[#607267]">
                <span className="sr-only">Reporting month</span>
                <input aria-label="Reporting month" className="rounded-xl border border-[#dfe5df] bg-[#fbfcfa] px-3 py-2 text-sm font-semibold text-[#34503d] outline-none transition focus:border-[#89a66b] focus:ring-4 focus:ring-[#eaf1e4]" type="month" value={month} onChange={(event) => setMonth(event.target.value)} />
              </label>
            )}
          </div>
        </div>
      )}
      {view === 'audit' && (
        <form className="flex flex-wrap items-end gap-3 rounded-2xl border border-[#e7ebe5] bg-white p-5 shadow-[0_6px_18px_rgba(27,48,34,0.025)]" onSubmit={(event) => {
          event.preventDefault();
          setAuditFilters({ action: auditAction, user: auditUser, from: auditFrom, to: auditTo });
        }}>
          <label className="text-xs font-semibold text-slate-600">Action<input className="mt-1 block rounded-lg border border-slate-300 px-3 py-2 text-sm" value={auditAction} onChange={(event) => setAuditAction(event.target.value)} /></label>
          <label className="text-xs font-semibold text-slate-600">User<input className="mt-1 block rounded-lg border border-slate-300 px-3 py-2 text-sm" value={auditUser} onChange={(event) => setAuditUser(event.target.value)} /></label>
          <label className="text-xs font-semibold text-slate-600">From<input className="mt-1 block rounded-lg border border-slate-300 px-3 py-2 text-sm" type="date" value={auditFrom} onChange={(event) => setAuditFrom(event.target.value)} /></label>
          <label className="text-xs font-semibold text-slate-600">To<input className="mt-1 block rounded-lg border border-slate-300 px-3 py-2 text-sm" type="date" value={auditTo} onChange={(event) => setAuditTo(event.target.value)} /></label>
          <button className="rounded-xl bg-[#244a35] px-4 py-2 text-sm font-bold text-white transition hover:bg-[#193c2a]">Filter events</button>
        </form>
      )}
      {error && <p role="alert" className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</p>}
      {loading && <PortalLoading label={`Loading ${view === 'overview' ? 'executive overview' : view}...`} rows={5} />}
      {!loading && !error && view === 'overview' && data && 'totals' in data && <OverviewSection data={data} userName={userName} />}
      {!loading && !error && view === 'properties' && data && 'properties' in data && <PropertiesSection data={data} />}
      {!loading && !error && view === 'property-detail' && data && 'property' in data && <PropertyDetailSection data={data} month={month} onMonthChange={setMonth} />}
      {!loading && !error && view === 'financials' && data && 'remittances' in data && <FinancialsSection data={data} />}
      {!loading && !error && view === 'audit' && data && 'events' in data && <AuditSection data={data} />}
      {!loading && !error && view === 'settings' && data && 'settings' in data && <SettingsSection data={data} agencyId={agency.id} onSaved={load} />}
    </main>
  );
}
