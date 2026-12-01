import logging
import time

from django.conf import settings
from django.db import DatabaseError
from django.http import HttpResponseRedirect, JsonResponse
from django.utils.crypto import constant_time_compare
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from rest_framework_simplejwt.tokens import RefreshToken

from .oauth_service import (
    OAuthAccessDenied,
    OAuthConfigurationError,
    OAuthError,
    build_authorization_url,
    create_code_verifier,
    create_state,
    exchange_code_for_token,
    get_github_profile,
    get_or_create_oauth_user,
)
from .roles import get_user_role

logger = logging.getLogger(__name__)

OAUTH_SESSION_KEY = "github_oauth_flow"


def secure_response(response):
    response["Referrer-Policy"] = "no-referrer"
    response["X-Content-Type-Options"] = "nosniff"
    return response


def oauth_error(message, status_code):
    return secure_response(
        JsonResponse(
            {
                "type": "oauth_error",
                "status": status_code,
                "detail": message,
            },
            status=status_code,
        )
    )


@never_cache
@require_GET
def github_login(request):
    state = create_state()
    code_verifier = create_code_verifier()

    try:
        authorization_url = build_authorization_url(
            state,
            code_verifier,
        )

    except OAuthConfigurationError:
        return oauth_error(
            "Зовнішня автентифікація не налаштована.",
            503,
        )

    request.session.cycle_key()

    request.session[OAUTH_SESSION_KEY] = {
        "state": state,
        "code_verifier": code_verifier,
        "created_at": time.time(),
    }

    return secure_response(HttpResponseRedirect(authorization_url))


@never_cache
@require_GET
def github_callback(request):
    flow = request.session.pop(
        OAUTH_SESSION_KEY,
        None,
    )

    states = request.GET.getlist("state")
    codes = request.GET.getlist("code")

    if not flow or len(states) != 1:
        return oauth_error(
            "Недійсний OAuth-запит. Почніть вхід повторно.",
            400,
        )

    state = states[0]

    if not constant_time_compare(
        state,
        flow["state"],
    ):
        return oauth_error(
            "Недійсний OAuth state.",
            400,
        )

    age = time.time() - flow["created_at"]

    if not 0 <= age <= settings.GITHUB_OAUTH_STATE_TTL:
        return oauth_error(
            "Термін OAuth-запиту завершився.",
            400,
        )

    if "error" in request.GET:
        return oauth_error(
            "Зовнішню авторизацію скасовано.",
            400,
        )

    if len(codes) != 1:
        return oauth_error(
            "Відсутній коректний authorization code.",
            400,
        )

    code = codes[0]

    if not code or len(code) > 2048:
        return oauth_error(
            "Некоректний authorization code.",
            400,
        )

    try:
        github_token = exchange_code_for_token(
            code,
            flow["code_verifier"],
        )

        profile = get_github_profile(github_token)

        user = get_or_create_oauth_user(profile)

        refresh = RefreshToken.for_user(user)

    except OAuthConfigurationError:
        return oauth_error(
            "Зовнішня автентифікація не налаштована.",
            503,
        )

    except OAuthAccessDenied:
        return oauth_error(
            "Доступ до облікового запису заборонено.",
            403,
        )

    except OAuthError:
        logger.warning("GitHub OAuth authentication failed.")

        return oauth_error(
            "Не вдалося виконати вхід через GitHub.",
            502,
        )

    except DatabaseError:
        logger.error("Database error during OAuth authentication.")

        return oauth_error(
            "Сервіс автентифікації тимчасово недоступний.",
            503,
        )

    request.session.cycle_key()

    return secure_response(
        JsonResponse(
            {
                "message": "Вхід через GitHub успішний.",
                "provider": "github",
                "user": {
                    "id": user.pk,
                    "username": user.username,
                    "role": get_user_role(user),
                },
                "access": str(refresh.access_token),
                "refresh": str(refresh),
            }
        )
    )
