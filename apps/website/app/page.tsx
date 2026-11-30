import Link from 'next/link';
import {
  ArrowRight,
  BadgeCheck,
  Building2,
  Check,
  ChevronRight,
  CircleDollarSign,
  ClipboardList,
  House,
  KeyRound,
  MapPin,
  ShieldCheck,
  Sparkles,
  Users,
  Wrench,
} from 'lucide-react';
import HeroCarousel from '../components/landing/HeroCarousel';
import ListingSearch from '../components/landing/ListingSearch';
import SessionActions from '../components/landing/SessionActions';
import { AgencyBrand, AgencyMark } from '../components/brand/AgencyBrand';

const capabilities = [
  {
    icon: Building2,
    title: 'A portfolio you can understand',
    description:
      'Keep branch, property, unit and occupancy records connected, with access shaped around each team’s responsibilities.',
    label: 'PORTFOLIO & BRANCHES',
  },
  {
    icon: CircleDollarSign,
    title: 'Rental finances with a clear trail',
    description:
      'Follow billing, collections, deposits, expenses and remittances through workflows built for review and accountability.',
    label: 'FINANCE & CONTROLS',
  },
  {
    icon: ClipboardList,
    title: 'Operations that keep moving',
    description:
      'Coordinate viewings, tenant onboarding, approvals, inspections and maintenance without losing sight of the next step.',
    label: 'LEASING & OPERATIONS',
  },
  {
    icon: ShieldCheck,
    title: 'Service that stays connected',
    description:
      'Give owners, residents and property teams a role-aware place to find updates, records and the work that concerns them.',
    label: 'PEOPLE & SERVICE',
  },
];

const workspaces = [
  {
    name: 'Agency directors',
    eyebrow: 'AGENCY OVERSIGHT',
    description:
      'Oversee branches, properties, teams and agency performance from one central view.',
    icon: Building2,
    features: ['Branch management', 'Staff access', 'Portfolio visibility'],
    accent: 'lime',
  },
  {
    name: 'Property officers',
    eyebrow: 'PROPERTY OPERATIONS',
    description:
      'Manage property records, available units, viewings, tenant onboarding and day-to-day leasing work.',
    icon: ClipboardList,
    features: ['Leasing journey', 'Tenant records', 'Property workflows'],
    accent: 'blue',
  },
  {
    name: 'Branch managers',
    eyebrow: 'BRANCH LEADERSHIP',
    description:
      'Review branch activity, follow vacancy and arrears, and keep operational approvals moving.',
    icon: Users,
    features: ['Operations & arrears', 'Approvals', 'Branch reporting'],
    accent: 'amber',
  },
  {
    name: 'Finance teams',
    eyebrow: 'FINANCE & CONTROLS',
    description:
      'Work across collections, reconciliation, deposits, expenses, remittances and financial reports.',
    icon: CircleDollarSign,
    features: ['Rental ledgers', 'Remittances', 'Tax-ready exports'],
    accent: 'violet',
  },
  {
    name: 'Property owners',
    eyebrow: 'OWNER WORKSPACE',
    description:
      'See your portfolio, occupancy, statements, expenses and property activity in one clear view.',
    icon: KeyRound,
    features: ['Portfolio overview', 'Financial statements', 'Property activity'],
    accent: 'lime',
  },
  {
    name: 'Caretakers',
    eyebrow: 'ON-SITE TEAM',
    description:
      'Access assigned properties, inspections, maintenance tasks and essential on-site workflows.',
    icon: Wrench,
    features: ['Assigned properties', 'Inspections', 'Maintenance updates'],
    accent: 'blue',
  },
  {
    name: 'Residents',
    eyebrow: 'RESIDENT WORKSPACE',
    description:
      'Keep rental account details close at hand, from invoices and payments to maintenance requests.',
    icon: House,
    features: ['Bills & payments', 'Home details', 'Service requests'],
    accent: 'amber',
  },
];

function ProductPreview() {
  const portfolioSignals = [
    { label: 'Properties', detail: 'Branch-aware records', color: 'bg-emerald-500' },
    { label: 'Occupancy', detail: 'Unit-level visibility', color: 'bg-blue-500' },
    { label: 'Collections', detail: 'Track by period', color: 'bg-amber-400' },
  ];

  return (
    <div className="relative mx-auto w-full max-w-[600px]">
      <div className="absolute -inset-8 rounded-[3rem] bg-emerald-300/20 blur-3xl" />
      <div className="relative rotate-[1deg] rounded-[1.8rem] border border-white/80 bg-white/70 p-2.5 shadow-[0_35px_90px_rgba(22,51,39,0.18)] backdrop-blur-xl transition duration-500 hover:rotate-0 sm:p-4">
        <div className="overflow-hidden rounded-[1.25rem] border border-slate-200/90 bg-[#f8faf8]">
          <div className="flex items-center justify-between border-b border-slate-200/80 bg-white px-4 py-3.5 sm:px-5">
            <div className="flex items-center gap-3">
              <span className="grid size-9 place-items-center rounded-xl bg-[#173b2d] text-[#d7f06a]">
                <Building2 size={17} />
              </span>
              <div>
                <p className="text-xs font-bold text-slate-900">Portfolio overview</p>
                <p className="mt-0.5 text-[10px] text-slate-500">A connected agency workspace</p>
              </div>
            </div>
            <span className="rounded-full border border-emerald-100 bg-emerald-50 px-3 py-1.5 text-[9px] font-bold uppercase tracking-[0.12em] text-emerald-900">
              Product preview
            </span>
          </div>

          <div className="p-4 sm:p-5">
            <div className="flex items-end justify-between gap-3">
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-emerald-800">Property operations</p>
                <p className="mt-1 text-lg font-semibold tracking-tight text-slate-950 sm:text-xl">Your work, in context.</p>
              </div>
              <span className="mb-1 inline-flex items-center gap-1.5 text-[10px] font-medium text-slate-500">
                <MapPin size={12} /> One agency, many branches
              </span>
            </div>

            <div className="mt-5 grid grid-cols-3 gap-2.5">
              {portfolioSignals.map((signal) => (
                <div key={signal.label} className="rounded-xl border border-slate-200 bg-white p-3">
                  <p className="text-[9px] font-medium text-slate-500">{signal.label}</p>
                  <div className="mt-2 flex items-center gap-2">
                    <span className={`size-2 rounded-full ${signal.color}`} />
                    <p className="text-[9px] font-semibold text-slate-800 sm:text-[10px]">{signal.detail}</p>
                  </div>
                </div>
              ))}
            </div>

            <div className="mt-3 grid gap-3 sm:grid-cols-[1.25fr_0.75fr]">
              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <div className="flex items-center justify-between">
                  <p className="text-[10px] font-semibold text-slate-800">A joined-up view</p>
                  <span className="text-[9px] text-slate-400">Illustrative</span>
                </div>
                <div className="mt-5 flex h-24 items-end gap-2 border-b border-slate-100 px-1">
                  {[34, 52, 39, 68, 51, 84, 63, 94, 70, 81, 58, 88].map((height, index) => (
                    <span
                      key={`${height}-${index}`}
                      className={`flex-1 rounded-t-sm transition-colors ${index > 8 ? 'bg-emerald-700' : 'bg-emerald-200'}`}
                      style={{ height: `${height}%` }}
                    />
                  ))}
                </div>
                <div className="mt-2 flex justify-between text-[8px] text-slate-400">
                  <span>Records</span><span>Finance</span><span>Operations</span>
                </div>
              </div>
              <div className="rounded-xl bg-[#173b2d] p-4 text-white">
                <div className="flex size-9 items-center justify-center rounded-xl bg-white/10 text-[#d7f06a]">
                  <ShieldCheck size={17} />
                </div>
                <p className="mt-5 text-[10px] font-semibold">Access shaped by role</p>
                <p className="mt-1.5 text-[9px] leading-4 text-emerald-50/70">
                  Useful information for the right people, in the right workspace.
                </p>
                <div className="mt-4 flex items-center gap-1.5 text-[9px] font-semibold text-[#d7f06a]">
                  <BadgeCheck size={12} /> Clarity by design
                </div>
              </div>
            </div>

            <div className="mt-3 flex items-center gap-3 rounded-xl border border-slate-200 bg-white px-3.5 py-3">
              <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-amber-50 text-amber-700">
                <ClipboardList size={15} />
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-[10px] font-semibold text-slate-800">From records to service</p>
                <p className="mt-0.5 truncate text-[9px] text-slate-500">Keep property, finance and resident workflows in view.</p>
              </div>
              <ChevronRight size={15} className="text-slate-400" />
            </div>
            <p className="mt-3 text-center text-[9px] text-slate-400">
              Illustrative product view — no live portfolio data shown.
            </p>
          </div>
        </div>
      </div>
      <div className="landing-preview-float absolute -bottom-5 -left-3 hidden items-center gap-2.5 rounded-2xl border border-white/70 bg-white px-4 py-3 text-xs font-semibold text-slate-800 shadow-xl sm:flex">
        <span className="grid size-8 place-items-center rounded-xl bg-[#eff4df] text-emerald-900"><Sparkles size={15} /></span>
        Property management, with purpose
      </div>
    </div>
  );
}

export default function LandingPage() {
  return (
    <main className="landing-page min-h-screen overflow-hidden bg-[#f7f6f1] text-[#17271f]">
      <header className="sticky top-0 z-30 border-b border-[#e7e8df] bg-[#fbfaf6]/95 backdrop-blur-xl">
        <nav aria-label="Main navigation" className="mx-auto flex max-w-7xl items-center justify-between px-5 py-3.5 sm:px-8">
          <AgencyBrand className="group" />
          <div className="hidden items-center gap-8 lg:flex">
            <a href="#platform" className="text-sm font-medium text-slate-600 transition hover:text-emerald-900">The platform</a>
            <a href="#portals" className="text-sm font-medium text-slate-600 transition hover:text-emerald-900">Who it serves</a>
            <a href="#homes" className="text-sm font-medium text-slate-600 transition hover:text-emerald-900">Find a home</a>
          </div>
          <SessionActions />
        </nav>
      </header>

      <HeroCarousel />

      <div className="relative z-10 -mt-1">
        <ListingSearch />
      </div>

      <section id="platform" className="scroll-mt-24 bg-[#f2f1e9] px-5 py-20 sm:px-8 sm:py-28">
        <div className="mx-auto grid max-w-7xl items-center gap-14 lg:grid-cols-[0.9fr_1.1fr] lg:gap-16">
          <div className="landing-reveal">
            <p className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-[0.2em] text-emerald-900">
              <span className="h-px w-8 bg-[#a7ba6b]" /> A complete property operating picture
            </p>
            <h2 className="mt-5 max-w-xl font-serif text-4xl font-medium leading-[1.08] tracking-[-0.04em] text-[#17271f] sm:text-5xl">
              The details of property, brought into focus.
            </h2>
            <p className="mt-5 max-w-xl text-base leading-7 text-slate-600">
              Legacy Agency brings the property journey together—from branch and unit records to rental finances, maintenance and the people who make every home work.
            </p>
            <ul className="mt-7 grid gap-3 text-sm text-slate-700 sm:grid-cols-2">
              {[
                'Branch-aware portfolios',
                'Rental and deposit ledgers',
                'Leasing and tenant onboarding',
                'Owner and resident workspaces',
              ].map((item) => (
                <li key={item} className="flex items-center gap-2.5">
                  <span className="grid size-5 place-items-center rounded-full bg-[#dfe8c4] text-emerald-900"><Check size={12} /></span>
                  {item}
                </li>
              ))}
            </ul>
            <Link href="#portals" className="group mt-8 inline-flex items-center gap-2 text-sm font-bold text-emerald-950">
              Explore the workspaces
              <ArrowRight size={15} className="transition-transform group-hover:translate-x-1" />
            </Link>
          </div>
          <div className="landing-reveal landing-reveal-delayed">
            <ProductPreview />
          </div>
        </div>
      </section>

      <section className="px-5 py-20 sm:px-8 sm:py-24">
        <div className="mx-auto max-w-7xl">
          <div className="mx-auto max-w-3xl text-center">
            <p className="text-xs font-bold uppercase tracking-[0.2em] text-emerald-800">One connected platform</p>
            <h2 className="mt-4 font-serif text-3xl font-medium tracking-[-0.035em] sm:text-4xl">Designed around the work that matters.</h2>
            <p className="mt-4 text-base leading-7 text-slate-600">
              Practical tools for property teams, with the right context for owners and residents along the way.
            </p>
          </div>
          <div className="mt-11 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {capabilities.map(({ icon: Icon, title, description, label }) => (
              <article
                key={title}
                className="landing-glow-card group rounded-[1.4rem] border border-[#e4e6dc] bg-white p-6 shadow-[0_8px_24px_rgba(34,52,40,0.04)]"
              >
                <div className="flex items-start justify-between gap-4">
                  <span className="grid size-12 place-items-center rounded-2xl bg-[#eff4e5] text-emerald-950 transition duration-300 group-hover:rotate-3">
                    <Icon size={21} />
                  </span>
                  <span className="pt-1 text-[9px] font-bold tracking-[0.14em] text-slate-400">{label}</span>
                </div>
                <h3 className="mt-6 text-lg font-semibold tracking-tight text-[#17271f]">{title}</h3>
                <p className="mt-2 text-sm leading-6 text-slate-600">{description}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section id="portals" className="scroll-mt-24 border-y border-[#e7e8df] bg-white px-5 py-20 sm:px-8 sm:py-24">
        <div className="mx-auto max-w-7xl">
          <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
            <div className="max-w-3xl">
              <p className="text-xs font-bold uppercase tracking-[0.2em] text-emerald-800">A workspace for every role</p>
              <h2 className="mt-4 font-serif text-3xl font-medium tracking-[-0.035em] sm:text-4xl">One agency. Clearer ways to work.</h2>
              <p className="mt-4 max-w-2xl text-base leading-7 text-slate-600">
                Each portal brings the right records and actions closer to the people responsible for them—without losing sight of the bigger picture.
              </p>
            </div>
            <div className="flex items-center gap-2 rounded-full border border-[#e7e8df] bg-[#f7f6f1] px-4 py-2.5 text-xs font-semibold text-slate-600">
              <ShieldCheck size={15} className="text-emerald-800" />
              Role-aware access across the platform
            </div>
          </div>

          <div className="mt-10 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {workspaces.map(({ name, eyebrow, description, icon: Icon, features, accent }, index) => (
              <article key={name} className={`landing-glow-card landing-accent-${accent} group rounded-[1.5rem] border border-[#e7e8df] bg-[#fbfbf8] p-6 sm:p-7`}>
                <div className="flex items-center justify-between gap-4">
                  <span className="grid size-12 place-items-center rounded-2xl bg-white text-emerald-950 shadow-sm ring-1 ring-slate-200/80 transition duration-300">
                    <Icon size={22} />
                  </span>
                  <span className="rounded-full bg-white px-3 py-1.5 text-[9px] font-bold tracking-[0.14em] text-slate-500 ring-1 ring-slate-200">
                    {eyebrow}
                  </span>
                </div>
                <h3 className="mt-5 text-xl font-semibold tracking-tight text-[#17271f]">{name}</h3>
                <p className="mt-2 min-h-[3rem] text-sm leading-6 text-slate-600">{description}</p>
                <ul className="mt-5 flex flex-wrap gap-2">
                  {features.map((feature) => (
                    <li key={feature} className="inline-flex items-center gap-1.5 rounded-full border border-slate-200/80 bg-white px-2.5 py-1.5 text-[10px] font-medium text-slate-600">
                      <Check size={11} className="text-emerald-800" />
                      {feature}
                    </li>
                  ))}
                </ul>
                <div className="mt-6 flex items-center justify-between border-t border-slate-200/80 pt-4">
                  <span className="text-[10px] font-medium text-slate-500">A focused view of the work</span>
                  <span className="grid size-8 place-items-center rounded-full bg-white text-emerald-900 ring-1 ring-slate-200 transition group-hover:translate-x-1">
                    <ArrowRight size={14} />
                  </span>
                </div>
                <span className="sr-only">Workspace {index + 1} of {workspaces.length}</span>
              </article>
            ))}
          </div>
          <p className="mt-5 text-center text-xs leading-5 text-slate-500">
            Portal access is assigned by role. Tenant accounts are linked to a tenancy; agency staff, owners and caretakers receive access through the agency.
          </p>
        </div>
      </section>

      <section id="approach" className="px-5 py-20 sm:px-8 sm:py-24">
        <div className="mx-auto grid max-w-7xl gap-12 lg:grid-cols-[0.85fr_1.15fr] lg:items-center">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.2em] text-emerald-800">Built for real property work</p>
            <h2 className="mt-4 max-w-xl font-serif text-3xl font-medium leading-tight tracking-[-0.035em] sm:text-4xl">Good management is more than a dashboard.</h2>
            <p className="mt-4 max-w-xl text-base leading-7 text-slate-600">
              It is reliable records, considerate service and clear hand-offs between the people looking after each property. Legacy Agency gives those responsibilities a shared home.
            </p>
            <Link href="/login" className="group mt-7 inline-flex items-center gap-2 rounded-full bg-[#173b2d] px-5 py-3 text-sm font-semibold text-white transition hover:bg-[#24513e]">
              Sign in to your workspace
              <ArrowRight size={15} className="transition-transform group-hover:translate-x-1" />
            </Link>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            {[
              { icon: ShieldCheck, title: 'Privacy by role', detail: 'Workspaces reflect account access and assigned responsibilities.' },
              { icon: CircleDollarSign, title: 'Traceable finances', detail: 'Rental activity follows clear workflows and review points.' },
              { icon: ClipboardList, title: 'Connected operations', detail: 'Leasing, maintenance and approvals stay in context.' },
              { icon: Users, title: 'People-first service', detail: 'Give teams, owners and residents a clearer shared experience.' },
            ].map(({ icon: Icon, title, detail }) => (
              <article key={title} className="landing-glow-card rounded-2xl border border-[#e7e8df] bg-white p-5">
                <Icon size={19} className="text-emerald-800" />
                <h3 className="mt-4 text-sm font-semibold text-[#17271f]">{title}</h3>
                <p className="mt-1.5 text-xs leading-5 text-slate-600">{detail}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="relative isolate overflow-hidden bg-[#102820] px-5 py-16 text-white sm:px-8 sm:py-20">
        <div className="landing-cta-glow pointer-events-none absolute -right-32 -top-52 size-[34rem] rounded-full bg-emerald-400/15 blur-3xl" />
        <div className="relative mx-auto flex max-w-7xl flex-col gap-7 md:flex-row md:items-center md:justify-between">
          <div className="max-w-2xl">
            <p className="text-xs font-bold uppercase tracking-[0.2em] text-[#d7f06a]">A more connected property experience</p>
            <h2 className="mt-3 font-serif text-3xl font-medium tracking-[-0.035em] sm:text-4xl">Let’s make property work feel simpler.</h2>
            <p className="mt-3 text-sm leading-6 text-white/65">Find a home, or step into the workspace built for your role.</p>
          </div>
          <div className="flex flex-wrap gap-3">
            <Link href="#homes" className="inline-flex items-center gap-2 rounded-full bg-[#d7f06a] px-5 py-3 text-sm font-bold text-[#132c21] transition hover:-translate-y-0.5 hover:bg-[#e2f887]">
              Explore homes <ArrowRight size={15} />
            </Link>
            <Link href="/login" className="inline-flex items-center gap-2 rounded-full border border-white/25 bg-white/5 px-5 py-3 text-sm font-semibold text-white transition hover:bg-white/10">
              Sign in <ArrowRight size={15} />
            </Link>
          </div>
        </div>
      </section>

      <footer className="border-t border-[#e7e8df] bg-[#fbfaf6] px-5 py-7 sm:px-8">
        <div className="mx-auto flex max-w-7xl flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <AgencyBrand size="small" compact />
          <p className="text-[10px] text-slate-400">Property management for people and places.</p>
        </div>
      </footer>
    </main>
  );
}
