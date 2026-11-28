import { djangoProxyFailure, forwardDjangoRequest } from '../../../../../../lib/django-proxy';

type RouteContext = {
  params: Promise<{ paymentId: string }>;
};

export async function GET(request: Request, context: RouteContext) {
  try {
    const { paymentId } = await context.params;
    if (!/^\d+$/.test(paymentId)) {
      return new Response('Payment receipt not found.', { status: 404 });
    }
    return await forwardDjangoRequest(
      request,
      `/tenant/payments/${paymentId}/receipt`,
    );
  } catch (error) {
    return djangoProxyFailure(error, 'Unable to load the payment receipt.');
  }
}
