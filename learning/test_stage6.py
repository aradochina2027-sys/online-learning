from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .models import BackgroundTask, Course, Lesson

User = get_user_model()


class RBACSecurityTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        cls.student = User.objects.create_user(
            username="security_student",
            password="StudentSecurity2026!",
        )

        cls.teacher = User.objects.create_user(
            username="security_teacher",
            password="TeacherSecurity2026!",
        )

        cls.other_teacher = User.objects.create_user(
            username="other_teacher",
            password="OtherTeacher2026!",
        )

        cls.admin = User.objects.create_user(
            username="security_admin",
            password="AdminSecurity2026!",
        )

        student_group = Group.objects.get(name="Student")
        teacher_group = Group.objects.get(name="Teacher")
        admin_group = Group.objects.get(name="Admin")

        cls.student.groups.add(student_group)
        cls.teacher.groups.add(teacher_group)
        cls.other_teacher.groups.add(teacher_group)
        cls.admin.groups.add(admin_group)

        cls.course = Course.objects.create(
            title="Python Security Course",
            description="Own course",
            teacher=cls.teacher,
        )

        cls.other_course = Course.objects.create(
            title="Other Security Course",
            description="Another teacher course",
            teacher=cls.other_teacher,
        )

        cls.lesson = Lesson.objects.create(
            course=cls.course,
            title="Own Lesson",
            content="Lesson content",
        )

        cls.other_lesson = Lesson.objects.create(
            course=cls.other_course,
            title="Foreign Lesson",
            content="Foreign content",
        )

        cls.task = BackgroundTask.objects.create(
            status=BackgroundTask.Status.COMPLETED,
            result={"total_courses": 2},
        )

    def authenticate(self, user):
        access = RefreshToken.for_user(user).access_token

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

    def test_guest_can_read_courses_and_lessons(self):
        for url in ("/api/courses/", "/api/lessons/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)

    def test_guest_cannot_create_course(self):
        response = self.client.post(
            "/api/courses/",
            {
                "title": "Unauthorized Course",
                "teacher": self.teacher.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            response.data["type"],
            "authentication_error",
        )

    def test_invalid_jwt_returns_401(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer invalid-token")

        response = self.client.get("/api/auth/me/")

        self.assertEqual(response.status_code, 401)

    def test_registration_assigns_student_role(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "username": "registered_security_student",
                "password": "LearningSecurity2026!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["role"], "Student")

        user = User.objects.get(username="registered_security_student")

        self.assertTrue(user.groups.filter(name="Student").exists())

    def test_registration_cannot_escalate_privileges(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "username": "escalation_test",
                "password": "SafeLearning2026!",
                "role": "Admin",
                "is_staff": True,
                "is_superuser": True,
                "groups": [Group.objects.get(name="Admin").pk],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        user = User.objects.get(username="escalation_test")

        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.groups.filter(name="Admin").exists())
        self.assertEqual(response.data["role"], "Student")

    def test_student_can_read_courses(self):
        self.authenticate(self.student)

        response = self.client.get("/api/courses/")

        self.assertEqual(response.status_code, 200)

    def test_student_cannot_create_course(self):
        self.authenticate(self.student)

        response = self.client.post(
            "/api/courses/",
            {
                "title": "Forbidden Course",
                "teacher": self.student.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.data["type"],
            "permission_denied",
        )

    def test_student_cannot_modify_course(self):
        self.authenticate(self.student)

        response = self.client.patch(
            f"/api/courses/{self.course.pk}/",
            {"title": "Modified Course"},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

        self.course.refresh_from_db()

        self.assertEqual(
            self.course.title,
            "Python Security Course",
        )

    def test_student_cannot_delete_lesson(self):
        self.authenticate(self.student)

        response = self.client.delete(f"/api/lessons/{self.lesson.pk}/")

        self.assertEqual(response.status_code, 403)
        self.assertTrue(Lesson.objects.filter(pk=self.lesson.pk).exists())

    def test_teacher_can_create_own_course(self):
        self.authenticate(self.teacher)

        response = self.client.post(
            "/api/courses/",
            {
                "title": "New Teacher Course",
                "teacher": self.teacher.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        course = Course.objects.get(title="New Teacher Course")

        self.assertEqual(course.teacher_id, self.teacher.pk)

    def test_teacher_cannot_create_course_for_other_user(self):
        self.authenticate(self.teacher)

        response = self.client.post(
            "/api/courses/",
            {
                "title": "Forbidden Foreign Course",
                "teacher": self.other_teacher.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            Course.objects.filter(title="Forbidden Foreign Course").exists()
        )

    def test_teacher_can_update_own_course(self):
        self.authenticate(self.teacher)

        response = self.client.patch(
            f"/api/courses/{self.course.pk}/",
            {"title": "Updated Own Course"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.course.refresh_from_db()

        self.assertEqual(
            self.course.title,
            "Updated Own Course",
        )

    def test_teacher_cannot_update_foreign_course(self):
        self.authenticate(self.teacher)

        response = self.client.patch(
            f"/api/courses/{self.other_course.pk}/",
            {"title": "Forbidden Update"},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_teacher_cannot_delete_foreign_course(self):
        self.authenticate(self.teacher)

        response = self.client.delete(f"/api/courses/{self.other_course.pk}/")

        self.assertEqual(response.status_code, 403)

    def test_teacher_cannot_transfer_course_ownership(self):
        self.authenticate(self.teacher)

        response = self.client.patch(
            f"/api/courses/{self.course.pk}/",
            {"teacher": self.other_teacher.pk},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

        self.course.refresh_from_db()
        self.assertEqual(
            self.course.teacher_id,
            self.teacher.pk,
        )

    def test_teacher_can_create_own_lesson(self):
        self.authenticate(self.teacher)

        response = self.client.post(
            "/api/lessons/",
            {
                "course": self.course.pk,
                "title": "New Own Lesson",
                "content": "Allowed content",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)

    def test_teacher_cannot_create_foreign_lesson(self):
        self.authenticate(self.teacher)

        response = self.client.post(
            "/api/lessons/",
            {
                "course": self.other_course.pk,
                "title": "Forbidden Lesson",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_teacher_cannot_update_foreign_lesson(self):
        self.authenticate(self.teacher)

        response = self.client.patch(
            f"/api/lessons/{self.other_lesson.pk}/",
            {"title": "Forbidden Update"},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_teacher_cannot_move_lesson_to_foreign_course(self):
        self.authenticate(self.teacher)

        response = self.client.patch(
            f"/api/lessons/{self.lesson.pk}/",
            {"course": self.other_course.pk},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

        self.lesson.refresh_from_db()
        self.assertEqual(
            self.lesson.course_id,
            self.course.pk,
        )

    def test_teacher_can_delete_own_lesson(self):
        self.authenticate(self.teacher)

        response = self.client.delete(f"/api/lessons/{self.lesson.pk}/")

        self.assertEqual(response.status_code, 204)

        self.assertFalse(Lesson.objects.filter(pk=self.lesson.pk).exists())

    def test_admin_can_update_any_course(self):
        self.authenticate(self.admin)

        response = self.client.patch(
            f"/api/courses/{self.other_course.pk}/",
            {"title": "Admin Updated Course"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

    def test_non_admin_cannot_access_reports(self):
        for user in (self.student, self.teacher):
            with self.subTest(user=user.username):
                self.authenticate(user)

                create_response = self.client.post("/api/tasks/reports/")

                get_response = self.client.get(f"/api/tasks/{self.task.pk}/")

                self.assertEqual(create_response.status_code, 403)
                self.assertEqual(get_response.status_code, 403)

    def test_admin_can_read_background_report(self):
        self.authenticate(self.admin)

        response = self.client.get(f"/api/tasks/{self.task.pk}/")

        self.assertEqual(response.status_code, 200)

    def test_jwt_api_does_not_require_csrf_cookie(self):
        self.client = APIClient(enforce_csrf_checks=True)

        self.authenticate(self.teacher)

        response = self.client.post(
            "/api/courses/",
            {
                "title": "JWT Without CSRF Cookie",
                "teacher": self.teacher.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)


@override_settings(
    CORS_ALLOWED_ORIGINS=["http://localhost:5173"],
    CORS_ALLOW_ALL_ORIGINS=False,
    CORS_ALLOW_CREDENTIALS=False,
)
class WebSecurityTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        cls.teacher = User.objects.create_user(
            username="web_security_teacher",
            password="WebSecurity2026!",
        )

        cls.course = Course.objects.create(
            title="Web Security Course",
            teacher=cls.teacher,
        )

    def test_cors_allowed_origin(self):
        response = self.client.get(
            "/api/courses/",
            HTTP_ORIGIN="http://localhost:5173",
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.headers.get("Access-Control-Allow-Origin"),
            "http://localhost:5173",
        )

        self.assertNotIn(
            "Access-Control-Allow-Credentials",
            response.headers,
        )

    def test_cors_forbidden_origin(self):
        response = self.client.get(
            "/api/courses/",
            HTTP_ORIGIN="https://untrusted.example",
        )

        self.assertNotIn(
            "Access-Control-Allow-Origin",
            response.headers,
        )

    def test_cors_preflight_request(self):
        response = self.client.options(
            "/api/courses/",
            HTTP_ORIGIN="http://localhost:5173",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS=("authorization,content-type"),
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.headers.get("Access-Control-Allow-Origin"),
            "http://localhost:5173",
        )

        self.assertIn(
            "POST",
            response.headers.get("Access-Control-Allow-Methods", ""),
        )

        self.assertIn(
            "authorization",
            response.headers.get("Access-Control-Allow-Headers", "").lower(),
        )

    def test_admin_login_requires_csrf(self):
        client = APIClient(enforce_csrf_checks=True)

        response = client.post(
            "/admin/login/",
            {
                "username": "test",
                "password": "test",
            },
        )

        self.assertEqual(response.status_code, 403)

    def test_sql_injection_search_is_safe(self):
        response = self.client.get(
            "/api/courses/",
            {"search": "' OR 1=1 --"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)
        self.assertEqual(Course.objects.count(), 1)

    def test_xss_payload_returned_as_json_data(self):
        payload = "<script>alert('XSS')</script>"

        self.course.description = payload

        self.course.save(update_fields=["description"])

        response = self.client.get(f"/api/courses/{self.course.pk}/")

        self.assertEqual(response.status_code, 200)

        self.assertIn(
            "application/json",
            response.headers.get("Content-Type", ""),
        )

        self.assertEqual(
            response.json()["description"],
            payload,
        )

        self.assertEqual(
            response.headers.get("X-Content-Type-Options"),
            "nosniff",
        )

    def test_security_headers(self):
        response = self.client.get("/api/courses/")

        self.assertEqual(
            response.headers.get("X-Frame-Options"),
            "DENY",
        )

        self.assertEqual(
            response.headers.get("X-Content-Type-Options"),
            "nosniff",
        )

        self.assertEqual(
            response.headers.get("Referrer-Policy"),
            "strict-origin-when-cross-origin",
        )

        self.assertEqual(
            response.headers.get("Cross-Origin-Opener-Policy"),
            "same-origin",
        )

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_http_redirects_to_https(self):
        response = self.client.get("/api/courses/")

        self.assertEqual(response.status_code, 301)

        self.assertTrue(response["Location"].startswith("https://"))

    @override_settings(SECURE_HSTS_SECONDS=3600)
    def test_https_hsts_header(self):
        response = self.client.get(
            "/api/courses/",
            secure=True,
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.headers.get("Strict-Transport-Security"),
            "max-age=3600",
        )
