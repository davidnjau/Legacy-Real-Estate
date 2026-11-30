import { djangoProxyFailure, forwardDjangoRequest } from '../../../../lib/django-proxy';

export async function GET(
  request: Request,
  context: { params: Promise<{ landlordId: string }> },
) {
  try {
    const { landlordId } = await context.params;
    return await forwardDjangoRequest(
      request,
      `/landlords/${encodeURIComponent(landlordId)}`,
    );
  } catch (error) {
    return djangoProxyFailure(error, 'Unable to load landlord agreement details.');
  }
}
