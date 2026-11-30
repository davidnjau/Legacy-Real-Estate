import { djangoProxyFailure, forwardDjangoRequest } from '../../../../../../../lib/django-proxy';

type RouteContext = { params: Promise<{ remittanceId: string }> };

export async function GET(request: Request, context: RouteContext) {
  try {
    const { remittanceId } = await context.params;
    if (!/^\d+$/.test(remittanceId)) {
      return new Response('Landlord statement not found.', { status: 404 });
    }
    return await forwardDjangoRequest(
      request,
      `/landlord/remittances/${remittanceId}/statement.pdf`,
    );
  } catch (error) {
    return djangoProxyFailure(error, 'Unable to download the landlord statement.');
  }
}
