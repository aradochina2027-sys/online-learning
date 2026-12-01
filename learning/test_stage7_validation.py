from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Course, Lesson

User = get_user_model()


class Stage7ValidationTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        cls.teacher = User.objects.create_user(
            username="validation_teacher",
            password="TestValidation2026!",
        )

        cls.teacher.groups.add(Group.objects.get(name="Teacher"))

        cls.course = Course.objects.create(
            title="Validation Course",
            teacher=cls.teacher,
        )

        cls.lesson = Lesson.objects.create(
            course=cls.course,
            title="Validation Lesson",
        )

    def setUp(self):
        access = RefreshToken.for_user(self.teacher).access_token

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

    def upload_pdf(self, file):
        return self.client.post(
            "/api/lessons/",
            {
                "course": self.course.pk,
                "title": "PDF Validation Lesson",
                "pdf_file": file,
            },
            format="multipart",
        )

    def test_json_request_size_limit(self):
        response = self.client.post(
            "/api/courses/",
            data=b"x" * (settings.MAX_JSON_REQUEST_SIZE + 1),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 413)

        self.assertEqual(
            response.json()["type"],
            "request_too_large",
        )

    def test_multipart_request_size_limit(self):
        file = SimpleUploadedFile(
            "large.pdf",
            b"%PDF-" + b"x" * settings.MAX_MULTIPART_REQUEST_SIZE,
            content_type="application/pdf",
        )

        response = self.upload_pdf(file)

        self.assertEqual(response.status_code, 413)

    def test_pdf_file_size_limit(self):
        file = SimpleUploadedFile(
            "large.pdf",
            b"%PDF-" + b"x" * settings.MAX_UPLOAD_SIZE,
            content_type="application/pdf",
        )

        response = self.upload_pdf(file)

        self.assertEqual(response.status_code, 400)

        self.assertIn(
            "pdf_file",
            response.json()["errors"],
        )

    def test_fake_pdf_signature_is_rejected(self):
        file = SimpleUploadedFile(
            "fake.pdf",
            b"This is not a PDF file.",
            content_type="application/pdf",
        )

        response = self.upload_pdf(file)

        self.assertEqual(response.status_code, 400)

    def test_wrong_pdf_mime_type_is_rejected(self):
        file = SimpleUploadedFile(
            "document.pdf",
            b"%PDF-1.4 test document",
            content_type="text/plain",
        )

        response = self.upload_pdf(file)

        self.assertEqual(response.status_code, 400)

    def test_wrong_file_extension_is_rejected(self):
        file = SimpleUploadedFile(
            "document.txt",
            b"%PDF-1.4 test document",
            content_type="application/pdf",
        )

        response = self.upload_pdf(file)

        self.assertEqual(response.status_code, 400)

    def test_course_description_length_limit(self):
        response = self.client.post(
            "/api/courses/",
            {
                "title": "Long Description Course",
                "teacher": self.teacher.pk,
                "description": "x" * (settings.MAX_COURSE_DESCRIPTION_LENGTH + 1),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.assertIn(
            "description",
            response.json()["errors"],
        )

    def test_lesson_content_length_limit(self):
        response = self.client.post(
            "/api/lessons/",
            {
                "course": self.course.pk,
                "title": "Long Content Lesson",
                "content": "x" * (settings.MAX_LESSON_CONTENT_LENGTH + 1),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_mass_assignment_create_is_rejected(self):
        response = self.client.post(
            "/api/courses/",
            {
                "id": 99999,
                "title": "Mass Assignment Course",
                "teacher": self.teacher.pk,
                "is_superuser": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.assertFalse(Course.objects.filter(title="Mass Assignment Course").exists())

    def test_mass_assignment_update_is_rejected(self):
        original_id = self.course.pk

        response = self.client.patch(
            f"/api/courses/{original_id}/",
            {
                "id": 99999,
                "created_at": "2020-01-01T00:00:00Z",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.assertTrue(Course.objects.filter(pk=original_id).exists())

        self.assertFalse(Course.objects.filter(pk=99999).exists())

    def test_invalid_json_returns_safe_error(self):
        response = self.client.post(
            "/api/courses/",
            data=b'{"title":',
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            response.json()["type"],
            "validation_error",
        )

        self.assertEqual(
            response.json()["errors"],
            {},
        )

    @patch("learning.views.CourseViewSet.get_queryset")
    def test_internal_error_does_not_expose_details(
        self,
        mock_queryset,
    ):
        mock_queryset.side_effect = RuntimeError("confidential-internal-information")

        response = self.client.get("/api/courses/")

        self.assertEqual(response.status_code, 500)

        self.assertEqual(
            response.json()["type"],
            "internal_server_error",
        )

        self.assertNotIn(
            "confidential-internal-information",
            response.content.decode("utf-8"),
        )

    def test_multiple_files_are_rejected(self):
        files = [
            SimpleUploadedFile(
                "first.pdf",
                b"%PDF-1.4 first",
                content_type="application/pdf",
            ),
            SimpleUploadedFile(
                "second.pdf",
                b"%PDF-1.4 second",
                content_type="application/pdf",
            ),
        ]

        response = self.client.post(
            "/api/lessons/",
            {
                "course": self.course.pk,
                "title": "Multiple Files Lesson",
                "pdf_file": files,
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 400)

    def test_pdf_with_valid_signature_is_accepted(self):
        file = SimpleUploadedFile(
            "valid.pdf",
            b"%PDF-1.4\nTest document\n%%EOF",
            content_type="application/pdf",
        )

        with (
            TemporaryDirectory() as directory,
            override_settings(MEDIA_ROOT=directory),
        ):
            response = self.upload_pdf(file)

            self.assertEqual(response.status_code, 201)

            self.assertTrue(
                Lesson.objects.filter(title="PDF Validation Lesson").exists()
            )
