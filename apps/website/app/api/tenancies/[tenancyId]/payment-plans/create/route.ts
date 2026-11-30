import { djangoProxyFailure, forwardDjangoRequest } from '../../../../../../lib/django-proxy';

type RouteContext = {
  params: Promise<{ tenancyId: string }>;
};

export async function POST(request: Request, context: RouteContext) {
  try {
    const { tenancyId } = await context.params;
    if (!/^\d+$/.test(tenancyId)) {
      return new Response('Tenancy not found.', { status: 404 });
    }
    const query = new URL(request.url).search;
    return await forwardDjangoRequest(
      request,
      `/tenancies/${tenancyId}/payment-plans/create${query}`,
      { body: await request.json() },
    );
  } catch (error) {
    return djangoProxyFailure(error, 'Unable to create the arrears payment plan.');
  }
}
