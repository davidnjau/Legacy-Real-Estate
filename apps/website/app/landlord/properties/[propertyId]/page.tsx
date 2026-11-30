'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { ClipboardCheck } from 'lucide-react';
import { PortalLoading } from '../../../../components/property-officer/PortalUI';
import {
  PropertyDetailView,
  propertyRuleStatements,
  type PropertyPeriodSummary,
  type PropertyProfile,
  type PropertyUnitRecord,
} from '../../../../components/property-officer/PropertyPortfolioViews';

type InspectionReport = {
  id: number;
  title: string;
  inspection_type: string;
  completed_at: string | null;
  unit_code: string | null;
  responsible_staff: string;
  checklist: { title: string; notes?: string }[];
  findings: string;
  recommendations: string;
  photos: { index: number; caption: string }[];
};

type LandlordPropertyPayload = {
  id: number;
  branch_id: number;
  branch_name: string;
  landlord_name: string | null;
  name: string;
  property_type: string;
  location: string;
  address: string | null;
  expected_unit_count: number | null;
  rent_due_day: number;
  default_unit_type: string;
  default_rent: string;
  amenities: unknown;
  house_rules: unknown;
  default_handover_items: unknown;
  unit_types: {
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
  }[];
  caretakers: { id: number; name: string; phone: string; email: string }[];
  units: {
    id: number;
    code: string;
    unit_type: string;
    status: string;
    tenancies: {
      id: number;
      tenant_name: string;
      tenancy_type: string;
      start_date: string;
      status: string;
      invoiced: string;
      paid: string;
      waived: string;
      balance: string;
      payment_status: string;
    }[];
  }[];
  summary: {
    invoiced: string;
    monthly_invoiced: string;
    monthly_paid: string;
    move_in_invoiced: string;
    move_in_paid: string;
    move_out_refunded: string;
    paid: string;
    waived: string;
    monthly_balance: string;
    balance: string;
    expenses: string;
  };
  inspection_reports: InspectionReport[];
};

function monthNow() {
  const date = new Date();
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`;
}

function normalizeProfile(property: LandlordPropertyPayload): PropertyProfile {
  return {
    id: property.id,
    name: property.name,
    propertyType: property.property_type || '',
    location: property.location || '',
    address: property.address,
    branchName: property.branch_name || '',
    landlordName: property.landlord_name,
    unitCount: property.units.length,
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

function normalizeUnits(property: LandlordPropertyPayload): PropertyUnitRecord[] {
  return property.units.map((unit) => ({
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
}

export default function LandlordPropertyDetailPage() {
  const params = useParams<{ propertyId: string }>();
  const propertyId = Number(params.propertyId);
  const [month, setMonth] = useState(monthNow);
  const [property, setProperty] = useState<LandlordPropertyPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadProperty = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError('');
    try {
      const query = new URLSearchParams({ month });
      const response = await fetch(`/api/landlord/property-records/${propertyId}?${query}`, {
        cache: 'no-store',
        signal,
      });
      let payload: {
        property?: LandlordPropertyPayload;
        error?: string;
        detail?: string;
      };
      try {
        payload = await response.json();
      } catch {
        const contentType = response.headers.get('content-type') || 'unknown content type';
        throw new Error(
          `Property details returned ${contentType} instead of JSON (HTTP ${response.status}). Check that the property API is deployed.`,
        );
      }
      if (!response.ok) {
        throw new Error(payload.error || payload.detail || 'Unable to load this property.');
      }
      const propertyPayload = payload.property;
      if (!propertyPayload) {
        throw new Error('The property details are missing from the response. Please refresh or contact support.');
      }
      setProperty(propertyPayload);
    } catch (loadError) {
      if (loadError instanceof Error && loadError.name === 'AbortError') return;
      setError(loadError instanceof Error ? loadError.message : 'Unable to load this property.');
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [month, propertyId]);

  useEffect(() => {
    const controller = new AbortController();
    void loadProperty(controller.signal);
    return () => controller.abort();
  }, [loadProperty]);

  const profile = useMemo(() => property ? normalizeProfile(property) : null, [property]);
  const units = useMemo(() => property ? normalizeUnits(property) : [], [property]);
  const summary: PropertyPeriodSummary | null = property?.summary
    ? {
      invoiced: property.summary.invoiced,
      monthlyInvoiced: property.summary.monthly_invoiced,
      moveInInvoiced: property.summary.move_in_invoiced,
      monthlyPaid: property.summary.monthly_paid,
      moveInPaid: property.summary.move_in_paid,
      moveOutRefunded: property.summary.move_out_refunded,
      monthlyBalance: property.summary.monthly_balance,
      paid: property.summary.paid,
      waived: property.summary.waived,
      expenses: property.summary.expenses,
      balance: property.summary.balance,
    }
    : null;

  if (loading && !property) {
    return <PortalLoading label="Loading property details" rows={6} />;
  }
  if (error || !property || !profile || !summary) {
    return (
      <div className="space-y-4">
        <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          {error || 'The property details are unavailable.'}
        </p>
        <Link href="/landlord/properties" className="text-sm font-semibold text-emerald-800 hover:underline">← Back to properties</Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {loading && <p className="text-xs text-slate-500" role="status">Updating monthly figures…</p>}
      <PropertyDetailView
        property={profile}
        period={{
          from: `${month}-01`,
          to: `${month}-${String(new Date(Number(month.slice(0, 4)), Number(month.slice(5, 7)), 0).getDate()).padStart(2, '0')}`,
        }}
        month={month}
        summary={summary}
        units={units}
        onMonthChange={setMonth}
        backHref="/landlord/properties"
      />
      {property.inspection_reports.length > 0 && (
        <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
          <div className="border-b border-slate-100 p-4">
            <h2 className="text-sm font-bold text-slate-900">Shared inspection reports</h2>
          </div>
          <div className="divide-y divide-slate-100">
            {property.inspection_reports.map((report) => (
              <article key={report.id} className="space-y-2 p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 className="font-semibold text-slate-900">{report.title}</h3>
                    <p className="text-xs text-slate-500">
                      {report.inspection_type}
                      {report.unit_code ? ` · Unit ${report.unit_code}` : ' · Common areas'}
                      {report.completed_at ? ` · Completed ${new Date(report.completed_at).toLocaleDateString('en-KE')}` : ''}
                    </p>
                  </div>
                  <span className="inline-flex items-center gap-1 text-xs text-slate-500">
                    <ClipboardCheck size={14} aria-hidden="true" /> {report.responsible_staff}
                  </span>
                </div>
                {report.checklist.length > 0 && (
                  <ul className="list-inside list-disc text-sm text-slate-600">
                    {report.checklist.map((item, index) => (
                      <li key={`${report.id}-${index}`}>{item.title}{item.notes ? ` — ${item.notes}` : ''}</li>
                    ))}
                  </ul>
                )}
                {report.findings && <p className="text-sm text-slate-700"><strong>Findings:</strong> {report.findings}</p>}
                {report.recommendations && <p className="text-sm text-slate-700"><strong>Recommendations:</strong> {report.recommendations}</p>}
                {report.photos.length > 0 && (
                  <div className="flex flex-wrap gap-3">
                    {report.photos.map((photo) => (
                      <a
                        key={`${report.id}-${photo.index}`}
                        href={`/api/landlord/inspections/${report.id}/photos/${photo.index}`}
                        target="_blank"
                        rel="noreferrer"
                        className="text-sm font-semibold text-emerald-800 hover:underline"
                      >
                        View photo{photo.caption ? `: ${photo.caption}` : ''}
                      </a>
                    ))}
                  </div>
                )}
              </article>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
