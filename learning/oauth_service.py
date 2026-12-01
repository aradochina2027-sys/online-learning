import base64
import hashlib
import secrets
import uuid
from urllib.parse import urlencode, urlsplit

import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction

from .models import GitHubAccount
from .roles import assign_student_role

User = get_user_model()

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"

GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"

GITHUB_USER_URL = "https://api.github.com/user"


class OAuthError(Exception):
    """Помилка зовнішньої автентифікації."""


class OAuthConfigurationError(OAuthError):
    """Некоректна конфігурація OAuth."""


class OAuthAccessDenied(OAuthError):
    """Доступ користувача заборонено."""


def check_oauth_configuration():
    if (
        not settings.GITHUB_CLIENT_ID
        or not settings.GITHUB_CLIENT_SECRET
        or settings.GITHUB_CLIENT_ID == "your-client-id"
        or settings.GITHUB_CLIENT_SECRET == "your-client-secret"
        or not settings.GITHUB_REDIRECT_URI
    ):
        raise OAuthConfigurationError()

    try:
        uri = urlsplit(settings.GITHUB_REDIRECT_URI)

        valid_https = uri.scheme == "https" and bool(uri.hostname)

        valid_local_http = (
            not settings.IS_PRODUCTION
            and uri.scheme == "http"
            and uri.hostname in ("127.0.0.1", "localhost")
        )

        if not (valid_https or valid_local_http):
            raise OAuthConfigurationError()

        if (
            uri.username
            or uri.password
            or uri.query
            or uri.fragment
            or uri.path != "/api/auth/github/callback/"
        ):
            raise OAuthConfigurationError()

    except ValueError:
        raise OAuthConfigurationError() from None


def create_state():
    return secrets.token_urlsafe(32)


def create_code_verifier():
    return secrets.token_urlsafe(64)


def create_code_challenge(code_verifier):
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()

    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def build_authorization_url(state, code_verifier):
    check_oauth_configuration()

    params = {
        "client_id": settings.GITHUB_CLIENT_ID,
        "redirect_uri": settings.GITHUB_REDIRECT_URI,
        "response_type": "code",
        "scope": "read:user",
        "state": state,
        "code_challenge": create_code_challenge(code_verifier),
        "code_challenge_method": "S256",
    }

    return f"{GITHUB_AUTHORIZE_URL}?{urlencode(params)}"


def exchange_code_for_token(code, code_verifier):
    check_oauth_configuration()

    try:
        response = requests.post(
            GITHUB_TOKEN_URL,
            data={
                "client_id": settings.GITHUB_CLIENT_ID,
                "client_secret": settings.GITHUB_CLIENT_SECRET,
                "code": code,
                "redirect_uri": settings.GITHUB_REDIRECT_URI,
                "code_verifier": code_verifier,
            },
            headers={
                "Accept": "application/json",
            },
            timeout=settings.GITHUB_OAUTH_TIMEOUT,
            allow_redirects=False,
        )

        if response.status_code != 200:
            raise OAuthError()

        data = response.json()

    except (requests.RequestException, ValueError):
        raise OAuthError() from None

    if not isinstance(data, dict):
        raise OAuthError()

    if data.get("error"):
        raise OAuthError()

    token = data.get("access_token")

    if not isinstance(token, str) or not token.strip():
        raise OAuthError()

    return token


def get_github_profile(access_token):
    try:
        response = requests.get(
            GITHUB_USER_URL,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
            },
            timeout=settings.GITHUB_OAUTH_TIMEOUT,
            allow_redirects=False,
        )

        if response.status_code != 200:
            raise OAuthError()

        data = response.json()

    except (requests.RequestException, ValueError):
        raise OAuthError() from None

    if not isinstance(data, dict):
        raise OAuthError()

    github_id = data.get("id")
    github_username = data.get("login")

    if type(github_id) is not int or not 0 < github_id <= 2**63 - 1:
        raise OAuthError()

    if (
        not isinstance(github_username, str)
        or not github_username.strip()
        or len(github_username) > 255
    ):
        raise OAuthError()

    return {
        "github_id": github_id,
        "github_username": github_username,
    }


@transaction.atomic
def get_or_create_oauth_user(profile):
    github_id = profile["github_id"]
    github_username = profile["github_username"]

    account = (
        GitHubAccount.objects.select_related("user").filter(github_id=github_id).first()
    )

    if account is not None:
        user = account.user

        if not user.is_active:
            raise OAuthAccessDenied()

        if account.github_username != github_username:
            account.github_username = github_username

            account.save(
                update_fields=[
                    "github_username",
                    "updated_at",
                ]
            )

        return user

    username = f"github_{github_id}_{uuid.uuid4().hex[:12]}"

    user = User.objects.create_user(
        username=username,
        password=None,
    )

    assign_student_role(user)

    GitHubAccount.objects.create(
        user=user,
        github_id=github_id,
        github_username=github_username,
    )

    return user
