'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { createContext, useContext, useEffect, useMemo, useState } from 'react';
import {
  Activity,
  Building2,
  CalendarDays,
  CalendarRange,
  ClipboardCheck,
  FileText,
  LayoutDashboard,
  LockKeyhole,
  Map,
  Receipt,
  Users,
  UserPlus,
  UserRoundCog,
  Upload,
  Wrench,
  WalletCards,
} from 'lucide-react';
import type { DjangoUser } from '../../lib/django-auth';
import {
  getDjangoWorkspaceOptions,
  isPropertyOfficerRole,
} from '../../lib/django-routing';
import SignOutButton from '../auth/SignOutButton';
import { ResponsivePortalSidebar } from '../ui/ResponsivePortalSidebar';
import { PortalSectionBanner } from './PortalUI';

type Agency = NonNullable<DjangoUser['agencies']>[number];

type PortalContextValue = {
  user: DjangoUser | null;
  agency: Agency | null;
  branchIds: Set<number>;
  branchTownKeys: Set<string>;
};

const PortalContext = createContext<PortalContextValue | null>(null);

export function usePropertyOfficerPortal() {
  const context = useContext(PortalContext);
  if (!context) throw new Error('Property Officer portal context is unavailable.');
  return context;
}

const NAV_GROUPS = [
  {
    label: 'Portfolio',
    items: [
      { href: '/property-officer/dashboard', label: 'Overview', icon: LayoutDashboard },
      { href: '/property-officer/properties', label: 'Properties', icon: Building2 },
      { href: '/property-officer/units', label: 'Units & vacancies', icon: Map },
    ],
  },
  {
    label: 'People',
    items: [
      { href: '/property-officer/tenants', label: 'Tenants & onboarding', icon: Users },
      { href: '/property-officer/landlords', label: 'Landlords & onboarding', icon: UserPlus },
      { href: '/property-officer/caretakers', label: 'Caretakers & onboarding', icon: UserRoundCog },
    ],
  },
  {
    label: 'Operations',
    items: [
      { href: '/property-officer/handovers', label: 'Move-in handovers', icon: ClipboardCheck },
      { href: '/property-officer/leases', label: 'Leases', icon: FileText },
      { href: '/property-officer/viewings', label: 'Leads & viewings', icon: CalendarDays },
      { href: '/property-officer/maintenance', label: 'Maintenance', icon: Wrench },
      { href: '/property-officer/billing', label: 'Billing wizard', icon: Receipt },
    ],
  },
  {
    label: 'Records',
    items: [
      { href: '/property-officer/imports', label: 'Legacy data import', icon: Upload },
      { href: '/property-officer/ledger', label: 'Migration ledger', icon: WalletCards },
      { href: '/property-officer/monthly-ledger', label: 'Monthly property ledger', icon: CalendarRange },
      { href: '/property-officer/move-in-ledger', label: 'Move-in ledger', icon: CalendarRange },
      { href: '/property-officer/move-out-ledger', label: 'Move-out ledger', icon: WalletCards },
    ],
  },
];
const NAV_ITEMS = NAV_GROUPS.flatMap((group) => group.items);

const SECTION_GUIDANCE: Record<string, { eyebrow: string; title: string; description: string }> = {
  properties: {
    eyebrow: 'Portfolio · Property management',
    title: 'Property portfolio.',
    description: 'Register and maintain property profiles, ownership details, unit types, rents, and move-in settings for your assigned branches.',
  },
  units: {
    eyebrow: 'Portfolio · Unit management',
    title: 'Units & vacancies.',
    description: 'Review unit occupancy and availability by property, type, bedroom count, tenant, and operational status.',
  },
  tenants: {
    eyebrow: 'People · Tenant management',
    title: 'Tenant onboarding.',
    description: 'Create a tenancy with verified tenant details, a reviewed move-in balance, recorded payment, and clearly identified supporting documents.',
  },
  landlords: {
    eyebrow: 'People · Landlord management',
    title: 'Landlords & onboarding.',
    description: 'Link landlord accounts to the right branch and property, monitor activation status, and resend access instructions when needed.',
  },
  caretakers: {
    eyebrow: 'People · Property coverage',
    title: 'Caretaker assignments.',
    description: 'Assign caretakers to properties, review invitations and access status, and keep each property’s operational coverage current.',
  },
  handovers: {
    eyebrow: 'Operations · Tenant transitions',
    title: 'Move-in handover reviews.',
    description: 'Check submitted inventory, room conditions, keys, meter readings, and photo evidence before confirming a move-in handover.',
  },
  leases: {
    eyebrow: 'Operations · Lease records',
    title: 'Tenancy register.',
    description: 'Find current and past tenancies by tenant, property, unit, and status, with key dates visible in one register.',
  },
  viewings: {
    eyebrow: 'Operations · Prospective tenants',
    title: 'Leads & property viewings.',
    description: 'Track prospective tenants through inquiry stages, branch interest, budgets, and scheduled viewing appointments.',
  },
  maintenance: {
    eyebrow: 'Operations · Repairs',
    title: 'Maintenance & repairs.',
    description: 'Triage repair requests by property, category, priority, and status, then follow their progress through to resolution.',
  },
  imports: {
    eyebrow: 'Records · Data migration',
    title: 'Import legacy records.',
    description: 'Validate unit and tenancy spreadsheets before committing records, and review row-level errors, skipped records, and activation outcomes.',
  },
  ledger: {
    eyebrow: 'Records · Opening balances',
    title: 'Migration ledger.',
    description: 'Track imported opening arrears, payments, account credits, and outstanding balances by property and settlement status.',
  },
  'monthly-ledger': {
    eyebrow: 'Records · Monthly accounts',
    title: 'Monthly property ledger.',
    description: 'Review monthly invoices only, with prior balances, payments, waivers, and remaining balances across properties.',
  },
  'move-in-ledger': {
    eyebrow: 'Records · Tenant move-ins',
    title: 'Move-in ledger.',
    description: 'Separate each move-in month’s rent and fixed utilities from security and utility deposits, payments, and outstanding balances.',
  },
  'move-out-ledger': {
    eyebrow: 'Records · Tenant refunds',
    title: 'Move-out refund ledger.',
    description: 'Track refund invoices issued after settlement approval and actual payouts recorded for each move-out.',
  },
};

function townKey(branch: { name: string; town: string }) {
  return (branch.town || branch.name.replace(/\s+(branch|office)$/i, '')).trim().toLowerCase();
}

export function PropertyOfficerPortalShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [user, setUser] = useState<DjangoUser | null>(null);
  const [selectedAgencyId, setSelectedAgencyId] = useState<number | null>(null);
  const [selectedBranchId, setSelectedBranchId] = useState<number | 'all'>('all');
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    void fetch('/api/auth/me', { cache: 'no-store' })
      .then(async (response) => {
        const payload = await response.json();
        if (!response.ok || !payload.user) throw new Error(payload.detail || 'Unable to load your account.');
        if (!active) return;
        const currentUser = payload.user as DjangoUser;
        setUser(currentUser);
        const agencies = (currentUser.agencies ?? []).filter((agency) =>
          agency.roles.some(isPropertyOfficerRole),
        );
        setSelectedAgencyId(agencies[0]?.id ?? null);
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : 'Unable to load your account.');
      });
    return () => {
      active = false;
    };
  }, []);

  const agencies = (user?.agencies ?? []).filter((item) =>
    item.roles.some(isPropertyOfficerRole),
  );
  const agency = agencies.find((item) => item.id === selectedAgencyId) ?? null;
  const branches = agency?.branches ?? [];
  const branchIds = useMemo(
    () => new Set(branches.filter((branch) => selectedBranchId === 'all' || branch.id === selectedBranchId).map((branch) => branch.id)),
    [branches, selectedBranchId],
  );
  const branchTownKeys = useMemo(
    () => new Set(branches.filter((branch) => branchIds.has(branch.id)).map(townKey)),
    [branches, branchIds],
  );
  const canSwitchWorkspaces = getDjangoWorkspaceOptions(user?.roles ?? []).length > 1;
  const sectionName = pathname.split('/').filter(Boolean).at(-1) || 'dashboard';
  const sectionGuidance = SECTION_GUIDANCE[sectionName];

  function changeAgency(agencyId: number) {
    setSelectedAgencyId(agencyId);
    setSelectedBranchId('all');
  }

  return (
    <PortalContext.Provider value={{ user, agency, branchIds, branchTownKeys }}>
      <div className="property-officer-portal flex h-dvh flex-col overflow-hidden bg-[#f5f6f4] text-[#172820]">
        <header className="shrink-0 z-30 flex min-h-[76px] flex-wrap items-center justify-between gap-3 border-b border-[#e6e9e5] bg-white/95 px-4 py-3 shadow-[0_3px_16px_rgba(20,40,31,0.04)] backdrop-blur sm:px-6 lg:px-8">
          <div className="flex min-w-0 items-center gap-4">
            <Link href="/property-officer/dashboard" className="flex shrink-0 items-center gap-3">
              <span className="grid h-11 w-11 place-items-center rounded-2xl bg-[#163a2e] text-[#c5f06e] shadow-[0_5px_14px_rgba(22,58,46,0.18)]">
                <Building2 size={21} strokeWidth={1.8} />
              </span>
              <span>
                <span className="block text-[10px] font-bold uppercase tracking-[0.2em] text-[#698074]">Legacy Real Estate</span>
                <span className="block truncate text-sm font-bold text-[#18372b]">{user?.name || 'Property operations'}</span>
              </span>
            </Link>
            <span className="hidden h-8 w-px bg-slate-200 lg:block" />
            <span className="hidden items-center gap-2 rounded-full bg-[#f3f6f2] px-3 py-1.5 text-xs font-semibold text-[#466253] lg:inline-flex">
              <Activity size={14} className="text-[#668d56]" />
              Agency operations
            </span>
          </div>
          <div className="flex flex-wrap items-center justify-end gap-2">
            {agencies.length > 1 && (
              <select
                aria-label="Agency"
                value={agency?.id ?? ''}
                onChange={(event) => changeAgency(Number(event.target.value))}
                className="max-w-[44vw] rounded-xl border border-[#dfe5df] bg-white px-2 py-2.5 text-xs font-semibold text-[#294536] outline-none transition focus:border-[#89a66b] focus:ring-4 focus:ring-[#eaf1e4] sm:max-w-52 sm:px-3"
              >
                {agencies.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </select>
            )}
            {branches.length > 1 && (
              <select
                aria-label="Branch"
                value={selectedBranchId}
                onChange={(event) => setSelectedBranchId(event.target.value === 'all' ? 'all' : Number(event.target.value))}
                className="max-w-[44vw] rounded-xl border border-[#dfe5df] bg-white px-2 py-2.5 text-xs font-semibold text-[#294536] outline-none transition focus:border-[#89a66b] focus:ring-4 focus:ring-[#eaf1e4] sm:max-w-56 sm:px-3"
              >
                <option value="all">All assigned branches</option>
                {branches.map((branch) => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
              </select>
            )}
            {branches.length === 1 && (
              <span className="rounded-xl border border-[#dfe5df] bg-[#f8faf7] px-3 py-2.5 text-xs font-semibold text-[#45604f]">{branches[0].name}</span>
            )}
            {canSwitchWorkspaces && (
              <Link
                href="/workspace"
                className="rounded-xl border border-[#dfe5df] bg-white px-3 py-2.5 text-xs font-semibold text-[#385343] hover:bg-[#f5f8f3]"
              >
                Switch workspace
              </Link>
            )}
            <SignOutButton />
          </div>
        </header>
        <div className="flex min-h-0 flex-1 flex-col overflow-hidden md:flex-row">
          <ResponsivePortalSidebar
            label="Property Officer navigation"
            desktopWidthClass="md:w-[260px]"
            className="border-r border-[#e6e9e5] bg-white px-4 py-7"
          >
            <div className="mb-5 px-3 shrink-0">
              <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-[#91a095]">Workspace</p>
              <p className="mt-1 truncate text-xs text-[#8a978e]">{agency?.name || 'Property operations'}</p>
            </div>
            <nav className="flex-1 space-y-5 overflow-y-auto">
              {NAV_GROUPS.map(({ label: groupLabel, items }) => (
                <div key={groupLabel}>
                  <p className="px-3 pb-2 text-[9px] font-bold uppercase tracking-[0.18em] text-[#a0aaa2]">{groupLabel}</p>
                  <div className="space-y-1">
                    {items.map(({ href, label, icon: Icon }) => {
                      const active = pathname === href;
                      return (
                        <Link key={href} href={href} aria-current={active ? 'page' : undefined}
                          className={`group flex items-center gap-3 rounded-xl border px-3 py-2.5 text-[12px] transition ${active ? 'border-[#e1ebd8] bg-[#f1f6ed] font-bold text-[#234630] shadow-[0_2px_8px_rgba(30,60,40,0.04)]' : 'border-transparent font-medium text-[#68776d] hover:bg-[#f7f9f6] hover:text-[#234630]'}`}>
                          <Icon size={16} strokeWidth={active ? 2.2 : 1.8} className={active ? 'text-[#668a4c]' : 'text-[#91a095] transition group-hover:text-[#668a4c]'} />
                          <span className="flex-1">{label}</span>
                          {active && <span className="h-1.5 w-1.5 rounded-full bg-[#83a95d]" />}
                        </Link>
                      );
                    })}
                  </div>
                </div>
              ))}
            </nav>
            <div className="mt-auto shrink-0 pt-4">
              <div className="rounded-2xl border border-[#e7ece5] bg-[#f8faf7] p-4">
                <span className="grid h-8 w-8 place-items-center rounded-xl bg-white text-[#638256] shadow-sm"><LockKeyhole size={15} /></span>
                <p className="mt-3 text-xs font-bold text-[#314b39]">Branch-scoped access</p>
                <p className="mt-1 text-[11px] leading-relaxed text-[#839087]">Operational records reflect your assigned agency and branches.</p>
              </div>
            </div>
          </ResponsivePortalSidebar>
          <div className="min-h-0 min-w-0 flex-1 overflow-y-auto">
            {error ? (
              <div role="alert" className="m-6 rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</div>
            ) : (
              <>
                {sectionGuidance && (
                  <div className="px-4 sm:px-6 lg:px-8">
                    <PortalSectionBanner
                      eyebrow={`${agency?.name || 'Property operations'} · ${sectionGuidance.eyebrow}`}
                      title={sectionGuidance.title}
                      description={sectionGuidance.description}
                    />
                  </div>
                )}
                {children}
              </>
            )}
          </div>
        </div>
      </div>
    </PortalContext.Provider>
  );
}
