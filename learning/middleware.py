from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.http import JsonResponse


class RequestSizeLimitMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    @staticmethod
    def error_response(message, status_code):
        return JsonResponse(
            {
                "type": (
                    "request_too_large" if status_code == 413 else "invalid_request"
                ),
                "title": ("Payload Too Large" if status_code == 413 else "Bad Request"),
                "status": status_code,
                "detail": message,
            },
            status=status_code,
        )

    def __call__(self, request):
        if not request.path.startswith("/api/"):
            return self.get_response(request)

        content_type = (request.content_type or "").lower()

        if content_type == "multipart/form-data":
            limit = settings.MAX_MULTIPART_REQUEST_SIZE
        else:
            limit = settings.MAX_JSON_REQUEST_SIZE

        raw_length = request.META.get("CONTENT_LENGTH")

        if raw_length:
            try:
                content_length = int(raw_length)

                if content_length < 0:
                    raise ValueError

            except (ValueError, TypeError):
                return self.error_response(
                    "Некоректний розмір запиту.",
                    400,
                )

            if content_length > limit:
                return self.error_response(
                    "Перевищено допустимий розмір запиту.",
                    413,
                )

        try:
            if len(request.body) > limit:
                return self.error_response(
                    "Перевищено допустимий розмір запиту.",
                    413,
                )

        except RequestDataTooBig:
            return self.error_response(
                "Перевищено допустимий розмір запиту.",
                413,
            )

        return self.get_response(request)
