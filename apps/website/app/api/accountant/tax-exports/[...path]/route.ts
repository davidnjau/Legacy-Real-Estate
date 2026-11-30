import { djangoProxyFailure, forwardDjangoRequest } from '../../../../../lib/django-proxy';

type RouteContext = { params: Promise<{ path: string[] }> };

async function targetPath(request: Request, context: RouteContext) {
  const { path } = await context.params;
  const query = new URL(request.url).searchParams.toString();
  return `/accountant/tax-exports/${path.map(encodeURIComponent).join('/')}${query ? `?${query}` : ''}`;
}

export async function GET(request: Request, context: RouteContext) {
  try {
    return await forwardDjangoRequest(request, await targetPath(request, context));
  } catch (error) {
    return djangoProxyFailure(error, 'Unable to retrieve tax filing evidence.');
  }
}

export async function POST(request: Request, context: RouteContext) {
  try {
    const path = await targetPath(request, context);
    if (request.headers.get('content-type')?.includes('multipart/form-data')) {
      return await forwardDjangoRequest(request, path, { formData: await request.formData() });
    }
    return await forwardDjangoRequest(request, path, { body: await request.json() });
  } catch (error) {
    return djangoProxyFailure(error, 'Unable to update tax filing records.');
  }
}
