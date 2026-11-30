from datetime import timedelta

from django.conf import settings
from django.contrib.auth import logout
from django.http import JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from users.roles import requires_finance_mfa


class FinanceStaffSessionSecurityMiddleware:
    LAST_ACTIVITY_KEY = "finance_staff_last_activity_at"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated or not requires_finance_mfa(request.user):
            return self.get_response(request)

        now = timezone.now()
        last_activity_raw = request.session.get(self.LAST_ACTIVITY_KEY)
        if last_activity_raw:
            last_activity = parse_datetime(last_activity_raw)
            if (
                last_activity is None
                or now - last_activity
                >= timedelta(seconds=settings.AUTH_STAFF_IDLE_TIMEOUT_SECONDS)
            ):
                logout(request)
                response = JsonResponse(
                    {
                        "title": "Session expired",
                        "detail": "Your staff session expired after inactivity. Sign in again.",
                        "error": "staff-session-idle-timeout",
                    },
                    status=401,
                )
                response["Cache-Control"] = "no-store"
                return response

        request.session[self.LAST_ACTIVITY_KEY] = now.isoformat()
        return self.get_response(request)


class ResidentialSessionAccessMiddleware:
    ALLOWED_PREFIXES = (
        "/api/v1/auth/",
        "/api/v1/tenant/",
        "/api/v1/landlord/",
    )
    ALLOWED_PATHS = {
        "/api/v1/caretaker-invitations/verify",
        "/api/v1/caretaker-invitations/complete",
    }

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (
            request.user.is_authenticated
            and request.session.get("auth_scope") == "residential"
            and not request.path_info.startswith(self.ALLOWED_PREFIXES)
            and request.path_info.rstrip("/") not in self.ALLOWED_PATHS
        ):
            return JsonResponse(
                {
                    "title": "Staff sign-in required",
                    "detail": (
                        "Sign in with your staff credentials before opening "
                        "a staff workspace."
                    ),
                    "error": "staff-step-up-required",
                },
                status=403,
            )
        return self.get_response(request)
