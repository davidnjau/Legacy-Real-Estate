import { djangoProxyFailure, forwardDjangoRequest } from '../../../../../../lib/django-proxy';

type RouteContext = {
  params: Promise<{ tenantId: string }>;
};

export async function POST(request: Request, context: RouteContext) {
  try {
    const { tenantId } = await context.params;
    return await forwardDjangoRequest(request, `/tenants/${tenantId}/blacklist-reviews`, {
      body: await request.json(),
    });
  } catch (error) {
    return djangoProxyFailure(error, 'Unable to request a tenant blacklist review.');
  }
}
