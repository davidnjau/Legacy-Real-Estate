import { djangoProxyFailure, forwardDjangoRequest } from '../../../../lib/django-proxy';

export async function GET(request: Request) {
  try {
    return await forwardDjangoRequest(request, '/manager/agreement-term-approvals');
  } catch (error) {
    return djangoProxyFailure(error, 'Unable to load agreement term approvals.');
  }
}
