import logging
import re


class OAuthSecretFilter(logging.Filter):
    pattern = re.compile(r'(/api/auth/github/(?:login|callback)/)\?[^"\s]*')

    def filter(self, record):
        message = record.getMessage()

        redacted = self.pattern.sub(
            r"\1?[REDACTED]",
            message,
        )

        if redacted != message:
            record.msg = redacted
            record.args = ()

        return True
