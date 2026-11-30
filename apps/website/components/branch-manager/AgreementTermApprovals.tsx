'use client';

import { useCallback, useEffect, useState } from 'react';

type AgreementTermVersion = {
  id: number;
  landlord_name: string;
  property_id: number | null;
  effective_from: string;
  version: number;
  terms: Record<string, unknown>;
  requested_by: string;
  can_review: boolean;
};

async function responseJson<T>(response: Response): Promise<T> {
  const contentType = response.headers.get('content-type') || '';
  const payload = contentType.includes('json')
    ? await response.json() as { detail?: unknown; title?: string } & T
    : null;
  if (!response.ok) {
    const detail = payload?.detail;
    throw new Error(
      typeof detail === 'string'
        ? detail
        : detail
          ? JSON.stringify(detail)
          : payload?.title || `Approval request failed (HTTP ${response.status}).`,
    );
  }
  if (!payload) throw new Error(`The approval API returned ${contentType || 'no content'} instead of JSON.`);
  return payload as T;
}

export default function AgreementTermApprovals() {
  const [versions, setVersions] = useState<AgreementTermVersion[]>([]);
  const [reasons, setReasons] = useState<Record<number, string>>({});
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const response = await fetch('/api/manager/agreement-term-approvals', {
        cache: 'no-store',
      });
      const payload = await responseJson<{ versions: AgreementTermVersion[] }>(response);
      setVersions(payload.versions);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to load agreement approvals.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function decide(versionId: number, action: 'approve' | 'reject') {
    setBusyId(versionId);
    setError('');
    setNotice('');
    try {
      const response = await fetch(`/api/manager/agreement-term-versions/${versionId}/decision`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          action,
          reason: reasons[versionId] || '',
        }),
      });
      await responseJson<{ version: AgreementTermVersion }>(response);
      setNotice(`Agreement terms ${action === 'approve' ? 'approved' : 'rejected'}.`);
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to record the agreement decision.');
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs">
      <div className="mb-4">
        <h2 className="text-base font-bold text-slate-900">Commission and agreement changes</h2>
        <p className="text-xs text-slate-500">
          Review proposed contract terms effective from the first of next month. A requester cannot approve their own proposal.
        </p>
      </div>
      {error && <p role="alert" className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      {notice && <p role="status" className="mb-3 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{notice}</p>}
      {loading ? (
        <p className="text-sm text-slate-500">Loading agreement proposals…</p>
      ) : versions.length === 0 ? (
        <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-600">No agreement changes are awaiting approval.</p>
      ) : (
        <div className="divide-y divide-slate-100">
          {versions.map((version) => (
            <article key={version.id} className="py-4 first:pt-0 last:pb-0">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <p className="font-semibold text-slate-900">
                    {version.landlord_name}{version.property_id ? ` · Property #${version.property_id}` : ' · Master agreement'}
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Version {version.version} · Effective {version.effective_from} · Requested by {version.requested_by}
                  </p>
                  <pre className="mt-3 max-w-3xl overflow-auto rounded-lg bg-slate-50 p-3 text-xs text-slate-700">
                    {JSON.stringify(version.terms, null, 2)}
                  </pre>
                </div>
                {version.can_review && (
                  <div className="flex min-w-56 flex-col gap-2">
                    <label className="text-xs font-semibold text-slate-600">
                      Decision reason (required)
                      <input
                        className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                        value={reasons[version.id] || ''}
                        onChange={(event) => setReasons({ ...reasons, [version.id]: event.target.value })}
                      />
                    </label>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={busyId !== null || !reasons[version.id]?.trim()}
                        onClick={() => void decide(version.id, 'approve')}
                        className="rounded-lg bg-emerald-800 px-3 py-2 text-xs font-bold text-white disabled:opacity-50"
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        disabled={busyId !== null || !reasons[version.id]?.trim()}
                        onClick={() => void decide(version.id, 'reject')}
                        className="rounded-lg border border-red-300 px-3 py-2 text-xs font-bold text-red-700 disabled:opacity-50"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
