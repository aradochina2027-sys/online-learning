import logging

from django.core.exceptions import (
    RequestDataTooBig,
    TooManyFieldsSent,
    TooManyFilesSent,
)
from rest_framework.exceptions import ParseError
from rest_framework.response import Response
from rest_framework.views import exception_handler, set_rollback

logger = logging.getLogger(__name__)


def custom_exception_handler(exc, context):
    if isinstance(exc, RequestDataTooBig):
        set_rollback()

        return Response(
            {
                "type": "request_too_large",
                "title": "Payload Too Large",
                "status": 413,
                "detail": "Перевищено допустимий розмір запиту.",
                "errors": {},
            },
            status=413,
        )

    if isinstance(exc, (TooManyFieldsSent, TooManyFilesSent)):
        set_rollback()

        return Response(
            {
                "type": "validation_error",
                "title": "Bad Request",
                "status": 400,
                "detail": "Перевищено допустиму кількість полів або файлів.",
                "errors": {},
            },
            status=400,
        )

    response = exception_handler(exc, context)

    if response is None:
        set_rollback()

        logger.error(
            "Unhandled API exception: %s",
            type(exc).__name__,
        )

        return Response(
            {
                "type": "internal_server_error",
                "title": "Internal Server Error",
                "status": 500,
                "detail": "Внутрішня помилка сервера.",
                "errors": {},
            },
            status=500,
        )

    status_code = response.status_code

    titles = {
        400: "Bad Request",
        401: "Unauthorized",
        403: "Forbidden",
        404: "Not Found",
        405: "Method Not Allowed",
        413: "Payload Too Large",
        415: "Unsupported Media Type",
        429: "Too Many Requests",
        500: "Internal Server Error",
        502: "Bad Gateway",
        503: "Service Unavailable",
    }

    original_errors = response.data

    if status_code >= 500:
        error_type = "server_error"
        detail = "Сервіс тимчасово недоступний."
        original_errors = {}

    elif isinstance(exc, ParseError):
        error_type = "validation_error"
        detail = "Некоректний формат даних запиту."
        original_errors = {}

    elif status_code == 400:
        error_type = "validation_error"
        detail = "Передані дані містять помилки."

    elif status_code == 401:
        error_type = "authentication_error"
        detail = "Необхідна автентифікація. " "JWT-токен відсутній або недійсний."

    elif status_code == 403:
        error_type = "permission_denied"
        detail = "Недостатньо прав для виконання цієї операції."

    elif status_code == 404:
        error_type = "not_found"
        detail = "Запитаний ресурс не знайдено."

    elif status_code == 413:
        error_type = "request_too_large"
        detail = "Перевищено допустимий розмір запиту."

    else:
        error_type = "api_error"
        detail = "Під час виконання запиту виникла помилка."

    response.data = {
        "type": error_type,
        "title": titles.get(
            status_code,
            "API Error",
        ),
        "status": status_code,
        "detail": detail,
        "errors": original_errors,
    }

    return response
