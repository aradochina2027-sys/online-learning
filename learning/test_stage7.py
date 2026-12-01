import time
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

import requests
from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.test import APITestCase

from .models import GitHubAccount
from .oauth_service import create_code_challenge
from .oauth_views import OAUTH_SESSION_KEY
from .roles import get_user_role

User = get_user_model()


@override_settings(
    GITHUB_CLIENT_ID="mock-client-id",
    GITHUB_CLIENT_SECRET="mock-client-secret",
    GITHUB_REDIRECT_URI=("http://127.0.0.1:8000/api/auth/github/callback/"),
    GITHUB_OAUTH_TIMEOUT=10,
    GITHUB_OAUTH_STATE_TTL=600,
    IS_PRODUCTION=False,
    SESSION_COOKIE_SECURE=False,
    SECURE_SSL_REDIRECT=False,
)
class GitHubOAuthTests(APITestCase):
    login_url = "/api/auth/github/login/"
    callback_url = "/api/auth/github/callback/"

    def start_oauth(self):
        response = self.client.get(self.login_url)

        self.assertEqual(response.status_code, 302)

        params = parse_qs(urlsplit(response["Location"]).query)

        return params["state"][0]

    def complete_oauth(self, state):
        return self.client.get(
            self.callback_url,
            {
                "state": state,
                "code": "mock-authorization-code",
            },
        )

    def mock_provider(self, mock_post, mock_get):
        token_response = Mock()
        token_response.status_code = 200
        token_response.json.return_value = {
            "access_token": "mock-github-token",
            "token_type": "bearer",
        }

        profile_response = Mock()
        profile_response.status_code = 200
        profile_response.json.return_value = {
            "id": 123456789,
            "login": "github_test_student",
            "email": "oauth@example.com",
        }

        mock_post.return_value = token_response
        mock_get.return_value = profile_response

    def test_login_redirects_to_github_with_pkce(self):
        response = self.client.get(self.login_url)

        self.assertEqual(response.status_code, 302)

        redirect = urlsplit(response["Location"])
        params = parse_qs(redirect.query)

        self.assertEqual(redirect.scheme, "https")
        self.assertEqual(redirect.netloc, "github.com")
        self.assertEqual(
            redirect.path,
            "/login/oauth/authorize",
        )

        self.assertEqual(
            params["code_challenge_method"],
            ["S256"],
        )

        flow = self.client.session[OAUTH_SESSION_KEY]

        self.assertEqual(
            params["state"][0],
            flow["state"],
        )

        self.assertEqual(
            params["code_challenge"][0],
            create_code_challenge(flow["code_verifier"]),
        )

        self.assertNotIn("client_secret", params)
        self.assertNotIn("code_verifier", params)

    def test_callback_without_session_is_rejected(self):
        response = self.complete_oauth("invalid-state")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(GitHubAccount.objects.count(), 0)

    @patch("learning.oauth_service.requests.post")
    def test_invalid_state_is_rejected(self, mock_post):
        self.start_oauth()

        response = self.complete_oauth("wrong-state")

        self.assertEqual(response.status_code, 400)
        mock_post.assert_not_called()

    @patch("learning.oauth_service.requests.post")
    def test_expired_state_is_rejected(self, mock_post):
        state = self.start_oauth()

        session = self.client.session

        flow = session[OAUTH_SESSION_KEY]
        flow["created_at"] = time.time() - 601

        session[OAUTH_SESSION_KEY] = flow
        session.save()

        response = self.complete_oauth(state)

        self.assertEqual(response.status_code, 400)
        mock_post.assert_not_called()

    @patch("learning.oauth_service.requests.get")
    @patch("learning.oauth_service.requests.post")
    def test_successful_oauth_creates_student_and_jwt(
        self,
        mock_post,
        mock_get,
    ):
        self.mock_provider(mock_post, mock_get)

        state = self.start_oauth()

        verifier = self.client.session[OAUTH_SESSION_KEY]["code_verifier"]

        response = self.complete_oauth(state)

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertEqual(data["provider"], "github")
        self.assertEqual(data["user"]["role"], "Student")

        self.assertIn("access", data)
        self.assertIn("refresh", data)

        account = GitHubAccount.objects.get(github_id=123456789)

        self.assertFalse(account.user.has_usable_password())

        self.assertFalse(account.user.is_superuser)
        self.assertFalse(account.user.is_staff)

        self.assertEqual(
            get_user_role(account.user),
            "Student",
        )

        self.assertEqual(
            mock_post.call_args.kwargs["data"]["code_verifier"],
            verifier,
        )

        self.assertIn(
            "no-store",
            response.headers.get("Cache-Control", ""),
        )

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {data['access']}")

        profile = self.client.get("/api/auth/me/")

        self.assertEqual(profile.status_code, 200)
        self.assertEqual(
            profile.data["id"],
            account.user.pk,
        )
        self.assertEqual(
            profile.data["role"],
            "Student",
        )

    @patch("learning.oauth_service.requests.get")
    @patch("learning.oauth_service.requests.post")
    def test_repeated_login_uses_existing_account(
        self,
        mock_post,
        mock_get,
    ):
        self.mock_provider(mock_post, mock_get)

        first = self.complete_oauth(self.start_oauth())

        second = self.complete_oauth(self.start_oauth())

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)

        self.assertEqual(
            first.json()["user"]["id"],
            second.json()["user"]["id"],
        )

        self.assertEqual(
            GitHubAccount.objects.count(),
            1,
        )

    @patch("learning.oauth_service.requests.get")
    @patch("learning.oauth_service.requests.post")
    def test_oauth_state_cannot_be_reused(
        self,
        mock_post,
        mock_get,
    ):
        self.mock_provider(mock_post, mock_get)

        state = self.start_oauth()

        first = self.complete_oauth(state)
        second = self.complete_oauth(state)

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 400)

        mock_post.assert_called_once()

    @patch("learning.oauth_service.requests.get")
    @patch("learning.oauth_service.requests.post")
    def test_inactive_user_cannot_login(
        self,
        mock_post,
        mock_get,
    ):
        self.mock_provider(mock_post, mock_get)

        user = User.objects.create_user(
            username="inactive_oauth_user",
            is_active=False,
        )

        GitHubAccount.objects.create(
            user=user,
            github_id=123456789,
            github_username="github_test_student",
        )

        response = self.complete_oauth(self.start_oauth())

        self.assertEqual(response.status_code, 403)
        self.assertNotIn("access", response.json())

    @patch("learning.oauth_service.requests.post")
    def test_provider_error_does_not_expose_details(
        self,
        mock_post,
    ):
        mock_post.side_effect = requests.Timeout("internal-test-secret")

        response = self.complete_oauth(self.start_oauth())

        self.assertEqual(response.status_code, 502)

        self.assertNotIn(
            "internal-test-secret",
            response.content.decode("utf-8"),
        )

    @override_settings(GITHUB_CLIENT_SECRET="")
    def test_missing_oauth_configuration(self):
        response = self.client.get(self.login_url)

        self.assertEqual(response.status_code, 503)
