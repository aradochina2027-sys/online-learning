import logging

from django.test import SimpleTestCase

from .logging_filters import OAuthSecretFilter


class OAuthLoggingTests(SimpleTestCase):

    def test_oauth_parameters_are_redacted(self):
        log_filter = OAuthSecretFilter()

        for endpoint in ("login", "callback"):
            with self.subTest(endpoint=endpoint):
                record = logging.LogRecord(
                    name="django.server",
                    level=logging.INFO,
                    pathname="test",
                    lineno=1,
                    msg='"%s" %s %s',
                    args=(
                        (
                            f"GET /api/auth/github/{endpoint}/"
                            "?code=secret-code&state=secret-state "
                            "HTTP/1.1"
                        ),
                        200,
                        100,
                    ),
                    exc_info=None,
                )

                self.assertTrue(log_filter.filter(record))

                message = record.getMessage()

                self.assertNotIn("secret-code", message)
                self.assertNotIn("secret-state", message)
                self.assertIn("[REDACTED]", message)

    def test_regular_request_is_preserved(self):
        log_filter = OAuthSecretFilter()

        message = '"GET /api/courses/?page=1 HTTP/1.1" 200 100'

        record = logging.LogRecord(
            name="django.server",
            level=logging.INFO,
            pathname="test",
            lineno=1,
            msg=message,
            args=(),
            exc_info=None,
        )

        self.assertTrue(log_filter.filter(record))

        self.assertEqual(
            record.getMessage(),
            message,
        )
