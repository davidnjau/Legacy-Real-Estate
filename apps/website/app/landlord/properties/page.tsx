'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  PortalLoading,
  PortalPagination,
  PortalSectionBanner,
  usePortalPagination,
} from '../../../components/property-officer/PortalUI';
import {
  PropertyProfileCard,
  propertyRuleStatements,
  type PropertyProfile,
} from '../../../components/property-officer/PropertyPortfolioViews';

type LandlordPropertyPayload = {
  id: number;
  name: string;
  property_type: string;
  location: string;
  address: string | null;
  branch_name: string;
  landlord_name: string | null;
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
  units: { id: number }[];
};

function normalizeProperty(property: LandlordPropertyPayload): PropertyProfile {
  return {
    id: property.id,
    name: property.name,
    propertyType: property.property_type || '',
    location: property.location || '',
    address: property.address,
    branchName: property.branch_name || '',
    landlordName: property.landlord_name,
    unitCount: Array.isArray(property.units) ? property.units.length : 0,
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

export default function LandlordPropertiesPage() {
  const [properties, setProperties] = useState<PropertyProfile[]>([]);
  const [search, setSearch] = useState('');
  const [branchFilter, setBranchFilter] = useState('all');
  const [typeFilter, setTypeFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadProperties = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError('');
    try {
      const response = await fetch('/api/landlord/property-records', {
        cache: 'no-store',
        signal,
      });
      const payload = (await response.json()) as {
        properties?: LandlordPropertyPayload[];
        error?: string;
      };
      if (!response.ok) {
        throw new Error(payload.error || 'Unable to load your properties.');
      }
      if (!Array.isArray(payload.properties)) {
        throw new Error('The property response was incomplete.');
      }
      setProperties(payload.properties.map(normalizeProperty));
    } catch (loadError) {
      if (loadError instanceof Error && loadError.name === 'AbortError') return;
      setError(loadError instanceof Error ? loadError.message : 'Unable to load your properties.');
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadProperties(controller.signal);
    return () => controller.abort();
  }, [loadProperties]);

  const branches = useMemo(
    () => [...new Set(properties.map((property) => property.branchName).filter(Boolean))].sort(),
    [properties],
  );
  const propertyTypes = useMemo(
    () => [...new Set(properties.map((property) => property.propertyType).filter(Boolean))].sort(),
    [properties],
  );
  const filteredProperties = useMemo(() => {
    const query = search.trim().toLowerCase();
    return properties.filter((property) => (
      (!query || `${property.name} ${property.location} ${property.address || ''}`.toLowerCase().includes(query))
      && (branchFilter === 'all' || property.branchName === branchFilter)
      && (typeFilter === 'all' || property.propertyType === typeFilter)
    ));
  }, [branchFilter, properties, search, typeFilter]);
  const pagination = usePortalPagination(filteredProperties);

  return (
    <div className="max-w-6xl space-y-6">
      <PortalSectionBanner
        eyebrow="Portfolio"
        title="My properties"
        description="Review property profiles and open a detailed monthly overview of units, tenancies, and finances."
      />
      {error && (
        <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          Could not load property data: {error}
        </p>
      )}
      {loading ? (
        <PortalLoading label="Loading your properties" rows={4} />
      ) : properties.length === 0 && !error ? (
        <p className="rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-600">
          No properties are linked to this landlord account.
        </p>
      ) : (
        <section className="space-y-4">
          <div className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 sm:grid-cols-3">
            <label className="grid gap-1 text-xs font-medium text-slate-600">
              Search properties
              <input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Name, location, or address" className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </label>
            <label className="grid gap-1 text-xs font-medium text-slate-600">
              Branch
              <select value={branchFilter} onChange={(event) => setBranchFilter(event.target.value)} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm">
                <option value="all">All branches</option>
                {branches.map((branch) => <option key={branch} value={branch}>{branch}</option>)}
              </select>
            </label>
            <label className="grid gap-1 text-xs font-medium text-slate-600">
              Property type
              <select value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm">
                <option value="all">All types</option>
                {propertyTypes.map((type) => <option key={type} value={type}>{type}</option>)}
              </select>
            </label>
          </div>
          {filteredProperties.length ? (
            <div className="grid gap-4 lg:grid-cols-2">
              {pagination.pageRecords.map((property) => (
                <PropertyProfileCard
                  key={property.id}
                  property={property}
                  href={`/landlord/properties/${property.id}`}
                />
              ))}
            </div>
          ) : (
            <p className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-sm text-slate-600">
              No properties match these filters.
            </p>
          )}
          <PortalPagination
            page={pagination.page}
            pageCount={pagination.pageCount}
            pageSize={pagination.pageSize}
            total={filteredProperties.length}
            onPageChange={pagination.setPage}
            onPageSizeChange={pagination.setPageSize}
          />
        </section>
      )}
    </div>
  );
}
