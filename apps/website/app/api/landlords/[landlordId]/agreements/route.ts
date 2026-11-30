import { djangoProxyFailure, forwardDjangoRequest } from '../../../../../lib/django-proxy';

export async function POST(
  request: Request,
  context: { params: Promise<{ landlordId: string }> },
) {
  try {
    const { landlordId } = await context.params;
    const body = await request.json();
    return await forwardDjangoRequest(
      request,
      `/landlords/${encodeURIComponent(landlordId)}/agreements`,
      { body },
    );
  } catch (error) {
    return djangoProxyFailure(error, 'Unable to create the property agreement.');
  }
}
