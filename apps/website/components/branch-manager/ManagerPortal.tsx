'use client';

import Link from 'next/link';
import { type FormEvent, type ReactNode, useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity,
  AlertCircle,
  ArrowUpRight,
  Building2,
  CalendarClock,
  ClipboardCheck,
  Download,
  LayoutDashboard,
  LoaderCircle,
  LockKeyhole,
  Map,
  Printer,
  ShieldCheck,
  RefreshCw,
} from 'lucide-react';
import ManagerApprovalDesk from './ManagerApprovalDesk';
import SignOutButton from '../auth/SignOutButton';
import { PortalPagination, PortalSectionBanner, usePortalPagination } from '../property-officer/PortalUI';
import { ResponsivePortalSidebar } from '../ui/ResponsivePortalSidebar';

type Section = 'dashboard' | 'approvals' | 'operations' | 'reports';
type Branch = { id: number; name: string; town: string };
type BasePayload = {
  branches: Branch[];
  branch_id: number;
  branch_name: string;
  manager_name: string;
};
type PropertyOption = { id: number; name: string };
type CashByUser = {
  user_id: number | null;
  user_name: string;
  amount: string;
  count: number;
};
type DashboardPayload = BasePayload & {
  as_of: string;
  metrics: {
    occupancy_percent: number;
    occupied_units: number;
    total_units: number;
    expected_rent: string;
    collected_rent: string;
    active_arrears: string;
    overdue_30_plus: string;
    vacant_units: number;
    booked_units: number;
    today_cash: string;
    cash_by_user: CashByUser[];
  };
  pending_approvals: {
    remittances: number;
    move_out_refunds: number;
    waivers: number;
    agreement_terms: number;
    blacklist_reviews: number;
    total: number;
  };
  cutoffs: Record<string, {
    due_at: string;
    seconds_remaining: number;
    countdown: { days: number; hours: number; minutes: number; seconds: number };
  }>;
};
type ArrearsRow = {
  invoice_id: number;
  invoice_number: string;
  tenancy_id: number;
  tenant: string;
  property_id: number;
  property_name: string;
  unit_code: string;
  due_date: string;
  days_overdue: number;
  bucket: string;
  outstanding: string;
  total_due: string;
  demand_letter: { id: number; reference: string; issued_on: string; due_on: string } | null;
  active_payment_plan_id: number | null;
  distress_escalation: {
    escalation_type: 'auctioneer' | 'distress';
    reason: string;
    timestamp?: string;
  } | null;
};
type VacancyRow = {
  unit_id: number;
  property_id: number;
  property_name: string;
  unit_code: string;
  status: string;
  vacant_since: string | null;
  days_vacant: number | null;
  prolonged_vacancy: boolean;
  tenant_name: string | null;
  notice_end_date: string | null;
  expected_move_in_date: string | null;
  move_in_status: string | null;
};
type OperationsPayload = BasePayload & {
  as_of: string;
  property_options: PropertyOption[];
  arrears: ArrearsRow[];
  vacancies: VacancyRow[];
  maintenance: Array<{
    id: number;
    property_name: string;
    unit_code: string | null;
    title: string;
    category: string;
    priority: string;
    status: string;
    assigned_to: string | null;
    created_at: string;
    open_days: number;
    aged_7_days: boolean;
    quotation_count: number;
    awaiting_landlord_approval: boolean;
  }>;
  caretaker_sla: {
    open_inspections: Array<{
      id: number;
      property_name: string;
      unit_code: string | null;
      title: string;
      inspection_type: string;
      scheduled_for: string;
      status: string;
      responsible_staff: string;
      pending_checklist_items: number;
      overdue: boolean;
    }>;
    pending_move_in_checklists: Array<{
      id: number;
      property_name: string;
      unit_code: string;
      title: string;
    }>;
    published_water_readings_this_month: number;
    draft_water_readings_this_month: number;
  };
};
type ReportsPayload = BasePayload & {
  from: string;
  to: string;
  property_options: PropertyOption[];
  daily_cash: {
    total: string;
    deposit_matching_available: boolean;
    entries: Array<CashByUser & { day: string }>;
  };
  collections: {
    expected: string;
    collected: string;
    properties: Array<{
      property_id: number;
      property_name: string;
      expected: string;
      collected: string;
      outstanding: string;
      collectors: CashByUser[];
    }>;
  };
  vacancy: {
    vacant_unit_count: number;
    average_days_vacant: number;
    units: VacancyRow[];
  };
  leasing: {
    leads: number;
    converted_leads: number;
    conversion_percent: number;
    move_ins: number;
    move_outs: number;
  };
};
type Payload = DashboardPayload | OperationsPayload | ReportsPayload;
type Draft = { total: string; instalment: string; start: string; reason: string };
type EscalationDraft = { type: 'auctioneer' | 'distress'; reason: string };

const currency = new Intl.NumberFormat('en-KE', {
  style: 'currency',
  currency: 'KES',
  maximumFractionDigits: 0,
});
const navItems: Array<{ id: Section; label: string; href: string; icon: typeof LayoutDashboard }> = [
  { id: 'dashboard', label: 'Dashboard', href: '/branch-manager/dashboard', icon: LayoutDashboard },
  { id: 'approvals', label: 'Approval center', href: '/branch-manager/approvals', icon: ClipboardCheck },
  { id: 'operations', label: 'Operations & arrears', href: '/branch-manager/operations', icon: Map },
  { id: 'reports', label: 'Branch reports', href: '/branch-manager/reports', icon: Download },
];
const SECTION_COPY: Record<Section, { eyebrow: string; title: string; description: string }> = {
  dashboard: {
    eyebrow: 'Branch oversight · Command center',
    title: 'Branch dashboard.',
    description: 'Review branch occupancy, rent collections, arrears, daily cash, approval workload, and key monthly cutoffs.',
  },
  approvals: {
    eyebrow: 'Branch oversight · Maker–Checker',
    title: 'Approval center.',
    description: 'Review remittance runs, move-out deposit settlements, waivers, agreement edits, and tenant blacklist requests.',
  },
  operations: {
    eyebrow: 'Branch oversight · Operations',
    title: 'Operations & arrears control.',
    description: 'Monitor arrears escalation, vacancies, maintenance progress, caretaker inspections, and month-end meter readings.',
  },
  reports: {
    eyebrow: 'Branch oversight · Reporting',
    title: 'Branch reports.',
    description: 'Review branch-scoped cash collections, rent performance, vacancy, and lead-to-lease and tenancy movement.',
  },
};

function formatAmount(value: string | number) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? currency.format(parsed) : '—';
}

function formatDate(value: string | null | undefined) {
  if (!value) return '—';
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime())
    ? '—'
    : new Intl.DateTimeFormat('en-KE', { dateStyle: 'medium', timeZone: 'Africa/Nairobi' }).format(parsed);
}

function formatDateTime(value: string) {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime())
    ? '—'
    : new Intl.DateTimeFormat('en-KE', {
      dateStyle: 'medium',
      timeStyle: 'short',
      timeZone: 'Africa/Nairobi',
    }).format(parsed);
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    credentials: 'same-origin',
    cache: 'no-store',
    ...init,
  });
  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    throw new Error(`The Manager service returned an invalid response (HTTP ${response.status}).`);
  }
  if (!response.ok) {
    const data = payload as { error?: unknown; detail?: unknown; title?: unknown } | null;
    const message = typeof data?.error === 'string'
      ? data.error
      : typeof data?.detail === 'string'
        ? data.detail
        : typeof data?.title === 'string'
          ? data.title
          : `Manager request failed (HTTP ${response.status}).`;
    throw new Error(message);
  }
  return payload as T;
}

function EmptyState({ children }: { children: string }) {
  return <p className="rounded-xl border border-dashed border-slate-300 bg-slate-50 p-5 text-sm text-slate-500">{children}</p>;
}

function Panel({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
      <div className="mb-4">
        <h2 className="font-bold text-slate-900">{title}</h2>
        {description && <p className="mt-1 text-sm text-slate-500">{description}</p>}
      </div>
      {children}
    </section>
  );
}

function ManagerPortalShell({
  section,
  branchId,
  branches,
  managerName,
  onBranchChange,
  children,
}: {
  section: Section;
  branchId: string;
  branches: Branch[];
  managerName: string;
  onBranchChange: (id: string) => void;
  children: ReactNode;
}) {
  const selectedBranch = branches.find((branch) => String(branch.id) === branchId);
  const sectionCopy = SECTION_COPY[section];
  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-[#f5f6f4] text-[#172820]">
      <header className="z-30 flex min-h-[76px] shrink-0 flex-wrap items-center justify-between gap-3 border-b border-[#e6e9e5] bg-white/95 px-4 py-3 shadow-[0_3px_16px_rgba(20,40,31,0.04)] backdrop-blur sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-4">
          <Link href="/branch-manager/dashboard" className="flex shrink-0 items-center gap-3">
            <span className="grid h-11 w-11 place-items-center rounded-2xl bg-[#163a2e] text-[#c5f06e] shadow-[0_5px_14px_rgba(22,58,46,0.18)]">
              <Building2 size={21} strokeWidth={1.8} />
            </span>
            <span>
              <span className="block text-[10px] font-bold uppercase tracking-[0.2em] text-[#698074]">Legacy Real Estate</span>
              <span className="block truncate text-sm font-bold text-[#18372b]">{managerName || 'Branch Manager'}</span>
            </span>
          </Link>
          <span className="hidden h-8 w-px bg-slate-200 lg:block" />
          <span className="hidden items-center gap-2 rounded-full bg-[#f3f6f2] px-3 py-1.5 text-xs font-semibold text-[#466253] lg:inline-flex">
            <Activity size={14} className="text-[#668d56]" /> Branch oversight
          </span>
        </div>
        <div className="flex flex-wrap items-center justify-end gap-2">
          {branches.length > 1 && (
            <select
              aria-label="Branch"
              value={branchId}
              onChange={(event) => onBranchChange(event.target.value)}
              className="max-w-[44vw] rounded-xl border border-[#dfe5df] bg-white px-2 py-2.5 text-xs font-semibold text-[#294536] outline-none transition focus:border-[#89a66b] focus:ring-4 focus:ring-[#eaf1e4] sm:max-w-56 sm:px-3"
            >
              {branches.map((branch) => <option key={branch.id} value={branch.id}>{branch.name} · {branch.town}</option>)}
            </select>
          )}
          {selectedBranch && branches.length === 1 && (
            <span className="rounded-xl border border-[#dfe5df] bg-[#f8faf7] px-3 py-2.5 text-xs font-semibold text-[#45604f]">{selectedBranch.name}</span>
          )}
          <SignOutButton />
        </div>
      </header>
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden md:flex-row">
        <ResponsivePortalSidebar label="Branch Manager navigation" desktopWidthClass="md:w-[260px]" className="border-r border-[#e6e9e5] bg-white px-4 py-7">
          <div className="mb-5 shrink-0 px-3">
            <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-[#91a095]">Workspace</p>
            <p className="mt-1 truncate text-xs text-[#8a978e]">{selectedBranch?.name || 'Branch operations'}</p>
          </div>
          <nav className="flex-1 space-y-1.5 overflow-y-auto" aria-label="Branch Manager sections">
            {navItems.map(({ id, label, href, icon: Icon }) => {
              const active = section === id;
              const target = branchId ? `${href}?branch_id=${encodeURIComponent(branchId)}` : href;
              return (
                <Link key={id} href={target} aria-current={active ? 'page' : undefined}
                  className={`group flex items-center gap-3 rounded-xl border px-3 py-3 text-[13px] transition ${active ? 'border-[#e1ebd8] bg-[#f1f6ed] font-bold text-[#234630] shadow-[0_2px_8px_rgba(30,60,40,0.04)]' : 'border-transparent font-medium text-[#68776d] hover:bg-[#f7f9f6] hover:text-[#234630]'}`}>
                  <Icon size={17} strokeWidth={active ? 2.2 : 1.8} className={active ? 'text-[#668a4c]' : 'text-[#91a095] transition group-hover:text-[#668a4c]'} />
                  <span className="flex-1">{label}</span>
                  {active && <span className="h-1.5 w-1.5 rounded-full bg-[#83a95d]" />}
                </Link>
              );
            })}
          </nav>
          <div className="mt-auto shrink-0 pt-4">
            <div className="rounded-2xl border border-[#e7ece5] bg-[#f8faf7] p-4">
              <span className="grid h-8 w-8 place-items-center rounded-xl bg-white text-[#638256] shadow-sm"><LockKeyhole size={15} /></span>
              <p className="mt-3 text-xs font-bold text-[#314b39]">Branch-scoped access</p>
              <p className="mt-1 text-[11px] leading-relaxed text-[#839087]">Approvals and operational records are limited to your assigned branch.</p>
            </div>
          </div>
        </ResponsivePortalSidebar>
        <div className="min-h-0 min-w-0 flex-1 overflow-y-auto">
          <div className="mx-auto max-w-[1440px] px-4 pt-5 sm:px-6 lg:px-8">
            <PortalSectionBanner
              eyebrow={`${selectedBranch?.name || 'Branch operations'} · ${sectionCopy.eyebrow}`}
              title={sectionCopy.title}
              description={sectionCopy.description}
            />
          </div>
          <main className="mx-auto max-w-[1440px] space-y-6 px-4 py-6 sm:px-6 lg:px-8">{children}</main>
        </div>
      </div>
    </div>
  );
}

function MetricCard({ label, value, detail, alert = false }: { label: string; value: string; detail: string; alert?: boolean }) {
  return (
    <div className={`rounded-2xl border bg-white p-5 shadow-sm ${alert ? 'border-amber-300' : 'border-slate-200'}`}>
      <p className="text-xs font-bold uppercase tracking-wider text-slate-500">{label}</p>
      <p className={`mt-2 text-2xl font-bold ${alert ? 'text-amber-800' : 'text-slate-900'}`}>{value}</p>
      <p className="mt-1 text-xs text-slate-500">{detail}</p>
    </div>
  );
}

function Dashboard({ data }: { data: DashboardPayload }) {
  const metrics = data.metrics;
  const approvals = data.pending_approvals;
  const approvalItems = [
    ['Remittance runs', approvals.remittances],
    ['Move-out refunds', approvals.move_out_refunds],
    ['Waivers / credit notes', approvals.waivers],
    ['Agreement edits', approvals.agreement_terms],
    ['Blacklist reviews', approvals.blacklist_reviews],
  ] as const;
  const cutoffs = [
    ['Remittance lock · 9th, 23:59 EAT', data.cutoffs.remittance_lock],
    ['Landlord payouts · 10th', data.cutoffs.payout],
    ['Billing & meter cutoff', data.cutoffs.billing],
  ] as const;

  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          label="Portfolio occupancy"
          value={`${metrics.occupancy_percent}%`}
          detail={`${metrics.occupied_units} occupied of ${metrics.total_units} active units`}
        />
        <MetricCard
          label="Current-month collections"
          value={formatAmount(metrics.collected_rent)}
          detail={`Expected invoiced: ${formatAmount(metrics.expected_rent)}`}
        />
        <MetricCard
          label="Active arrears"
          value={formatAmount(metrics.active_arrears)}
          detail={`${formatAmount(metrics.overdue_30_plus)} at least 30 days overdue`}
          alert={Number(metrics.overdue_30_plus) > 0}
        />
        <MetricCard
          label="Vacant / booked units"
          value={`${metrics.vacant_units} / ${metrics.booked_units}`}
          detail="Units with current vacancy or move-in booking status"
        />
        <MetricCard
          label="Cash received today"
          value={formatAmount(metrics.today_cash)}
          detail="Recorded physical cash receipts"
        />
        <Link
          href={`/branch-manager/approvals${data.branch_id ? `?branch_id=${data.branch_id}` : ''}`}
          className="rounded-2xl border border-emerald-800 bg-emerald-900 p-5 text-white shadow-sm hover:bg-emerald-800"
        >
          <p className="text-xs font-bold uppercase tracking-wider text-emerald-200">Unified approval queue</p>
          <p className="mt-2 text-2xl font-bold">{approvals.total} pending</p>
          <p className="mt-1 flex items-center gap-1 text-xs text-emerald-100">Open approval center <ArrowUpRight size={14} /></p>
        </Link>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1.2fr_1fr]">
        <Panel title="Pending approvals" description="All approval categories lead to the single Manager approval desk.">
          <div className="grid gap-3 sm:grid-cols-2">
            {approvalItems.map(([label, count]) => (
              <Link
                key={label}
                href={`/branch-manager/approvals${data.branch_id ? `?branch_id=${data.branch_id}` : ''}`}
                className="flex items-center justify-between rounded-xl bg-slate-50 px-4 py-3 text-sm hover:bg-emerald-50"
              >
                <span className="text-slate-700">{label}</span>
                <span className="rounded-full bg-white px-3 py-1 font-bold text-emerald-900 shadow-sm">{count}</span>
              </Link>
            ))}
          </div>
        </Panel>
        <Panel title="Operational cutoffs" description="Times are calculated in Africa/Nairobi.">
          <div className="space-y-3">
            {cutoffs.map(([label, item]) => (
              <div key={label} className="flex items-start gap-3 rounded-xl bg-slate-50 p-3">
                <CalendarClock className="mt-0.5 text-emerald-800" size={18} />
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-slate-800">{label}</p>
                  <p className="text-xs text-slate-500">{formatDateTime(item.due_at)}</p>
                </div>
                <span className="whitespace-nowrap text-xs font-bold text-emerald-800">
                  {item.countdown.days}d {item.countdown.hours}h {item.countdown.minutes}m
                </span>
              </div>
            ))}
          </div>
        </Panel>
      </div>

      <Panel title="Daily cash by collector" description={`As of ${formatDateTime(data.as_of)}. Includes recorded cash receipts, not an independent bank-deposit reconciliation.`}>
        {metrics.cash_by_user.length === 0 ? (
          <EmptyState>No cash receipts have been recorded for this branch today.</EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[32rem] text-left text-sm">
              <thead className="border-b text-xs uppercase text-slate-500">
                <tr><th className="py-2">Collected by</th><th className="py-2">Receipts</th><th className="py-2 text-right">Amount</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {metrics.cash_by_user.map((row) => (
                  <tr key={row.user_id ?? 'unassigned'}>
                    <td className="py-3 font-semibold">{row.user_name}</td>
                    <td className="py-3">{row.count}</td>
                    <td className="py-3 text-right font-semibold">{formatAmount(row.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </>
  );
}

function Operations({ data, branchId, onRefresh }: { data: OperationsPayload; branchId: string; onRefresh: () => void }) {
  const [planFor, setPlanFor] = useState<number | null>(null);
  const [escalationFor, setEscalationFor] = useState<number | null>(null);
  const [arrearsPropertyId, setArrearsPropertyId] = useState('');
  const [minimumDaysOverdue, setMinimumDaysOverdue] = useState('');
  const [maximumDaysOverdue, setMaximumDaysOverdue] = useState('');
  const [vacancyPropertyId, setVacancyPropertyId] = useState('');
  const [vacancyStatus, setVacancyStatus] = useState('');
  const [planDraft, setPlanDraft] = useState<Draft>({ total: '', instalment: '', start: '', reason: '' });
  const [escalationDraft, setEscalationDraft] = useState<EscalationDraft>({ type: 'distress', reason: '' });
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const invalidDaysRange = minimumDaysOverdue !== '' && maximumDaysOverdue !== ''
    && Number(minimumDaysOverdue) > Number(maximumDaysOverdue);
  const filteredArrears = useMemo(
    () => invalidDaysRange ? [] : data.arrears.filter((row) => (
      (!arrearsPropertyId || String(row.property_id) === arrearsPropertyId)
      && (minimumDaysOverdue === '' || row.days_overdue >= Number(minimumDaysOverdue))
      && (maximumDaysOverdue === '' || row.days_overdue <= Number(maximumDaysOverdue))
    )),
    [arrearsPropertyId, data.arrears, invalidDaysRange, maximumDaysOverdue, minimumDaysOverdue],
  );
  const arrearsPagination = usePortalPagination(filteredArrears);
  const vacancyStatuses = useMemo(
    () => Array.from(new Set(data.vacancies.map((unit) => unit.status))).sort(),
    [data.vacancies],
  );
  const filteredVacancies = useMemo(
    () => data.vacancies.filter((unit) => (
      (!vacancyPropertyId || String(unit.property_id) === vacancyPropertyId)
      && (!vacancyStatus || unit.status === vacancyStatus)
    )),
    [data.vacancies, vacancyPropertyId, vacancyStatus],
  );
  const vacancyPagination = usePortalPagination(filteredVacancies);

  useEffect(() => {
    setArrearsPropertyId('');
    setMinimumDaysOverdue('');
    setMaximumDaysOverdue('');
    setVacancyPropertyId('');
    setVacancyStatus('');
  }, [data.branch_id]);

  async function issueDemandLetter(row: ArrearsRow) {
    setBusy(`demand-${row.invoice_id}`);
    setActionError(null);
    setNotice(null);
    try {
      const result = await requestJson<{ demand_letter: { reference: string } }>(
        `/api/invoices/${row.invoice_id}/demand-letter?branch_id=${encodeURIComponent(branchId)}`,
        { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' },
      );
      setNotice(`Demand letter ${result.demand_letter.reference} issued for ${row.tenant}.`);
      onRefresh();
    } catch (failure) {
      setActionError(failure instanceof Error ? failure.message : 'Unable to issue the demand letter.');
    } finally {
      setBusy(null);
    }
  }

  async function createPlan(event: FormEvent<HTMLFormElement>, row: ArrearsRow) {
    event.preventDefault();
    setBusy(`plan-${row.invoice_id}`);
    setActionError(null);
    setNotice(null);
    try {
      await requestJson(`/api/tenancies/${row.tenancy_id}/payment-plans/create?branch_id=${encodeURIComponent(branchId)}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          total_amount: planDraft.total,
          instalment_amount: planDraft.instalment,
          start_date: planDraft.start,
          reason: planDraft.reason,
          branch_id: Number(branchId),
        }),
      });
      setNotice(`Payment plan recorded for ${row.tenant}.`);
      setPlanFor(null);
      onRefresh();
    } catch (failure) {
      setActionError(failure instanceof Error ? failure.message : 'Unable to record the payment plan.');
    } finally {
      setBusy(null);
    }
  }

  async function tagEscalation(event: FormEvent<HTMLFormElement>, row: ArrearsRow) {
    event.preventDefault();
    setBusy(`escalation-${row.invoice_id}`);
    setActionError(null);
    setNotice(null);
    try {
      await requestJson(`/api/manager/invoices/${row.invoice_id}/distress-escalation?branch_id=${encodeURIComponent(branchId)}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          escalation_type: escalationDraft.type,
          reason: escalationDraft.reason,
          branch_id: Number(branchId),
        }),
      });
      setNotice(`Escalation tag recorded for ${row.tenant}.`);
      setEscalationFor(null);
      onRefresh();
    } catch (failure) {
      setActionError(failure instanceof Error ? failure.message : 'Unable to record the escalation tag.');
    } finally {
      setBusy(null);
    }
  }

  const inspectionCount = data.caretaker_sla.open_inspections.length;
  const overdueInspections = data.caretaker_sla.open_inspections.filter((inspection) => inspection.overdue).length;
  const agedTickets = data.maintenance.filter((ticket) => ticket.aged_7_days).length;
  const landlordApprovals = data.maintenance.filter((ticket) => ticket.awaiting_landlord_approval).length;

  return (
    <>
      {(notice || actionError) && (
        <div className={`rounded-xl border p-3 text-sm ${actionError ? 'border-red-200 bg-red-50 text-red-800' : 'border-emerald-200 bg-emerald-50 text-emerald-900'}`} role={actionError ? 'alert' : 'status'}>
          {actionError || notice}
        </div>
      )}
      <Panel title="Arrears escalation & legal action" description="Only issued invoices with a live balance are listed. Actions are recorded against the branch-scoped tenancy.">
        <div className="mb-4 grid gap-3 sm:grid-cols-3">
          <label className="text-xs font-semibold text-slate-600">Property
            <select
              aria-label="Filter arrears by property"
              className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              value={arrearsPropertyId}
              onChange={(event) => setArrearsPropertyId(event.target.value)}
            >
              <option value="">All properties</option>
              {data.property_options.map((property) => <option key={property.id} value={property.id}>{property.name}</option>)}
            </select>
          </label>
          <label className="text-xs font-semibold text-slate-600">Overdue days from
            <input
              aria-label="Minimum days overdue"
              className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              type="number"
              min="0"
              step="1"
              value={minimumDaysOverdue}
              onChange={(event) => setMinimumDaysOverdue(event.target.value)}
            />
          </label>
          <label className="text-xs font-semibold text-slate-600">Overdue days to
            <input
              aria-label="Maximum days overdue"
              className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              type="number"
              min="0"
              step="1"
              value={maximumDaysOverdue}
              onChange={(event) => setMaximumDaysOverdue(event.target.value)}
            />
          </label>
        </div>
        {invalidDaysRange && <p className="mb-3 text-sm text-red-700" role="alert">The maximum overdue days must be greater than or equal to the minimum.</p>}
        {data.arrears.length === 0 ? (
          <EmptyState>There are no active arrears in this branch.</EmptyState>
        ) : filteredArrears.length === 0 ? (
          <EmptyState>No active arrears match these filters.</EmptyState>
        ) : (
          <div className="space-y-4">
            {arrearsPagination.pageRecords.map((row) => (
              <article key={row.invoice_id} className="rounded-xl border border-slate-200 p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h3 className="font-bold">{row.tenant} <span className="font-normal text-slate-500">· {row.property_name} / {row.unit_code}</span></h3>
                    <p className="mt-1 text-xs text-slate-500">{row.invoice_number} · Due {formatDate(row.due_date)} · {row.days_overdue} days overdue</p>
                  </div>
                  <div className="text-right">
                    <p className="font-bold text-red-800">{formatAmount(row.total_due)}</p>
                    <p className="text-xs text-slate-500">{row.bucket} · balance {formatAmount(row.outstanding)}</p>
                  </div>
                </div>
                <div className="mt-3 flex flex-wrap gap-2">
                  {row.demand_letter ? (
                    <span className="rounded-full bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-900">Demand letter {row.demand_letter.reference}</span>
                  ) : (
                    <button className="rounded-lg bg-emerald-800 px-3 py-2 text-xs font-bold text-white disabled:opacity-50" disabled={busy !== null} onClick={() => void issueDemandLetter(row)}>
                      {busy === `demand-${row.invoice_id}` ? 'Issuing…' : 'Issue demand letter'}
                    </button>
                  )}
                  {row.active_payment_plan_id ? (
                    <span className="rounded-full bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-900">Active payment plan</span>
                  ) : (
                    <button
                      className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-bold text-slate-700 disabled:opacity-50"
                      disabled={busy !== null}
                      onClick={() => {
                        setPlanFor(planFor === row.invoice_id ? null : row.invoice_id);
                        setPlanDraft({ total: row.outstanding, instalment: '', start: '', reason: '' });
                      }}
                    >
                      Set up payment plan
                    </button>
                  )}
                  {row.distress_escalation ? (
                    <span className="rounded-full bg-red-50 px-3 py-1.5 text-xs font-semibold text-red-900">
                      Tagged: {row.distress_escalation.escalation_type}
                    </span>
                  ) : (
                    <button
                      className="rounded-lg border border-red-300 px-3 py-2 text-xs font-bold text-red-800 disabled:opacity-50"
                      disabled={busy !== null}
                      onClick={() => {
                        setEscalationFor(escalationFor === row.invoice_id ? null : row.invoice_id);
                        setEscalationDraft({ type: 'distress', reason: '' });
                      }}
                    >
                      Tag auctioneer / distress
                    </button>
                  )}
                </div>
                {planFor === row.invoice_id && (
                  <form className="mt-4 grid gap-3 rounded-lg bg-slate-50 p-4 sm:grid-cols-2" onSubmit={(event) => void createPlan(event, row)}>
                    <label className="text-xs font-semibold text-slate-600">Plan total
                      <input className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" type="number" min="0.01" step="0.01" required value={planDraft.total} onChange={(event) => setPlanDraft({ ...planDraft, total: event.target.value })} />
                    </label>
                    <label className="text-xs font-semibold text-slate-600">Instalment amount
                      <input className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" type="number" min="0.01" step="0.01" required value={planDraft.instalment} onChange={(event) => setPlanDraft({ ...planDraft, instalment: event.target.value })} />
                    </label>
                    <label className="text-xs font-semibold text-slate-600">First due date
                      <input className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" type="date" required value={planDraft.start} onChange={(event) => setPlanDraft({ ...planDraft, start: event.target.value })} />
                    </label>
                    <label className="text-xs font-semibold text-slate-600">Reason
                      <input className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" maxLength={1000} required value={planDraft.reason} onChange={(event) => setPlanDraft({ ...planDraft, reason: event.target.value })} />
                    </label>
                    <div className="flex gap-2 sm:col-span-2">
                      <button className="rounded-lg bg-emerald-800 px-4 py-2 text-xs font-bold text-white disabled:opacity-50" disabled={busy !== null}>
                        {busy === `plan-${row.invoice_id}` ? 'Saving…' : 'Approve & create plan'}
                      </button>
                      <button type="button" className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-bold" onClick={() => setPlanFor(null)}>Cancel</button>
                    </div>
                  </form>
                )}
                {escalationFor === row.invoice_id && (
                  <form className="mt-4 grid gap-3 rounded-lg bg-red-50 p-4 sm:grid-cols-[180px_1fr_auto]" onSubmit={(event) => void tagEscalation(event, row)}>
                    <label className="text-xs font-semibold text-red-900">Escalation
                      <select className="mt-1 w-full rounded-lg border border-red-200 bg-white px-3 py-2 text-sm" value={escalationDraft.type} onChange={(event) => setEscalationDraft({ ...escalationDraft, type: event.target.value as EscalationDraft['type'] })}>
                        <option value="distress">Distress</option>
                        <option value="auctioneer">Auctioneer</option>
                      </select>
                    </label>
                    <label className="text-xs font-semibold text-red-900">Reason
                      <input className="mt-1 w-full rounded-lg border border-red-200 bg-white px-3 py-2 text-sm" maxLength={1000} required value={escalationDraft.reason} onChange={(event) => setEscalationDraft({ ...escalationDraft, reason: event.target.value })} />
                    </label>
                    <div className="flex items-end gap-2">
                      <button className="rounded-lg bg-red-800 px-3 py-2 text-xs font-bold text-white disabled:opacity-50" disabled={busy !== null}>{busy === `escalation-${row.invoice_id}` ? 'Saving…' : 'Record tag'}</button>
                      <button type="button" className="rounded-lg border border-red-300 px-3 py-2 text-xs font-bold text-red-900" onClick={() => setEscalationFor(null)}>Cancel</button>
                    </div>
                  </form>
                )}
              </article>
            ))}
          </div>
        )}
        <PortalPagination
          page={arrearsPagination.page}
          pageCount={arrearsPagination.pageCount}
          pageSize={arrearsPagination.pageSize}
          total={filteredArrears.length}
          onPageChange={arrearsPagination.setPage}
          onPageSizeChange={arrearsPagination.setPageSize}
        />
      </Panel>

      <Panel title="Vacancy & turnaround monitor" description="Vacancies open for at least 30 days are highlighted; booked and notice-given units remain visible.">
        <div className="mb-4 grid gap-3 sm:grid-cols-2">
          <label className="text-xs font-semibold text-slate-600">Property
            <select
              aria-label="Filter vacancy monitor by property"
              className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              value={vacancyPropertyId}
              onChange={(event) => setVacancyPropertyId(event.target.value)}
            >
              <option value="">All properties</option>
              {data.property_options.map((property) => <option key={property.id} value={property.id}>{property.name}</option>)}
            </select>
          </label>
          <label className="text-xs font-semibold text-slate-600">Status
            <select
              aria-label="Filter vacancy monitor by status"
              className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              value={vacancyStatus}
              onChange={(event) => setVacancyStatus(event.target.value)}
            >
              <option value="">All statuses</option>
              {vacancyStatuses.map((status) => <option key={status} value={status}>{status.replaceAll('_', ' ')}</option>)}
            </select>
          </label>
        </div>
        {data.vacancies.length === 0 ? (
          <EmptyState>No vacant, booked, or notice-given units in this branch.</EmptyState>
        ) : filteredVacancies.length === 0 ? (
          <EmptyState>No vacant units match these filters.</EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[44rem] text-left text-sm">
              <thead className="border-b text-xs uppercase text-slate-500">
                <tr><th className="py-2">Property / unit</th><th className="py-2">Status</th><th className="py-2">Vacant days</th><th className="py-2">Tenant / move-in</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {vacancyPagination.pageRecords.map((unit) => (
                  <tr key={unit.unit_id}>
                    <td className="py-3 font-semibold">{unit.property_name} · {unit.unit_code}</td>
                    <td className="py-3">{unit.status}</td>
                    <td className={`py-3 ${unit.prolonged_vacancy ? 'font-bold text-amber-800' : ''}`}>{unit.days_vacant ?? '—'}</td>
                    <td className="py-3">{unit.tenant_name || (unit.expected_move_in_date ? `Expected ${formatDate(unit.expected_move_in_date)}` : '—')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <PortalPagination
          page={vacancyPagination.page}
          pageCount={vacancyPagination.pageCount}
          pageSize={vacancyPagination.pageSize}
          total={filteredVacancies.length}
          onPageChange={vacancyPagination.setPage}
          onPageSizeChange={vacancyPagination.setPageSize}
        />
      </Panel>

      <Panel title="Maintenance & caretaker SLA tracker" description="Aging shows elapsed time, not a contractual SLA breach.">
        <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <MetricCard label="Open maintenance tickets" value={String(data.maintenance.length)} detail={`${agedTickets} open at least 7 days`} alert={agedTickets > 0} />
          <MetricCard label="Landlord quote bottlenecks" value={String(landlordApprovals)} detail="Tickets awaiting landlord approval" alert={landlordApprovals > 0} />
          <MetricCard label="Open inspections" value={String(inspectionCount)} detail={`${overdueInspections} past scheduled time`} alert={overdueInspections > 0} />
          <MetricCard label="Water meter readings" value={String(data.caretaker_sla.published_water_readings_this_month)} detail={`${data.caretaker_sla.draft_water_readings_this_month} drafts this month`} />
        </div>
        {data.maintenance.length === 0 ? (
          <EmptyState>No active maintenance tickets.</EmptyState>
        ) : (
          <div className="mb-6 overflow-x-auto">
            <table className="w-full min-w-[48rem] text-left text-sm">
              <thead className="border-b text-xs uppercase text-slate-500">
                <tr><th className="py-2">Ticket</th><th className="py-2">Property / unit</th><th className="py-2">Priority / status</th><th className="py-2">Assigned to</th><th className="py-2">Open days</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.maintenance.map((ticket) => (
                  <tr key={ticket.id}>
                    <td className="py-3 font-semibold">{ticket.title}</td>
                    <td className="py-3">{ticket.property_name}{ticket.unit_code ? ` · ${ticket.unit_code}` : ''}</td>
                    <td className="py-3">{ticket.priority} · {ticket.status}</td>
                    <td className="py-3">{ticket.assigned_to || 'Unassigned'}</td>
                    <td className={`py-3 ${ticket.aged_7_days ? 'font-bold text-amber-800' : ''}`}>{ticket.open_days}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data.caretaker_sla.open_inspections.length > 0 && (
          <div className="mb-6">
            <h3 className="mb-2 text-sm font-bold">Move-in / move-out inspections</h3>
            <div className="space-y-2">
              {data.caretaker_sla.open_inspections.map((inspection) => (
                <div key={inspection.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 p-3 text-sm">
                  <span className="font-semibold">{inspection.property_name}{inspection.unit_code ? ` · ${inspection.unit_code}` : ''} — {inspection.title}</span>
                  <span className={inspection.overdue ? 'font-bold text-amber-800' : 'text-slate-500'}>
                    {inspection.responsible_staff} · {inspection.status} · {inspection.pending_checklist_items} checklist items · {formatDateTime(inspection.scheduled_for)}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
        <div>
          <h3 className="mb-2 text-sm font-bold">Pending move-in handover checklist items</h3>
          {data.caretaker_sla.pending_move_in_checklists.length === 0 ? (
            <p className="text-sm text-slate-500">No pending caretaker move-in checklist items.</p>
          ) : (
            <ul className="space-y-2">
              {data.caretaker_sla.pending_move_in_checklists.map((item) => (
                <li key={item.id} className="rounded-lg bg-slate-50 p-3 text-sm">
                  <span className="font-semibold">{item.property_name} · {item.unit_code}</span> — {item.title}
                </li>
              ))}
            </ul>
          )}
        </div>
      </Panel>
    </>
  );
}

function csvCell(value: string | number | null | undefined) {
  const text = value === null || value === undefined ? '' : String(value);
  return `"${text.replaceAll('"', '""')}"`;
}

function downloadCsv(filename: string, headers: string[], rows: Array<Array<string | number | null | undefined>>) {
  const content = [headers, ...rows].map((row) => row.map(csvCell).join(',')).join('\r\n');
  const blob = new Blob([`\uFEFF${content}`], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}

function CsvExportButton({
  filename,
  headers,
  rows,
  children = 'Export CSV',
}: {
  filename: string;
  headers: string[];
  rows: Array<Array<string | number | null | undefined>>;
  children?: string;
}) {
  return (
    <button
      type="button"
      onClick={() => downloadCsv(filename, headers, rows)}
      className="inline-flex items-center gap-2 rounded-lg border border-slate-300 px-3 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50"
    >
      <Download size={14} /> {children}
    </button>
  );
}

function Reports({ data, onRangeSubmit }: { data: ReportsPayload; onRangeSubmit: (from: string, to: string) => void }) {
  const [from, setFrom] = useState(data.from);
  const [to, setTo] = useState(data.to);
  const [vacancyPropertyId, setVacancyPropertyId] = useState('');
  useEffect(() => {
    setFrom(data.from);
    setTo(data.to);
  }, [data.from, data.to]);

  const filteredVacancyUnits = useMemo(
    () => data.vacancy.units.filter((unit) => !vacancyPropertyId || String(unit.property_id) === vacancyPropertyId),
    [data.vacancy.units, vacancyPropertyId],
  );
  const vacancyPagination = usePortalPagination(filteredVacancyUnits);
  const filePrefix = `branch-${data.branch_name.toLowerCase().replace(/[^a-z0-9]+/g, '-')}-${data.from}-to-${data.to}`;

  useEffect(() => {
    setVacancyPropertyId('');
  }, [data.branch_id]);

  return (
    <>
      <Panel title="Branch reports" description="Choose a reporting period, then export the displayed branch-scoped reports.">
        <form className="flex flex-wrap items-end gap-3 print:hidden" onSubmit={(event) => { event.preventDefault(); onRangeSubmit(from, to); }}>
          <label className="text-xs font-semibold text-slate-600">From
            <input className="mt-1 block rounded-lg border border-slate-300 px-3 py-2 text-sm" type="date" required value={from} onChange={(event) => setFrom(event.target.value)} />
          </label>
          <label className="text-xs font-semibold text-slate-600">To
            <input className="mt-1 block rounded-lg border border-slate-300 px-3 py-2 text-sm" type="date" required value={to} onChange={(event) => setTo(event.target.value)} />
          </label>
          <button className="rounded-lg bg-emerald-800 px-4 py-2 text-sm font-bold text-white">Run reports</button>
          <button type="button" onClick={() => window.print()} className="inline-flex items-center gap-2 rounded-lg border border-slate-300 px-4 py-2 text-sm font-bold text-slate-700">
            <Printer size={15} /> Print / Save PDF
          </button>
        </form>
        <p className="mt-3 text-xs text-slate-500">Each CSV download is a single, consistently headed data table. Use Print / Save PDF for a formatted copy of the full report.</p>
      </Panel>

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Daily cash collected by user" description={`Recorded cash receipts · ${data.from} to ${data.to}`}>
          <div className="mb-3">
            <CsvExportButton
              filename={`${filePrefix}-daily-cash.csv`}
              headers={['Date', 'Collector', 'Receipt count', 'Amount (KES)']}
              rows={data.daily_cash.entries.map((entry) => [entry.day, entry.user_name, entry.count, entry.amount])}
            />
          </div>
          <p className="mb-3 text-xl font-bold">{formatAmount(data.daily_cash.total)}</p>
          {data.daily_cash.entries.length === 0 ? (
            <EmptyState>No cash receipts are recorded in this period.</EmptyState>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[28rem] text-left text-sm">
                <thead className="border-b text-xs uppercase text-slate-500"><tr><th className="py-2">Date</th><th className="py-2">Collector</th><th className="py-2">Receipts</th><th className="py-2 text-right">Amount</th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {data.daily_cash.entries.map((entry, index) => (
                    <tr key={`${entry.day}-${entry.user_id ?? 'none'}-${index}`}>
                      <td className="py-2">{formatDate(entry.day)}</td><td className="py-2">{entry.user_name}</td><td className="py-2">{entry.count}</td><td className="py-2 text-right">{formatAmount(entry.amount)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {!data.daily_cash.deposit_matching_available && (
            <p className="mt-3 rounded-lg bg-amber-50 p-3 text-xs text-amber-900">
              Deposit matching is not recorded in the current cash receipt model. These totals do not independently reconcile physical cash to bank deposits.
            </p>
          )}
        </Panel>

        <Panel title="Collections vs expected rent" description="Collections are grouped by the staff user attached to each payment; unassigned digital collections remain visible as unassigned.">
          <div className="mb-3 flex flex-wrap gap-2">
            <CsvExportButton
              filename={`${filePrefix}-collections-by-property.csv`}
              headers={['Property', 'Expected rent (KES)', 'Collected (KES)', 'Outstanding (KES)']}
              rows={data.collections.properties.map((property) => [
                property.property_name,
                property.expected,
                property.collected,
                property.outstanding,
              ])}
              >
              Export property totals
            </CsvExportButton>
            <CsvExportButton
              filename={`${filePrefix}-collections-by-collector.csv`}
              headers={['Property', 'Collector', 'Payment count', 'Collected (KES)']}
              rows={data.collections.properties.flatMap((property) => (
                property.collectors.length
                  ? property.collectors.map((collector) => [property.property_name, collector.user_name, collector.count, collector.amount])
                  : [[property.property_name, 'Unassigned', 0, '0.00']]
              ))}
            >
              Export collector detail
            </CsvExportButton>
          </div>
          <div className="mb-3 flex flex-wrap gap-4 text-sm">
            <span>Expected: <strong>{formatAmount(data.collections.expected)}</strong></span>
            <span>Collected: <strong>{formatAmount(data.collections.collected)}</strong></span>
          </div>
          {data.collections.properties.length === 0 ? (
            <EmptyState>No issued rent invoices were found for this period.</EmptyState>
          ) : (
            <div className="space-y-3">
              {data.collections.properties.map((property) => (
                <details key={property.property_id} className="rounded-lg border border-slate-200 p-3">
                  <summary className="cursor-pointer text-sm font-bold">{property.property_name} · {formatAmount(property.collected)} / {formatAmount(property.expected)}</summary>
                  <p className="mt-2 text-xs text-slate-500">Outstanding: {formatAmount(property.outstanding)}</p>
                  <ul className="mt-2 space-y-1 text-sm">
                    {(property.collectors.length ? property.collectors : [{ user_id: null, user_name: 'Unassigned', amount: '0', count: 0 }]).map((collector, index) => (
                      <li key={`${collector.user_id ?? 'unassigned'}-${index}`} className="flex justify-between gap-3">
                        <span>{collector.user_name} ({collector.count})</span><strong>{formatAmount(collector.amount)}</strong>
                      </li>
                    ))}
                  </ul>
                </details>
              ))}
            </div>
          )}
        </Panel>

        <Panel title="Vacancy & days-vacant analysis">
          <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
            <label className="text-xs font-semibold text-slate-600">Property
              <select
                aria-label="Filter vacancy analysis by property"
                className="mt-1 block min-w-48 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                value={vacancyPropertyId}
                onChange={(event) => setVacancyPropertyId(event.target.value)}
              >
                <option value="">All properties</option>
                {data.property_options.map((property) => (
                  <option key={property.id} value={property.id}>{property.name}</option>
                ))}
              </select>
            </label>
            <CsvExportButton
              filename={`${filePrefix}-vacancy-analysis${vacancyPropertyId ? `-property-${vacancyPropertyId}` : ''}.csv`}
              headers={['Property', 'Unit', 'Status', 'Vacant since', 'Days vacant']}
              rows={filteredVacancyUnits.map((unit) => [
                unit.property_name,
                unit.unit_code,
                unit.status,
                unit.vacant_since,
                unit.days_vacant,
              ])}
            />
          </div>
          <div className="mb-3 flex gap-5 text-sm">
            <span>Vacant units: <strong>{filteredVacancyUnits.length}</strong></span>
            <span>Average vacant days: <strong>{filteredVacancyUnits.length
              ? (filteredVacancyUnits.reduce((total, unit) => total + (unit.days_vacant ?? 0), 0) / filteredVacancyUnits.length).toFixed(1)
              : '0'}</strong></span>
          </div>
          {filteredVacancyUnits.length === 0 ? (
            <EmptyState>No vacant units in this branch.</EmptyState>
          ) : (
            <ul className="space-y-2">
              {vacancyPagination.pageRecords.map((unit) => (
                <li key={unit.unit_id} className="flex flex-wrap justify-between gap-2 rounded-lg bg-slate-50 p-3 text-sm">
                  <span className="font-semibold">{unit.property_name} · {unit.unit_code}</span>
                  <span className={unit.prolonged_vacancy ? 'font-bold text-amber-800' : 'text-slate-600'}>
                    Vacant {unit.days_vacant} days · since {formatDate(unit.vacant_since)}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <PortalPagination
            page={vacancyPagination.page}
            pageCount={vacancyPagination.pageCount}
            pageSize={vacancyPagination.pageSize}
            total={filteredVacancyUnits.length}
            onPageChange={vacancyPagination.setPage}
            onPageSizeChange={vacancyPagination.setPageSize}
          />
        </Panel>

        <Panel title="Lead-to-lease & tenancy movement" description={`Lead cohort created ${data.from} to ${data.to}`}>
          <div className="mb-3">
            <CsvExportButton
              filename={`${filePrefix}-leasing-summary.csv`}
              headers={['Leads', 'Converted leads', 'Conversion percent', 'Move-ins', 'Move-outs']}
              rows={[[data.leasing.leads, data.leasing.converted_leads, data.leasing.conversion_percent, data.leasing.move_ins, data.leasing.move_outs]]}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <MetricCard label="Leads" value={String(data.leasing.leads)} detail={`${data.leasing.converted_leads} converted`} />
            <MetricCard label="Lead conversion" value={`${data.leasing.conversion_percent}%`} detail="Converted leads / leads created in range" />
            <MetricCard label="Move-ins" value={String(data.leasing.move_ins)} detail="Scheduled or active settlements in date range" />
            <MetricCard label="Move-outs" value={String(data.leasing.move_outs)} detail="Move-out settlements by actual move-out date" />
          </div>
        </Panel>
      </div>
    </>
  );
}

export default function ManagerPortal({ section }: { section: Section }) {
  const [branchId, setBranchId] = useState('');
  const [initialized, setInitialized] = useState(false);
  const [data, setData] = useState<Payload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshToken, setRefreshToken] = useState(0);
  const [reportRange, setReportRange] = useState<{ from: string; to: string } | null>(null);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setBranchId(params.get('branch_id') || '');
    setInitialized(true);
  }, []);

  const loadData = useCallback(async () => {
    if (!initialized) return;
    setLoading(true);
    setError(null);
    const apiSection = section === 'approvals' ? 'dashboard' : section;
    const params = new URLSearchParams();
    if (branchId) params.set('branch_id', branchId);
    if (section === 'reports' && reportRange) {
      params.set('from', reportRange.from);
      params.set('to', reportRange.to);
    }
    try {
      const query = params.toString();
      const result = await requestJson<Payload>(`/api/manager/${apiSection}${query ? `?${query}` : ''}`);
      setData(result);
      if (!branchId) setBranchId(String(result.branch_id));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Unable to load Manager portal data.');
    } finally {
      setLoading(false);
    }
  }, [branchId, initialized, refreshToken, reportRange, section]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  function changeBranch(nextBranchId: string) {
    const params = new URLSearchParams(window.location.search);
    if (nextBranchId) params.set('branch_id', nextBranchId);
    else params.delete('branch_id');
    const query = params.toString();
    window.history.replaceState(null, '', `${window.location.pathname}${query ? `?${query}` : ''}`);
    setBranchId(nextBranchId);
  }

  const baseData = data as BasePayload | null;
  const managerName = baseData?.manager_name ?? '';
  const branches = baseData?.branches ?? [];

  return (
    <ManagerPortalShell
      section={section}
      branchId={branchId || String(baseData?.branch_id ?? '')}
      branches={branches}
      managerName={managerName}
      onBranchChange={changeBranch}
    >
      {loading && !data && (
        <div className="flex items-center gap-2 rounded-xl bg-white p-5 text-sm text-slate-600">
          <LoaderCircle className="animate-spin" size={17} /> Loading branch data…
        </div>
      )}
      {error && (
        <div className="flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800" role="alert">
          <AlertCircle size={18} className="mt-0.5 shrink-0" />
          <div className="flex-1">{error}</div>
          <button className="inline-flex items-center gap-1 font-bold" onClick={() => setRefreshToken((value) => value + 1)}>
            <RefreshCw size={14} /> Retry
          </button>
        </div>
      )}
      {loading && data && <p className="text-xs text-slate-500">Refreshing branch data…</p>}
      {section === 'dashboard' && data && 'metrics' in data && <Dashboard data={data} />}
      {section === 'operations' && data && 'arrears' in data && (
        <Operations data={data} branchId={branchId || String(data.branch_id)} onRefresh={() => setRefreshToken((value) => value + 1)} />
      )}
      {section === 'reports' && data && 'daily_cash' in data && (
        <Reports
          data={data}
          onRangeSubmit={(from, to) => {
            setReportRange({ from, to });
          }}
        />
      )}
      {section === 'approvals' && data && (
        <div className="space-y-4">
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
            <ShieldCheck className="mr-2 inline" size={17} />
            Review remittances, move-out refunds, waivers, agreement terms, and blacklist requests in this unified approval queue.
          </div>
          <ManagerApprovalDesk branchId={branchId || String(data.branch_id)} />
        </div>
      )}
    </ManagerPortalShell>
  );
}
