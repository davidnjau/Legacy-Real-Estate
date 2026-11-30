import { NextResponse } from 'next/server';
import { djangoProxyFailure, forwardDjangoRequest } from '../../../../../lib/django-proxy';

type RouteContext = { params: Promise<{ path: string[] }> };

function isAllowedPath(path: string[], method: string) {
  const key = path.join('/');
  if (method === 'GET') {
    return (
      ['payments/unmatched', 'payments/allocation-candidates', 'payments/daily-reconciliation', 'properties', 'property-expenses', 'treasury', 'financial-reports'].includes(key) ||
      /^bank-statements\/\d+(\/reconciliation)?$/.test(key) ||
      /^property-expenses\/\d+\/receipt(\/view)?$/.test(key) ||
      /^payments\/\d+\/receipt$/.test(key)
    );
  }
  if (method !== 'POST') return false;
  return (
    ['bank-statements/import', 'property-expenses/create', 'transfers', 'cash-close'].includes(key) ||
    /^payments\/\d+\/allocate$/.test(key) ||
    /^bank-statement-rows\/\d+\/match$/.test(key) ||
    /^property-expenses\/\d+\/(approval|receipt|payment)$/.test(key) ||
    /^shortfalls\/\d+\/collections$/.test(key)
  );
}

function isAccountantWorkflowPath(path: string[]) {
  const key = path.join('/');
  return (
    ['treasury', 'transfers', 'cash-close', 'financial-reports'].includes(key) ||
    /^shortfalls\/\d+\/collections$/.test(key)
  );
}

async function proxy(request: Request, context: RouteContext) {
  const { path } = await context.params;
  if (!isAllowedPath(path, request.method)) {
    return NextResponse.json({ error: 'Accountant workflow endpoint not found.' }, { status: 404 });
  }

  const query = new URL(request.url).searchParams.toString();
  const encodedPath = path.map(encodeURIComponent).join('/');
  const key = path.join('/');
  const backendPath = /^payments\/\d+\/receipt$/.test(key)
    ? `accountant/${encodedPath}`
    : isAccountantWorkflowPath(path)
    ? `accountant/workflows/${encodedPath}`
    : encodedPath;
  const target = `/${backendPath}${query ? `?${query}` : ''}`;
  try {
    if (request.method === 'GET') return await forwardDjangoRequest(request, target);
    if (request.headers.get('content-type')?.includes('multipart/form-data')) {
      return await forwardDjangoRequest(request, target, { formData: await request.formData() });
    }
    return await forwardDjangoRequest(request, target, { body: await request.json() });
  } catch (error) {
    return djangoProxyFailure(error, 'Unable to complete the Accountant workflow request.');
  }
}

export async function GET(request: Request, context: RouteContext) {
  return proxy(request, context);
}

export async function POST(request: Request, context: RouteContext) {
  return proxy(request, context);
}
