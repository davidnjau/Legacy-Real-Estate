import { djangoProxyFailure, forwardDjangoRequest } from '../../../../../../lib/django-proxy';

export async function POST(request: Request) {
  try {
    const body = await request.json();
    return await forwardDjangoRequest(request, '/auth/landlord/activate/verify', {
      method: 'POST',
      body: {
        challenge_id: body.challengeId,
        phone: body.phone,
        code: body.code,
      },
    });
  } catch (error) {
    return djangoProxyFailure(error, 'Unable to verify this landlord activation code.');
  }
}
