import { djangoProxyFailure, forwardDjangoRequest } from '../../../../../../../lib/django-proxy';

export async function POST(
  request: Request,
  context: { params: Promise<{ landlordId: string; agreementId: string }> },
) {
  try {
    const { landlordId, agreementId } = await context.params;
    const body = await request.json();
    return await forwardDjangoRequest(
      request,
      `/landlords/${encodeURIComponent(landlordId)}/agreements/${encodeURIComponent(agreementId)}/versions`,
      { body },
    );
  } catch (error) {
    return djangoProxyFailure(error, 'Unable to propose management agreement terms.');
  }
}
