import { djangoProxyFailure, forwardDjangoRequest } from '../../../../../lib/django-proxy';

type RouteContext = {
  params: Promise<{ invoiceId: string }>;
};

export async function POST(request: Request, context: RouteContext) {
  try {
    const { invoiceId } = await context.params;
    if (!/^\d+$/.test(invoiceId)) {
      return new Response('Invoice not found.', { status: 404 });
    }
    const query = new URL(request.url).search;
    return await forwardDjangoRequest(
      request,
      `/invoices/${invoiceId}/demand-letter${query}`,
      { body: await request.json() },
    );
  } catch (error) {
    return djangoProxyFailure(error, 'Unable to issue the demand letter.');
  }
}
