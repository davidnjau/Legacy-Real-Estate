import { djangoProxyFailure, forwardDjangoRequest } from '../../../../../../lib/django-proxy';

export async function POST(
  request: Request,
  context: { params: Promise<{ versionId: string }> },
) {
  try {
    const { versionId } = await context.params;
    const body = await request.json();
    return await forwardDjangoRequest(
      request,
      `/manager/agreement-term-versions/${encodeURIComponent(versionId)}/decision`,
      { body },
    );
  } catch (error) {
    return djangoProxyFailure(error, 'Unable to review the agreement term change.');
  }
}
