import { djangoProxyFailure, forwardDjangoRequest } from '../../../../../../lib/django-proxy';

type RouteContext = {
  params: Promise<{ invoiceId: string }>;
};

export async function POST(request: Request, context: RouteContext) {
  try {
    const { invoiceId } = await context.params;
    if (!/^\d+$/.test(invoiceId)) {
      return new Response('Invoice not found.', { status: 404 });
    }
    return await forwardDjangoRequest(
      request,
      `/manager/invoices/${invoiceId}/distress-escalation`,
      { body: await request.json() },
    );
  } catch (error) {
    return djangoProxyFailure(error, 'Unable to record the arrears escalation.');
  }
}
