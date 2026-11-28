import { djangoProxyFailure, forwardDjangoRequest } from '../../../../../lib/django-proxy';

export async function GET(
  request: Request,
  context: { params: Promise<{ propertyId: string }> },
) {
  try {
    const { propertyId } = await context.params;
    if (!/^\d+$/.test(propertyId)) {
      return new Response('Property not found.', { status: 404 });
    }
    const query = new URL(request.url).searchParams.toString();
    return await forwardDjangoRequest(
      request,
      `/landlord/properties/${propertyId}/profile${query ? `?${query}` : ''}`,
    );
  } catch (error) {
    return djangoProxyFailure(error, 'Unable to load your property details.');
  }
}
