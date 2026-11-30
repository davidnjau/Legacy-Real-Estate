'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { Plus, RefreshCw } from 'lucide-react';
import { usePropertyOfficerPortal } from './PortalShell';
import { PortalLoading, PortalPagination, usePortalPagination } from './PortalUI';
import { PropertyProfileCard, type PropertyProfile } from './PropertyPortfolioViews';

type Branch = NonNullable<NonNullable<ReturnType<typeof usePropertyOfficerPortal>['agency']>['branches']>[number];

type PropertyRecord = {
  id: number;
  branch_id: number;
  landlord_id: number | null;
  name: string;
  property_type: string;
  tax_classification: 'unclassified' | 'residential' | 'commercial';
  location: string;
  address: string | null;
  rent_due_day: number;
  billing_mode: string;
  expected_unit_count: number;
  default_unit_type: string;
  default_rent: string;
  security_deposit: string;
  move_in_letting_fee: string;
  water_deposit: string;
  default_garbage_charge: string;
  default_water_rate: string;
  amenities: unknown;
  house_rules: unknown;
  default_handover_items: { name: string; quantity: number }[];
  unit_types?: UnitTypeRecord[];
  caretakers?: { id: number; name: string; phone: string; email: string }[];
};

type UnitTypeRecord = {
  id: number;
  name: string;
  unit_count: number;
  monthly_rent: string;
  security_deposit: string;
  utilities: UnitTypeUtilityRecord[];
};

type UnitTypeUtilityRecord = {
  id: number;
  utility_type: string;
  name: string;
  billing_method: string;
  fixed_amount: string | null;
  rate_per_unit: string | null;
  deposit_amount: string | null;
};

type UnitTypeDraft = {
  name: string;
  unitCount: string;
  monthlyRent: string;
  securityDeposit: string;
  utilities: UnitTypeUtilityDraft[];
};

type UnitTypeUtilityDraft = {
  utilityType: string;
  name: string;
  billingMethod: string;
  fixedAmount: string;
  ratePerUnit: string;
  depositAmount: string;
};

type UnitRecord = {
  id: number;
  property_id: number;
  property_name?: string;
  branch_name?: string;
  code: string;
  block_name?: string | null;
  floor_name?: string | null;
  unit_type: string;
  characteristics?: { room_name?: string };
  bedrooms: number;
  status: string;
  rent?: string | null;
};

type TenancyRecord = {
  unit_id: number;
  tenant_name: string;
  status: string;
};

type LandlordRecord = {
  id: number;
  branch: { id: number; name: string; town: string };
  name: string;
  kra_pin: string | null;
  kra_pin_on_file: boolean;
  payout_destination_on_file: boolean;
  payout_destination_verified: boolean;
  payout_method: 'bank_eft' | 'mpesa_b2c' | null;
  payout_destination: {
    bank_name: string | null;
    account_name: string | null;
    account_number_last4: string | null;
    phone_last4: string | null;
  } | null;
};

type InventoryResponse = {
  property?: PropertyRecord;
  properties?: PropertyRecord[];
  units?: UnitRecord[];
  landlords?: LandlordRecord[];
  tenancies?: TenancyRecord[];
  default_commission_rate?: string | null;
  error?: string;
  detail?: string;
};

type ManagementAgreement = {
  id: number;
  property_id: number | null;
  effective_from: string;
  commission_model: string;
  commission_rate: string | null;
  fixed_fee: string | null;
  mri_enabled: boolean;
  terms: Record<string, unknown>;
  current_terms: Record<string, unknown>;
};

type LandlordDetailResponse = {
  landlord?: {
    management_agreements?: ManagementAgreement[];
  };
};

const fieldClass = 'mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900';
const newUnitType = (): UnitTypeDraft => ({
  name: '',
  unitCount: '0',
  monthlyRent: '',
  securityDeposit: '0',
  utilities: [],
});
const newUtility = (): UnitTypeUtilityDraft => ({
  utilityType: 'water',
  name: '',
  billingMethod: 'metered',
  fixedAmount: '',
  ratePerUnit: '',
  depositAmount: '',
});
function propertyRuleStatements(value: unknown): string[] {
  if (typeof value !== 'object' || value === null || Array.isArray(value) || !('statements' in value)) {
    return [];
  }
  return Array.isArray(value.statements)
    ? value.statements.filter((statement): statement is string => typeof statement === 'string')
    : [];
}

function firstOfNextMonth() {
  const parts = new Intl.DateTimeFormat('en', {
    timeZone: 'Africa/Nairobi',
    year: 'numeric',
    month: 'numeric',
  }).formatToParts(new Date());
  const year = Number(parts.find((part) => part.type === 'year')?.value);
  const currentMonth = Number(parts.find((part) => part.type === 'month')?.value);
  const nextMonth = currentMonth === 12 ? 1 : currentMonth + 1;
  const nextYear = currentMonth === 12 ? year + 1 : year;
  return `${nextYear}-${String(nextMonth).padStart(2, '0')}-01`;
}

function PropertyAgreementControls({
  property,
}: {
  property: PropertyRecord;
}) {
  const [expanded, setExpanded] = useState(false);
  const [agreements, setAgreements] = useState<ManagementAgreement[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [classification, setClassification] = useState<PropertyRecord['tax_classification']>(
    property.tax_classification,
  );
  const [mriMode, setMriMode] = useState('agency_withholds');
  const [commissionModel, setCommissionModel] = useState('percentage');
  const [commissionRate, setCommissionRate] = useState('10');
  const [fixedFee, setFixedFee] = useState('0');
  const propertyAgreements = agreements.filter((agreement) => agreement.property_id === property.id);
  const agreement = propertyAgreements[0] ?? null;

  useEffect(() => {
    if (!expanded || !property.landlord_id) return;
    let active = true;
    setLoading(true);
    setError('');
    void fetch(`/api/landlords/${property.landlord_id}`, { cache: 'no-store' })
      .then(async (response) => {
        const payload = await response.json() as LandlordDetailResponse & { detail?: string; error?: string };
        if (!response.ok) throw new Error(payload.detail || payload.error || 'Unable to load property agreements.');
        return payload;
      })
      .then((payload) => {
        if (!active) return;
        const records = payload.landlord?.management_agreements ?? [];
        setAgreements(records);
        const selected = records.find((item) => item.property_id === property.id);
        if (selected) {
          setCommissionModel(selected.commission_model);
          setCommissionRate(selected.commission_rate ?? '0');
          setFixedFee(selected.fixed_fee ?? '0');
          const currentMode = selected.current_terms.mri_mode;
          const currentClassification = selected.current_terms.property_classification;
          if (currentClassification === 'residential' || currentClassification === 'commercial') {
            setClassification(currentClassification);
            setMriMode(
              currentClassification === 'commercial'
                ? 'exempt_commercial'
                : currentMode === 'landlord_self_files'
                  ? 'landlord_self_files'
                  : 'agency_withholds',
            );
          } else {
            setMriMode(
              selected.mri_enabled ? 'agency_withholds' : 'landlord_self_files',
            );
          }
        }
      })
      .catch((cause) => {
        if (active) setError(cause instanceof Error ? cause.message : 'Unable to load property agreements.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [expanded, property.id, property.landlord_id]);

  function getCsrfToken() {
    return fetch('/api/auth/csrf', { cache: 'no-store' })
      .then((response) => response.json())
      .then((payload) => {
        if (typeof payload.csrfToken !== 'string') throw new Error('Unable to prepare a secure request.');
        return payload.csrfToken as string;
      });
  }

  async function saveAgreement(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!property.landlord_id) return;
    if (classification === 'unclassified') {
      setError('Choose a residential or commercial tax classification.');
      return;
    }
    setSaving(true);
    setError('');
    setNotice('');
    try {
      const csrfToken = await getCsrfToken();
      const common = {
        commission_model: commissionModel,
        commission_rate: commissionModel === 'fixed' ? '0' : commissionRate,
        fixed_fee: commissionModel === 'percentage' ? '0' : fixedFee,
        mri_enabled: mriMode === 'agency_withholds',
        terms: {
          property_classification: classification,
          mri_mode: mriMode,
        },
      };
      const creating = agreement === null;
      const endpoint = creating
        ? `/api/landlords/${property.landlord_id}/agreements`
        : `/api/landlords/${property.landlord_id}/agreements/${agreement.id}/versions`;
      const body = creating
        ? {
          ...common,
          property_id: property.id,
          effective_from: firstOfNextMonth(),
          effective_to: null,
          fixed_fee: common.fixed_fee,
        }
        : {
          effective_from: firstOfNextMonth(),
          terms: {
            ...common.terms,
            commission_model: common.commission_model,
            commission_rate: common.commission_rate,
            fixed_fee: common.fixed_fee,
          },
        };
      const response = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify(body),
      });
      const payload = await response.json() as { detail?: unknown; error?: unknown };
      if (!response.ok) {
        const message = typeof payload.detail === 'string' ? payload.detail
          : typeof payload.error === 'string' ? payload.error
            : 'Unable to save the property agreement.';
        throw new Error(message);
      }
      if (creating) {
        setNotice(`Property agreement created. Its terms take effect ${firstOfNextMonth()}.`);
        const detailResponse = await fetch(`/api/landlords/${property.landlord_id}`, { cache: 'no-store' });
        const detail = await detailResponse.json() as LandlordDetailResponse;
        setAgreements(detail.landlord?.management_agreements ?? []);
      } else {
        setNotice(`Agreement proposal submitted for manager approval, effective ${firstOfNextMonth()}.`);
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to save the property agreement.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="mt-4 border-t border-slate-100 pt-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-xs font-bold uppercase tracking-wide text-slate-600">Tax classification & agreement</h3>
          <p className="mt-1 text-xs text-slate-500">
            Agreement classification: {classification.replaceAll('_', ' ')}
          </p>
        </div>
        <button type="button" onClick={() => setExpanded((current) => !current)}
          className="rounded-lg border border-emerald-800 px-3 py-2 text-xs font-bold text-emerald-900">
          {expanded ? 'Hide controls' : 'Manage agreement'}
        </button>
      </div>
      {expanded && (
        <div className="mt-3 space-y-3">
          {!property.landlord_id ? (
            <p className="rounded-lg bg-amber-50 p-3 text-xs text-amber-900">Assign a landlord before setting property tax and agreement terms.</p>
          ) : loading ? (
            <p className="text-xs text-slate-500">Loading agreement…</p>
          ) : (
            <>
              <p className="text-xs text-slate-500">
                {agreement
                  ? `Property agreement #${agreement.id}; changes are submitted for manager approval and take effect next month.`
                  : 'No property-specific agreement exists. Creating the initial agreement records its selected effective date.'}
              </p>
              <form onSubmit={saveAgreement} className="space-y-3 rounded-xl bg-slate-50 p-3">
                <p className="text-xs font-semibold text-slate-700">
                  Effective from: {firstOfNextMonth()}
                  {agreement ? ' (manager approval required)' : ''}
                </p>
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className="text-xs font-semibold text-slate-700">Tax classification
                    <select required className={fieldClass} value={classification} onChange={(event) => {
                      const next = event.target.value as 'residential' | 'commercial';
                      setClassification(next);
                      setMriMode(next === 'commercial' ? 'exempt_commercial' : 'agency_withholds');
                    }}>
                      <option value="unclassified" disabled>Select classification</option>
                      <option value="residential">Residential</option>
                      <option value="commercial">Commercial</option>
                    </select>
                  </label>
                  <label className="text-xs font-semibold text-slate-700">MRI treatment
                    <select className={fieldClass} value={mriMode} onChange={(event) => setMriMode(event.target.value)}>
                      {classification === 'commercial' ? (
                        <option value="exempt_commercial">Commercial exemption</option>
                      ) : (
                        <>
                          <option value="agency_withholds">Agency withholds MRI</option>
                          <option value="landlord_self_files">Landlord files MRI</option>
                        </>
                      )}
                    </select>
                  </label>
                  <label className="text-xs font-semibold text-slate-700">Commission model
                    <select className={fieldClass} value={commissionModel} onChange={(event) => setCommissionModel(event.target.value)}>
                      <option value="percentage">Percentage</option>
                      <option value="fixed">Fixed</option>
                      <option value="mixed">Mixed</option>
                    </select>
                  </label>
                  {commissionModel !== 'fixed' && (
                    <label className="text-xs font-semibold text-slate-700">Commission rate (%)
                      <input className={fieldClass} type="number" min="0.01" max="100" step="0.01"
                        required value={commissionRate} onChange={(event) => setCommissionRate(event.target.value)} />
                    </label>
                  )}
                  {commissionModel !== 'percentage' && (
                    <label className="text-xs font-semibold text-slate-700">Fixed fee (KES)
                      <input className={fieldClass} type="number" min="0.01" step="0.01"
                        required value={fixedFee} onChange={(event) => setFixedFee(event.target.value)} />
                    </label>
                  )}
                </div>
                {error && <p role="alert" className="text-xs text-red-700">{error}</p>}
                {notice && <p role="status" className="text-xs text-emerald-800">{notice}</p>}
                <button type="submit" disabled={saving}
                  className="rounded-lg bg-emerald-800 px-3 py-2 text-xs font-bold text-white disabled:opacity-50">
                  {saving ? 'Saving…' : agreement ? 'Submit agreement proposal' : 'Create property agreement'}
                </button>
              </form>
            </>
          )}
        </div>
      )}
    </section>
  );
}

function propertyProfile(
  property: PropertyRecord,
  branchName: string,
  landlordName: string | null,
  unitCount: number,
): PropertyProfile {
  return {
    id: property.id,
    name: property.name,
    propertyType: property.property_type || '',
    location: property.location || '',
    address: property.address,
    branchName,
    landlordName,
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
          typeof item.name === 'string' && typeof item.quantity === 'number',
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
        utilities: unitType.utilities.map((utility) => ({
          name: utility.name,
          utilityType: utility.utility_type,
          billingMethod: utility.billing_method,
          fixedAmount: utility.fixed_amount,
          ratePerUnit: utility.rate_per_unit,
          depositAmount: utility.deposit_amount,
        })),
      }))
      : [],
  };
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    ...init,
    cache: 'no-store',
    headers: {
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
      ...init?.headers,
    },
  });
  const payload = await response.json().catch(() => null) as InventoryResponse | null;
  if (!response.ok) {
    throw new Error(payload?.error || payload?.detail || `Request failed with status ${response.status}.`);
  }
  if (!payload) throw new Error('The server returned an empty response.');
  return payload as T;
}

function MoveInSettingsEditor({
  property,
  onSaved,
}: {
  property: PropertyRecord;
  onSaved: (property: PropertyRecord) => void;
}) {
  const [lettingFee, setLettingFee] = useState(property.move_in_letting_fee || '0.00');
  const [items, setItems] = useState(
    property.default_handover_items?.map((item) => ({
      name: item.name,
      quantity: String(item.quantity),
    })) ?? [],
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError('');
    setNotice('');
    try {
      const result = await requestJson<InventoryResponse>(
        `/api/property-officer/properties/${property.id}/move-in-settings`,
        {
          method: 'PATCH',
          body: JSON.stringify({
            move_in_letting_fee: lettingFee,
            default_handover_items: items.map((item) => ({
              name: item.name.trim(),
              quantity: Number(item.quantity),
            })),
          }),
        },
      );
      if (!result.property) throw new Error('The saved property settings were not returned.');
      onSaved(result.property);
      setNotice('Move-in settings saved.');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to save move-in settings.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={save} className="mt-4 space-y-3 border-t border-slate-100 pt-4">
      <h3 className="text-xs font-bold uppercase tracking-wide text-slate-600">Move-in settings</h3>
      <label className="block text-xs font-semibold text-slate-700">One-time letting fee (KES)
        <input type="number" min="0" step="0.01" value={lettingFee}
          onChange={(event) => setLettingFee(event.target.value)} className={fieldClass} />
      </label>
      <p className="text-xs text-slate-500">This setting is not charged on the move-in invoice.</p>
      <div className="space-y-2">
        {items.map((item, index) => (
          <div key={index} className="grid grid-cols-[minmax(0,1fr)_7rem_auto] gap-2">
            <label className="sr-only" htmlFor={`handover-name-${property.id}-${index}`}>Item name</label>
            <input id={`handover-name-${property.id}-${index}`} maxLength={100}
              value={item.name} onChange={(event) => setItems((current) => current.map((entry, entryIndex) => (
                entryIndex === index ? { ...entry, name: event.target.value } : entry
              )))} placeholder="Keys, access cards…" className={fieldClass} />
            <label className="sr-only" htmlFor={`handover-quantity-${property.id}-${index}`}>Quantity</label>
            <input id={`handover-quantity-${property.id}-${index}`} type="number" min="0" max="32767" step="1"
              value={item.quantity} onChange={(event) => setItems((current) => current.map((entry, entryIndex) => (
                entryIndex === index ? { ...entry, quantity: event.target.value } : entry
              )))} className={fieldClass} />
            <button type="button" onClick={() => setItems((current) => current.filter((_, entryIndex) => entryIndex !== index))}
              className="px-2 text-xs font-semibold text-red-700">Remove</button>
          </div>
        ))}
        <button type="button" disabled={items.length >= 30}
          onClick={() => setItems((current) => [...current, { name: '', quantity: '0' }])}
          className="text-xs font-bold text-emerald-900 disabled:opacity-50">+ Add handover item</button>
      </div>
      {error && <p role="alert" className="text-xs text-red-700">{error}</p>}
      {notice && <p role="status" className="text-xs text-emerald-800">{notice}</p>}
      <button type="submit" disabled={saving}
        className="rounded-lg bg-emerald-800 px-3 py-2 text-xs font-bold text-white disabled:opacity-50">
        {saving ? 'Saving…' : 'Save move-in settings'}
      </button>
    </form>
  );
}

export default function PropertyUnitManager({ mode }: { mode: 'properties' | 'units' }) {
  const { agency, branchIds } = usePropertyOfficerPortal();
  const [properties, setProperties] = useState<PropertyRecord[]>([]);
  const [units, setUnits] = useState<UnitRecord[]>([]);
  const [landlords, setLandlords] = useState<LandlordRecord[]>([]);
  const [tenancies, setTenancies] = useState<TenancyRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [reloadKey, setReloadKey] = useState(0);
  const [name, setName] = useState('');
  const [propertyType, setPropertyType] = useState('');
  const [taxClassification, setTaxClassification] = useState<'residential' | 'commercial' | ''>('');
  const [location, setLocation] = useState('');
  const [address, setAddress] = useState('');
  const [branchId, setBranchId] = useState<number | ''>('');
  const [propertyBranchId, setPropertyBranchId] = useState<number | ''>('');
  const [propertySearch, setPropertySearch] = useState('');
  const [propertyTypeFilter, setPropertyTypeFilter] = useState('all');
  const [landlordFilter, setLandlordFilter] = useState<'all' | 'assigned' | 'unassigned'>('all');
  const [selectedPropertyId, setSelectedPropertyId] = useState<number | 'all'>('all');
  const [unitStatus, setUnitStatus] = useState('All statuses');
  const [unitBranchId, setUnitBranchId] = useState('all');
  const [unitTypeFilter, setUnitTypeFilter] = useState('all');
  const [bedroomFilter, setBedroomFilter] = useState('all');
  const [unitSearch, setUnitSearch] = useState('');
  const [landlordId, setLandlordId] = useState<number | ''>('');
  const [defaultCommissionRate, setDefaultCommissionRate] = useState('');
  const [commissionModel, setCommissionModel] = useState<'percentage' | 'fixed' | 'mixed'>('percentage');
  const [commissionRate, setCommissionRate] = useState('');
  const [fixedFee, setFixedFee] = useState('');
  const [withholdMri, setWithholdMri] = useState(true);
  const [useExistingPayout, setUseExistingPayout] = useState(true);
  const [payoutMethod, setPayoutMethod] = useState<'bank_eft' | 'mpesa_b2c'>('bank_eft');
  const [payoutBankName, setPayoutBankName] = useState('');
  const [payoutAccountName, setPayoutAccountName] = useState('');
  const [payoutAccountNumber, setPayoutAccountNumber] = useState('');
  const [payoutPhone, setPayoutPhone] = useState('');
  const [payoutVerified, setPayoutVerified] = useState(false);
  const [rentDueDay, setRentDueDay] = useState(10);
  const [amenities, setAmenities] = useState('');
  const [houseRules, setHouseRules] = useState(['']);
  const [handoverItems, setHandoverItems] = useState<{ name: string; quantity: string }[]>([]);
  const [unitTypes, setUnitTypes] = useState<UnitTypeDraft[]>([newUnitType()]);
  const [unitCount, setUnitCount] = useState(0);
  const unitTypeCount = unitTypes.reduce(
    (total, unitType) => total + Number(unitType.unitCount || 0),
    0,
  );
  const unitCountsMatch = unitTypeCount === unitCount;

  const visibleBranches = useMemo(
    () => (agency?.branches ?? []).filter((branch) => branchIds.has(branch.id)),
    [agency, branchIds],
  );
  const visibleProperties = useMemo(
    () => properties.filter((property) => branchIds.has(property.branch_id)),
    [branchIds, properties],
  );
  const visibleUnits = useMemo(() => {
    const propertyIds = new Set(visibleProperties.map((property) => property.id));
    return units.filter((unit) => propertyIds.has(unit.property_id));
  }, [units, visibleProperties]);
  const propertyById = useMemo(
    () => new Map(visibleProperties.map((property) => [property.id, property])),
    [visibleProperties],
  );
  const branchById = useMemo(
    () => new Map(visibleBranches.map((branch) => [branch.id, branch])),
    [visibleBranches],
  );
  const selectedProperty = visibleProperties.find((property) => property.id === selectedPropertyId) ?? null;
  const propertyTypeOptions = useMemo(
    () => [...new Set(visibleProperties.map((property) => property.property_type).filter(Boolean))].sort(),
    [visibleProperties],
  );
  const filteredProperties = useMemo(() => {
    const query = propertySearch.trim().toLowerCase();
    return visibleProperties.filter((property) => {
      const matchesBranch = propertyBranchId === '' || property.branch_id === propertyBranchId;
      const matchesType = propertyTypeFilter === 'all' || property.property_type === propertyTypeFilter;
      const matchesLandlord = landlordFilter === 'all'
        || (landlordFilter === 'assigned' ? property.landlord_id !== null : property.landlord_id === null);
      const matchesSearch = !query || [
        property.name,
        property.location,
        property.address ?? '',
        branchById.get(property.branch_id)?.name ?? '',
      ].some((value) => value.toLowerCase().includes(query));
      return matchesBranch && matchesType && matchesLandlord && matchesSearch;
    });
  }, [branchById, landlordFilter, propertyBranchId, propertySearch, propertyTypeFilter, visibleProperties]);
  const propertyPagination = usePortalPagination(filteredProperties);
  const activeTenantsByUnit = useMemo(
    () => new Map(
      tenancies.filter((tenancy) => tenancy.status === 'active').map((tenancy) => [tenancy.unit_id, tenancy.tenant_name]),
    ),
    [tenancies],
  );
  const unitTypeOptions = useMemo(
    () => [...new Set(visibleUnits
      .filter((unit) => (selectedPropertyId === 'all' || unit.property_id === selectedPropertyId)
        && (unitBranchId === 'all' || String(propertyById.get(unit.property_id)?.branch_id ?? '') === unitBranchId))
      .map((unit) => unit.unit_type)
      .filter(Boolean))].sort(),
    [propertyById, selectedPropertyId, unitBranchId, visibleUnits],
  );
  const bedroomOptions = useMemo(
    () => [...new Set(visibleUnits
      .filter((unit) => (selectedPropertyId === 'all' || unit.property_id === selectedPropertyId)
        && (unitBranchId === 'all' || String(propertyById.get(unit.property_id)?.branch_id ?? '') === unitBranchId))
      .map((unit) => unit.bedrooms))].sort((a, b) => a - b),
    [propertyById, selectedPropertyId, unitBranchId, visibleUnits],
  );
  const filteredUnits = useMemo(() => {
    const query = unitSearch.trim().toLowerCase();
    return visibleUnits.filter((unit) => {
      const property = propertyById.get(unit.property_id);
      const matchesProperty = selectedPropertyId === 'all' || unit.property_id === selectedPropertyId;
      const matchesBranch = unitBranchId === 'all' || String(property?.branch_id ?? '') === unitBranchId;
      const matchesStatus = unitStatus === 'All statuses' || unit.status.toLowerCase() === unitStatus.toLowerCase();
      const matchesType = unitTypeFilter === 'all' || unit.unit_type === unitTypeFilter;
      const matchesBedrooms = bedroomFilter === 'all' || String(unit.bedrooms) === bedroomFilter;
      const matchesSearch = !query || [
        unit.code,
        unit.characteristics?.room_name ?? '',
        unit.block_name ?? '',
        unit.floor_name ?? '',
        activeTenantsByUnit.get(unit.id) ?? '',
        unit.property_name ?? property?.name ?? '',
        unit.branch_name ?? '',
      ].some((value) => value.toLowerCase().includes(query));
      return matchesProperty && matchesBranch && matchesStatus && matchesType && matchesBedrooms && matchesSearch;
    });
  }, [activeTenantsByUnit, bedroomFilter, propertyById, selectedPropertyId, unitBranchId, unitSearch, unitStatus, unitTypeFilter, visibleUnits]);
  const unitPagination = usePortalPagination(filteredUnits);
  const selectedBranchLandlords = landlords.filter((landlord) => landlord.branch.id === branchId);
  const selectedLandlord = selectedBranchLandlords.find((landlord) => landlord.id === landlordId) ?? null;

  const load = useCallback(async () => {
    if (!agency) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError('');
    try {
      const [propertyResponse, unitResponse, landlordResponse, tenancyResponse] = await Promise.all([
        requestJson<InventoryResponse>('/api/property-officer/properties'),
        requestJson<InventoryResponse>('/api/property-officer/units'),
        requestJson<InventoryResponse>(`/api/property-officer/landlords?agency_id=${agency.id}`),
        requestJson<InventoryResponse>('/api/property-officer/tenancies'),
      ]);
      setProperties(propertyResponse.properties ?? []);
      setUnits(unitResponse.units ?? []);
      setLandlords(landlordResponse.landlords ?? []);
      const configuredCommissionRate = landlordResponse.default_commission_rate ?? '';
      setDefaultCommissionRate(configuredCommissionRate);
      setCommissionRate((current) => current || configuredCommissionRate);
      setTenancies(tenancyResponse.tenancies ?? []);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to load property inventory.');
    } finally {
      setLoading(false);
    }
  }, [agency]);

  useEffect(() => {
    void load();
  }, [load, reloadKey]);

  useEffect(() => {
    if (branchId === '' || !branchIds.has(branchId)) {
      setBranchId(visibleBranches[0]?.id ?? '');
      setLandlordId('');
    }
  }, [branchId, branchIds, visibleBranches]);

  useEffect(() => {
    if (selectedPropertyId !== 'all' && !visibleProperties.some((property) => property.id === selectedPropertyId)) {
      setSelectedPropertyId('all');
    }
  }, [selectedPropertyId, visibleProperties]);

  async function createProperty(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!unitCountsMatch) {
      setError(
        `Unit type counts total ${unitTypeCount}, but the property total is ${unitCount}.`,
      );
      return;
    }
    if (handoverItems.some(
      (item) => !item.name.trim()
        || !/^\d+$/.test(item.quantity)
        || Number(item.quantity) > 32767,
    )) {
      setError('Enter a name and a whole-number quantity from 0 to 32,767 for each handover item.');
      return;
    }
    setSubmitting(true);
    setError('');
    setNotice('');
    try {
      const result = await requestJson<{ property: PropertyRecord; units: UnitRecord[]; error?: string }>(
        '/api/property-officer/properties',
        {
          method: 'POST',
          body: JSON.stringify({
            branch_id: branchId,
            landlord_id: landlordId,
            name: name.trim(),
            property_type: propertyType.trim(),
            tax_classification: taxClassification,
            management_agreement: {
              effective_from: firstOfNextMonth(),
              commission_model: commissionModel,
              commission_rate: commissionModel === 'fixed' ? '0' : commissionRate,
              fixed_fee: commissionModel === 'percentage' ? '0' : fixedFee,
              mri_enabled: taxClassification === 'residential' && withholdMri,
              ...(!useExistingPayout
                ? {
                  payout_details: payoutMethod === 'bank_eft'
                    ? {
                      method: payoutMethod,
                      bank_name: payoutBankName,
                      account_name: payoutAccountName,
                      account_number: payoutAccountNumber,
                      verified: payoutVerified,
                    }
                    : {
                      method: payoutMethod,
                      phone: payoutPhone,
                      verified: payoutVerified,
                    },
                }
                : {}),
            },
            location: location.trim(),
            address: address.trim(),
            rent_due_day: rentDueDay,
            expected_unit_count: unitCount,
            unit_types: unitTypes.map((unitType) => ({
              name: unitType.name.trim(),
              unit_count: Number(unitType.unitCount),
              monthly_rent: unitType.monthlyRent,
              security_deposit: unitType.securityDeposit || '0',
              utilities: unitType.utilities.map((utility) => ({
                utility_type: utility.utilityType,
                name: utility.name.trim(),
                billing_method: utility.billingMethod,
                fixed_amount: utility.billingMethod === 'fixed' ? utility.fixedAmount : null,
                rate_per_unit: utility.billingMethod === 'metered' ? utility.ratePerUnit : null,
                deposit_amount: utility.depositAmount || null,
              })),
            })),
            amenities: amenities.split(',').map((item) => item.trim()).filter(Boolean),
            house_rules: {
              statements: houseRules.map((rule) => rule.trim()).filter(Boolean),
            },
            default_handover_items: handoverItems.map((item) => ({
              name: item.name.trim(),
              quantity: Number(item.quantity),
            })),
          }),
        },
      );
      setNotice(`Registered ${result.property.name}. Import its unit records from Units & vacancies when ready.`);
      setName('');
      setLocation('');
      setAddress('');
      setLandlordId('');
      setTaxClassification('');
      setCommissionModel('percentage');
      setCommissionRate(defaultCommissionRate);
      setFixedFee('');
      setWithholdMri(true);
      setUseExistingPayout(true);
      setPayoutBankName('');
      setPayoutAccountName('');
      setPayoutAccountNumber('');
      setPayoutPhone('');
      setPayoutVerified(false);
      setHouseRules(['']);
      setHandoverItems([]);
      setUnitTypes([newUnitType()]);
      setUnitCount(0);
      setReloadKey((key) => key + 1);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to create the property.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      <header className="flex justify-end">
        <button type="button" onClick={() => setReloadKey((key) => key + 1)} className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700">
          <RefreshCw size={15} /> Refresh inventory
        </button>
      </header>

      {error && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</p>}
      {notice && <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">{notice}</p>}
      {loading && <PortalLoading label="Loading your property and unit records…" rows={5} />}
      {!loading && visibleBranches.length === 0 && <p className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">No assigned branches are available for this agency.</p>}

      {!loading && visibleBranches.length > 0 && mode === 'properties' && (
        <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1.25fr)_minmax(28rem,1fr)]">
          <section className="space-y-4">
            <section aria-label="Filter properties" className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 sm:grid-cols-2 xl:grid-cols-2">
              <label className="text-xs font-semibold text-slate-600">Search properties
                <input value={propertySearch} onChange={(event) => setPropertySearch(event.target.value)} placeholder="Name, location, or address" className={fieldClass} />
              </label>
              <label className="text-xs font-semibold text-slate-600">Branch
                <select className={fieldClass} value={propertyBranchId} onChange={(event) => setPropertyBranchId(event.target.value ? Number(event.target.value) : '')}>
                  <option value="">All assigned branches</option>
                  {visibleBranches.map((branch) => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
                </select>
              </label>
              <label className="text-xs font-semibold text-slate-600">Property type
                <select className={fieldClass} value={propertyTypeFilter} onChange={(event) => setPropertyTypeFilter(event.target.value)}>
                  <option value="all">All property types</option>
                  {propertyTypeOptions.map((type) => <option key={type} value={type}>{type}</option>)}
                </select>
              </label>
              <label className="text-xs font-semibold text-slate-600">Landlord assignment
                <select className={fieldClass} value={landlordFilter} onChange={(event) => setLandlordFilter(event.target.value as typeof landlordFilter)}>
                  <option value="all">All assignments</option>
                  <option value="assigned">Landlord assigned</option>
                  <option value="unassigned">No landlord assigned</option>
                </select>
              </label>
              <p className="self-end pb-2 text-xs text-slate-500 sm:col-span-2">
                {filteredProperties.length} matching propert{filteredProperties.length === 1 ? 'y' : 'ies'}
              </p>
            </section>
            {mode === 'properties' ? (
              propertyPagination.pageRecords.map((property) => (
                <PropertyProfileCard
                  key={property.id}
                  property={propertyProfile(
                    property,
                    branchById.get(property.branch_id)?.name || 'Branch',
                    property.landlord_id
                      ? landlords.find((item) => item.id === property.landlord_id)?.name || 'Assigned'
                      : null,
                    units.filter((unit) => unit.property_id === property.id).length,
                  )}
                >
                  <MoveInSettingsEditor
                    property={property}
                    onSaved={(updatedProperty) => setProperties((current) => current.map((item) => (
                      item.id === updatedProperty.id ? updatedProperty : item
                    )))}
                  />
                  <PropertyAgreementControls property={property} />
                </PropertyProfileCard>
              ))
            ) : null}
            {filteredProperties.length === 0 && <p className="rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-500">No properties match the selected filters.</p>}
            <PortalPagination {...propertyPagination} total={filteredProperties.length} onPageChange={propertyPagination.setPage} onPageSizeChange={propertyPagination.setPageSize} />
          </section>

          <form onSubmit={createProperty} data-portal-card className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-7">
            <div>
            <h2 className="font-bold text-slate-900">Register property</h2>
            <p className="mt-1 text-xs text-slate-500">The landlord agreement and property profile are saved together. Existing units are imported separately from Units & vacancies.</p>
            </div>
            <label className="block text-sm font-semibold">Branch
              <select required className={fieldClass} value={branchId} onChange={(event) => {
                setBranchId(Number(event.target.value));
                setLandlordId('');
              }}>
                {visibleBranches.map((branch: Branch) => <option key={branch.id} value={branch.id}>{branch.name} · {branch.town}</option>)}
              </select>
            </label>
            <label className="block text-sm font-semibold">Property name
              <input required maxLength={255} className={fieldClass} value={name} onChange={(event) => setName(event.target.value)} />
            </label>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block text-sm font-semibold">Building/property type
                <input required maxLength={100} className={fieldClass} value={propertyType} onChange={(event) => setPropertyType(event.target.value)} />
              </label>
              <label className="block text-sm font-semibold">Location
                <input required maxLength={255} className={fieldClass} value={location} onChange={(event) => setLocation(event.target.value)} />
              </label>
            </div>
            <label className="block text-sm font-semibold">Property classification
              <select required className={fieldClass} value={taxClassification} onChange={(event) => {
                const classification = event.target.value as typeof taxClassification;
                setTaxClassification(classification);
                setWithholdMri(classification === 'residential');
              }}>
                <option value="" disabled>Select residential or commercial</option>
                <option value="residential">Residential</option>
                <option value="commercial">Commercial</option>
              </select>
              <span className="mt-1 block text-xs font-normal text-slate-500">Commercial properties are excluded from MRI withholding.</span>
            </label>
            <label className="block text-sm font-semibold">Street address (optional)
              <input maxLength={255} className={fieldClass} value={address} onChange={(event) => setAddress(event.target.value)} />
            </label>
            <label className="block text-sm font-semibold">Landlord
              <select required className={fieldClass} value={landlordId} onChange={(event) => {
                const nextLandlordId = event.target.value ? Number(event.target.value) : '';
                const nextLandlord = selectedBranchLandlords.find((landlord) => landlord.id === nextLandlordId);
                setLandlordId(nextLandlordId);
                setUseExistingPayout(nextLandlord?.payout_destination_verified ?? false);
                setPayoutMethod(nextLandlord?.payout_method ?? 'bank_eft');
              }}>
                <option value="" disabled>Select landlord</option>
                {selectedBranchLandlords.map((landlord) => (
                  <option
                    key={landlord.id}
                    value={landlord.id}
                    disabled={!landlord.kra_pin_on_file}
                  >
                    {landlord.name}
                    {!landlord.kra_pin_on_file
                      ? ' · add KRA PIN first'
                      : ''}
                  </option>
                ))}
              </select>
              {selectedLandlord && (
                <span className="mt-1 block text-xs font-normal text-slate-500">
                  KRA PIN: {selectedLandlord.kra_pin || 'Missing'} · Payout: {selectedLandlord.payout_method === 'bank_eft'
                    ? `Bank EFT${selectedLandlord.payout_destination?.bank_name ? ` · ${selectedLandlord.payout_destination.bank_name}` : ''}${selectedLandlord.payout_destination?.account_number_last4 ? ` ending ${selectedLandlord.payout_destination.account_number_last4}` : ''}`
                    : selectedLandlord.payout_method === 'mpesa_b2c'
                      ? `M-Pesa B2C${selectedLandlord.payout_destination?.phone_last4 ? ` ending ${selectedLandlord.payout_destination.phone_last4}` : ''}`
                      : 'Missing'}{selectedLandlord.payout_destination_verified ? ' · verified' : ' · not verified'}
                </span>
              )}
            </label>
            <section className="space-y-3 rounded-xl border border-slate-200 p-4" aria-label="Landlord payout destination">
              <div>
                <h3 className="text-sm font-bold text-slate-900">Payout destination</h3>
                <p className="mt-1 text-xs text-slate-500">Choose the verified destination for this property's remittances.</p>
              </div>
              {selectedLandlord?.payout_destination_verified && (
                <label className="flex items-start gap-2 text-sm font-medium text-slate-700">
                  <input type="checkbox" className="mt-1" checked={useExistingPayout}
                    onChange={(event) => setUseExistingPayout(event.target.checked)} />
                  <span>
                    Use existing verified {selectedLandlord.payout_method === 'bank_eft' ? 'Bank EFT' : 'M-Pesa B2C'} destination
                    {selectedLandlord.payout_destination?.account_number_last4
                      ? ` ending ${selectedLandlord.payout_destination.account_number_last4}`
                      : selectedLandlord.payout_destination?.phone_last4
                        ? ` ending ${selectedLandlord.payout_destination.phone_last4}`
                        : ''}
                  </span>
                </label>
              )}
              {!useExistingPayout && (
                <>
                  <label className="block text-sm font-semibold">Payout method
                    <select required className={fieldClass} value={payoutMethod} onChange={(event) => setPayoutMethod(event.target.value as typeof payoutMethod)}>
                      <option value="bank_eft">Bank EFT</option>
                      <option value="mpesa_b2c">M-Pesa B2C</option>
                    </select>
                  </label>
                  {payoutMethod === 'bank_eft' ? (
                    <>
                      <label className="block text-sm font-semibold">Bank name
                        <input required maxLength={120} className={fieldClass} value={payoutBankName}
                          onChange={(event) => setPayoutBankName(event.target.value)} />
                      </label>
                      <label className="block text-sm font-semibold">Account name
                        <input required maxLength={120} className={fieldClass} value={payoutAccountName}
                          onChange={(event) => setPayoutAccountName(event.target.value)} />
                      </label>
                      <label className="block text-sm font-semibold">Account number
                        <input required maxLength={64} className={fieldClass} value={payoutAccountNumber}
                          onChange={(event) => setPayoutAccountNumber(event.target.value)} />
                      </label>
                    </>
                  ) : (
                    <label className="block text-sm font-semibold">M-Pesa B2C phone
                      <input required type="tel" className={fieldClass} placeholder="07XX XXX XXX"
                        value={payoutPhone} onChange={(event) => setPayoutPhone(event.target.value)} />
                    </label>
                  )}
                  <label className="flex items-start gap-2 text-sm font-medium text-slate-700">
                    <input required type="checkbox" className="mt-1" checked={payoutVerified}
                      onChange={(event) => setPayoutVerified(event.target.checked)} />
                    <span>I have verified these payout details with the landlord.</span>
                  </label>
                </>
              )}
            </section>
            <section className="space-y-3 rounded-xl border border-slate-200 p-4" aria-label="Property management agreement">
              <div>
                <h3 className="text-sm font-bold text-slate-900">Management agreement</h3>
                <p className="mt-1 text-xs text-slate-500">
                  Agency default commission: {defaultCommissionRate ? `${defaultCommissionRate}%` : 'not configured'}.
                  Initial agreement terms take effect {firstOfNextMonth()}.
                </p>
              </div>
              <label className="block text-sm font-semibold">Commission model
                <select required className={fieldClass} value={commissionModel} onChange={(event) => setCommissionModel(event.target.value as typeof commissionModel)}>
                  <option value="percentage">Percentage</option>
                  <option value="fixed">Fixed monthly fee</option>
                  <option value="mixed">Fixed fee plus percentage</option>
                </select>
              </label>
              {commissionModel !== 'fixed' && (
                <label className="block text-sm font-semibold">Commission rate (%) applied to rent collected
                  <input required min="0.01" max="100" step="0.01" type="number" className={fieldClass}
                    value={commissionRate} onChange={(event) => setCommissionRate(event.target.value)} />
                </label>
              )}
              {commissionModel !== 'percentage' && (
                <label className="block text-sm font-semibold">Fixed monthly fee (KES)
                  <input required min="0.01" step="0.01" type="number" className={fieldClass}
                    value={fixedFee} onChange={(event) => setFixedFee(event.target.value)} />
                </label>
              )}
              <label className={`flex items-start gap-2 text-sm font-semibold ${taxClassification === 'commercial' ? 'text-slate-400' : 'text-slate-700'}`}>
                <input type="checkbox" className="mt-0.5" checked={taxClassification === 'residential' && withholdMri}
                  disabled={taxClassification !== 'residential'}
                  onChange={(event) => setWithholdMri(event.target.checked)} />
                <span>Withhold KRA MRI tax for residential property</span>
              </label>
            </section>
            <label className="block text-sm font-semibold">Amenities (comma separated)
              <input className={fieldClass} value={amenities} onChange={(event) => setAmenities(event.target.value)} placeholder="Parking, water tank, security" />
            </label>
            <section className="space-y-3 rounded-xl border border-slate-200 p-4" aria-label="Move-in handover items">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Move-in handover items (optional)</h3>
                  <p className="mt-1 text-xs text-slate-500">
                    Add each item tenants should receive and the expected quantity. Leave this empty if there are no items to issue.
                  </p>
                </div>
                <button
                  type="button"
                  disabled={handoverItems.length >= 30}
                  onClick={() => setHandoverItems((current) => [...current, { name: '', quantity: '0' }])}
                  className="shrink-0 rounded-lg border border-emerald-800 px-3 py-2 text-xs font-bold text-emerald-900 disabled:opacity-50"
                >
                  Add item
                </button>
              </div>
              {handoverItems.length === 0 ? (
                <p className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
                  No handover items configured.
                </p>
              ) : (
                <div className="space-y-2">
                  {handoverItems.map((item, index) => (
                    <div key={index} className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_8rem_auto]">
                      <label className="block text-xs font-semibold text-slate-700">
                        Item name
                        <input
                          required
                          maxLength={100}
                          className={fieldClass}
                          value={item.name}
                          onChange={(event) => setHandoverItems((current) => current.map((entry, entryIndex) => (
                            entryIndex === index ? { ...entry, name: event.target.value } : entry
                          )))}
                          placeholder="Keys, access cards…"
                        />
                      </label>
                      <label className="block text-xs font-semibold text-slate-700">
                        Quantity
                        <input
                          required
                          min="0"
                          max="32767"
                          step="1"
                          type="number"
                          className={fieldClass}
                          value={item.quantity}
                          onChange={(event) => setHandoverItems((current) => current.map((entry, entryIndex) => (
                            entryIndex === index ? { ...entry, quantity: event.target.value } : entry
                          )))}
                        />
                      </label>
                      <button
                        type="button"
                        onClick={() => setHandoverItems((current) => current.filter((_, entryIndex) => entryIndex !== index))}
                        className="self-end px-2 py-2 text-xs font-semibold text-red-700"
                      >
                        Remove
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </section>
            <section className="space-y-2 rounded-xl border border-slate-200 p-4">
              <div className="flex items-center justify-between gap-3">
                <h3 className="text-sm font-bold text-slate-900">House rules</h3>
                <button type="button" onClick={() => setHouseRules((current) => [...current, ''])} className="text-xs font-bold text-emerald-900">+ Add rule</button>
              </div>
              {houseRules.map((rule, index) => (
                <div key={index} className="flex items-start gap-2">
                  <textarea maxLength={500} rows={2} className={fieldClass} value={rule} onChange={(event) => setHouseRules((current) => current.map((item, ruleIndex) => ruleIndex === index ? event.target.value : item))} placeholder={`Rule ${index + 1}`} />
                  {houseRules.length > 1 && <button type="button" onClick={() => setHouseRules((current) => current.filter((_, ruleIndex) => ruleIndex !== index))} className="pt-2 text-xs font-semibold text-red-700">Remove</button>}
                </div>
              ))}
            </section>
            <label className="block text-sm font-semibold">Total unit count
              <input required min="0" max="500" step="1" type="number" className={fieldClass} value={unitCount} onChange={(event) => setUnitCount(Number(event.target.value))} />
            </label>
            <p className={`text-xs ${unitCountsMatch ? 'text-slate-500' : 'text-red-700'}`} aria-live="polite">
              Unit type counts: {unitTypeCount} of {unitCount} total units.
            </p>
            <section className="space-y-3 rounded-xl border border-slate-200 p-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Unit types and charges</h3>
                  <p className="mt-1 text-xs text-slate-500">Enter how many units of each type the property contains. Their counts must add up to the total unit count.</p>
                </div>
                <button type="button" onClick={() => setUnitTypes((current) => [...current, newUnitType()])} className="shrink-0 rounded-lg border border-emerald-800 px-3 py-2 text-xs font-bold text-emerald-900">
                  Add unit type
                </button>
              </div>
              {unitTypes.map((unitType, typeIndex) => (
                <fieldset key={typeIndex} className="space-y-3 rounded-lg bg-slate-50 p-3">
                  <legend className="px-1 text-xs font-bold text-slate-700">Unit type {typeIndex + 1}</legend>
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    <label className="block text-sm font-semibold">Type name
                      <input required maxLength={100} className={fieldClass} value={unitType.name} onChange={(event) => setUnitTypes((current) => current.map((item, index) => index === typeIndex ? { ...item, name: event.target.value } : item))} placeholder="Bedsitter, One bedroom…" />
                    </label>
                    <label className="block text-sm font-semibold">Units of this type
                      <input required min="0" max="500" step="1" type="number" className={fieldClass} value={unitType.unitCount} onChange={(event) => setUnitTypes((current) => current.map((item, index) => index === typeIndex ? { ...item, unitCount: event.target.value } : item))} />
                    </label>
                    <label className="block text-sm font-semibold">Monthly rent (KES)
                      <input required min="0" step="0.01" type="number" className={fieldClass} value={unitType.monthlyRent} onChange={(event) => setUnitTypes((current) => current.map((item, index) => index === typeIndex ? { ...item, monthlyRent: event.target.value } : item))} />
                    </label>
                    <label className="block text-sm font-semibold">Security deposit (KES)
                      <input required min="0" step="0.01" type="number" className={fieldClass} value={unitType.securityDeposit} onChange={(event) => setUnitTypes((current) => current.map((item, index) => index === typeIndex ? { ...item, securityDeposit: event.target.value } : item))} />
                    </label>
                  </div>
                  <div className="space-y-2">
                    {unitType.utilities.map((utility, utilityIndex) => (
                      <div key={utilityIndex} className="grid gap-2 rounded-lg border border-slate-200 bg-white p-3 sm:grid-cols-2">
                        <label className="block text-xs font-semibold">Utility name
                          <input required maxLength={100} className={fieldClass} value={utility.name} onChange={(event) => setUnitTypes((current) => current.map((item, index) => index === typeIndex ? { ...item, utilities: item.utilities.map((entry, entryIndex) => entryIndex === utilityIndex ? { ...entry, name: event.target.value } : entry) } : item))} placeholder="Water, garbage…" />
                        </label>
                        <label className="block text-xs font-semibold">Utility type
                          <select className={fieldClass} value={utility.utilityType} onChange={(event) => setUnitTypes((current) => current.map((item, index) => index === typeIndex ? { ...item, utilities: item.utilities.map((entry, entryIndex) => entryIndex === utilityIndex ? { ...entry, utilityType: event.target.value } : entry) } : item))}>
                            <option value="water">Water</option>
                            <option value="electricity">Electricity</option>
                            <option value="other">Other</option>
                          </select>
                        </label>
                        <label className="block text-xs font-semibold">Billing method
                          <select className={fieldClass} value={utility.billingMethod} onChange={(event) => setUnitTypes((current) => current.map((item, index) => index === typeIndex ? { ...item, utilities: item.utilities.map((entry, entryIndex) => entryIndex === utilityIndex ? { ...entry, billingMethod: event.target.value } : entry) } : item))}>
                            <option value="fixed">Fixed monthly amount</option>
                            <option value="metered">Metered rate</option>
                          </select>
                        </label>
                        {utility.billingMethod === 'fixed' ? (
                          <label className="block text-xs font-semibold">Monthly amount (KES)
                            <input required min="0" step="0.01" type="number" className={fieldClass} value={utility.fixedAmount} onChange={(event) => setUnitTypes((current) => current.map((item, index) => index === typeIndex ? { ...item, utilities: item.utilities.map((entry, entryIndex) => entryIndex === utilityIndex ? { ...entry, fixedAmount: event.target.value } : entry) } : item))} />
                          </label>
                        ) : (
                          <label className="block text-xs font-semibold">Rate per unit (KES)
                            <input required min="0" step="0.0001" type="number" className={fieldClass} value={utility.ratePerUnit} onChange={(event) => setUnitTypes((current) => current.map((item, index) => index === typeIndex ? { ...item, utilities: item.utilities.map((entry, entryIndex) => entryIndex === utilityIndex ? { ...entry, ratePerUnit: event.target.value } : entry) } : item))} />
                          </label>
                        )}
                        <label className="block text-xs font-semibold">Utility deposit (KES, optional)
                          <input min="0" step="0.01" type="number" className={fieldClass} value={utility.depositAmount} onChange={(event) => setUnitTypes((current) => current.map((item, index) => index === typeIndex ? { ...item, utilities: item.utilities.map((entry, entryIndex) => entryIndex === utilityIndex ? { ...entry, depositAmount: event.target.value } : entry) } : item))} />
                        </label>
                        <button type="button" onClick={() => setUnitTypes((current) => current.map((item, index) => index === typeIndex ? { ...item, utilities: item.utilities.filter((_, entryIndex) => entryIndex !== utilityIndex) } : item))} className="justify-self-start text-xs font-semibold text-red-700">Remove utility</button>
                      </div>
                    ))}
                    <button type="button" onClick={() => setUnitTypes((current) => current.map((item, index) => index === typeIndex ? { ...item, utilities: [...item.utilities, newUtility()] } : item))} className="text-xs font-bold text-emerald-900">+ Add utility</button>
                  </div>
                  {unitTypes.length > 1 && <button type="button" onClick={() => setUnitTypes((current) => current.filter((_, index) => index !== typeIndex))} className="text-xs font-semibold text-red-700">Remove unit type</button>}
                </fieldset>
              ))}
            </section>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block text-sm font-semibold">Rent due day
                <input required min="1" max="28" step="1" type="number" className={fieldClass} value={rentDueDay} onChange={(event) => setRentDueDay(Number(event.target.value))} />
              </label>
            </div>
            <button disabled={submitting || visibleBranches.length === 0 || !unitCountsMatch} className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-800 px-4 py-2.5 text-sm font-bold text-white disabled:opacity-50">
              <Plus size={16} /> {submitting ? 'Saving property…' : 'Register property'}
            </button>
          </form>
        </div>
      )}
      {!loading && visibleBranches.length > 0 && mode === 'units' && (
        <section className="space-y-4">
          <div data-portal-card className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-5 sm:grid-cols-2 xl:grid-cols-4">
            <label className="text-sm font-semibold text-slate-700">Branch
              <select className={fieldClass} value={unitBranchId} onChange={(event) => {
                setUnitBranchId(event.target.value);
                setSelectedPropertyId('all');
                setUnitTypeFilter('all');
                setBedroomFilter('all');
              }}>
                <option value="all">All assigned branches</option>
                {visibleBranches.map((branch) => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
              </select>
            </label>
            <label className="min-w-64 flex-1 text-sm font-semibold text-slate-700">Property
              <select className={fieldClass} value={selectedPropertyId} onChange={(event) => {
                setSelectedPropertyId(event.target.value === 'all' ? 'all' : Number(event.target.value));
                setUnitTypeFilter('all');
                setBedroomFilter('all');
              }}>
                <option value="all">All properties</option>
                {visibleProperties.filter((property) => unitBranchId === 'all' || String(property.branch_id) === unitBranchId).map((property) => <option key={property.id} value={property.id}>{property.name} · {branchById.get(property.branch_id)?.name || 'Branch'}</option>)}
              </select>
            </label>
            <label className="text-sm font-semibold text-slate-700">Status
              <select className={fieldClass} value={unitStatus} onChange={(event) => setUnitStatus(event.target.value)}>
                {['All statuses', 'Draft', 'Vacant', 'Booked', 'Occupied', 'Notice Given', 'Deposit Pending', 'Maintenance', 'Archived'].map((status) => <option key={status}>{status}</option>)}
              </select>
            </label>
            <label className="text-sm font-semibold text-slate-700">Unit type
              <select className={fieldClass} value={unitTypeFilter} onChange={(event) => setUnitTypeFilter(event.target.value)}>
                <option value="all">All unit types</option>
                {unitTypeOptions.map((type) => <option key={type} value={type}>{type}</option>)}
              </select>
            </label>
            <label className="text-sm font-semibold text-slate-700">Bedrooms
              <select className={fieldClass} value={bedroomFilter} onChange={(event) => setBedroomFilter(event.target.value)}>
                <option value="all">Any bedroom count</option>
                {bedroomOptions.map((bedrooms) => <option key={bedrooms} value={bedrooms}>{bedrooms} bedroom{bedrooms === 1 ? '' : 's'}</option>)}
              </select>
            </label>
            <label className="text-sm font-semibold text-slate-700 sm:col-span-2">Search units
              <input value={unitSearch} onChange={(event) => setUnitSearch(event.target.value)} placeholder="Unit code, tenant, block, floor, or property" className={fieldClass} />
            </label>
            <div className="flex items-end justify-between gap-3 sm:col-span-2">
              <p className="pb-2 text-xs text-slate-500">{filteredUnits.length} matching unit{filteredUnits.length === 1 ? '' : 's'}</p>
            {selectedProperty && <Link href={`/property-officer/imports?property_id=${selectedProperty.id}`} className="rounded-lg bg-emerald-800 px-4 py-2.5 text-sm font-bold text-white">Import units for this property</Link>}
            </div>
          </div>
          <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                  <tr>{['Unit code', 'Tenant', 'Property', 'Branch', 'Type', 'Bedrooms', 'Rent / month', 'Status'].map((label) => <th key={label} className="px-4 py-3">{label}</th>)}</tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {unitPagination.pageRecords.map((unit) => {
                    const property = propertyById.get(unit.property_id);
                    return (
                      <tr key={unit.id}>
                        <td className="px-4 py-3">
                          <span className="font-mono font-semibold">{unit.code}</span>
                          {unit.characteristics?.room_name && <span className="ml-2 text-xs text-slate-500">{unit.characteristics.room_name}</span>}
                          {(unit.block_name || unit.floor_name) && <span className="mt-1 block text-xs text-slate-500">{[unit.block_name, unit.floor_name].filter(Boolean).join(' · ')}</span>}
                        </td>
                        <td className="px-4 py-3">{activeTenantsByUnit.get(unit.id) || '—'}</td>
                        <td className="px-4 py-3">{unit.property_name || property?.name || 'Property'}</td>
                        <td className="px-4 py-3">{unit.branch_name || (property ? branchById.get(property.branch_id)?.name : null) || '—'}</td>
                        <td className="px-4 py-3">{unit.unit_type}</td>
                        <td className="px-4 py-3">{unit.bedrooms}</td>
                        <td className="px-4 py-3">{unit.rent === null || unit.rent === undefined ? 'Not set' : `KES ${Number(unit.rent).toLocaleString()}`}</td>
                        <td className="px-4 py-3">{unit.status}</td>
                      </tr>
                    );
                  })}
                  {!filteredUnits.length && <tr><td className="px-4 py-6 text-center text-slate-500" colSpan={8}>{visibleUnits.length ? 'No units match the selected filters.' : 'Register a property or import its unit records to populate this view.'}</td></tr>}
                </tbody>
              </table>
            </div>
            <PortalPagination {...unitPagination} total={filteredUnits.length} onPageChange={unitPagination.setPage} onPageSizeChange={unitPagination.setPageSize} />
          </section>
        </section>
      )}
    </main>
  );
}
