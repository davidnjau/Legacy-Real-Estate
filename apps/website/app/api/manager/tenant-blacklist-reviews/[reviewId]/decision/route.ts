import { djangoProxyFailure, forwardDjangoRequest } from '../../../../../../lib/django-proxy';

type RouteContext = {
  params: Promise<{ reviewId: string }>;
};

export async function POST(request: Request, context: RouteContext) {
  try {
    const { reviewId } = await context.params;
    return await forwardDjangoRequest(
      request,
      `/manager/tenant-blacklist-reviews/${reviewId}/decision`,
      { body: await request.json() },
    );
  } catch (error) {
    return djangoProxyFailure(error, 'Unable to record the tenant blacklist decision.');
  }
}
