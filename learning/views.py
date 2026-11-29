from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import (
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)
from rest_framework import (
    filters,
    parsers,
    serializers,
    status,
    viewsets,
)
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from .models import BackgroundTask, Course, Lesson
from .permissions import (
    IsAdminRole,
    IsTeacherOrAdminOrReadOnly,
)
from .roles import is_admin
from .serializers import CourseSerializer, LessonSerializer
from .tasks import start_courses_report


@extend_schema_view(
    list=extend_schema(
        summary="Отримати список курсів",
        description=(
            "Повертає список навчальних курсів. "
            "Підтримує фільтрацію, пошук, "
            "сортування та пагінацію."
        ),
    ),
    retrieve=extend_schema(
        summary="Отримати курс",
        description="Повертає інформацію про курс за його ID.",
    ),
    create=extend_schema(
        summary="Створити курс",
        description=(
            "Доступно викладачам та адміністраторам. "
            "Викладач може створювати лише власні курси."
        ),
    ),
    update=extend_schema(
        summary="Оновити курс",
        description=(
            "Викладач може оновлювати власні курси. "
            "Адміністратор може оновлювати всі курси."
        ),
    ),
    partial_update=extend_schema(
        summary="Частково оновити курс",
        description="Потребує відповідної ролі та прав власника.",
    ),
    destroy=extend_schema(
        summary="Видалити курс",
        description="Доступно власнику-викладачу або адміністратору.",
    ),
)
class CourseViewSet(viewsets.ModelViewSet):
    serializer_class = CourseSerializer
    permission_classes = [IsTeacherOrAdminOrReadOnly]

    queryset = (
        Course.objects.select_related("teacher").prefetch_related("lessons").all()
    )

    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]

    filterset_fields = ["teacher"]

    search_fields = [
        "title",
        "description",
        "teacher__username",
    ]

    ordering_fields = [
        "id",
        "title",
        "created_at",
    ]

    ordering = ["id"]

    def perform_create(self, serializer):
        user = self.request.user

        if is_admin(user):
            serializer.save()
            return

        teacher = serializer.validated_data["teacher"]

        if teacher.pk != user.pk:
            raise PermissionDenied(
                "Викладач може створювати курси лише від свого імені."
            )

        serializer.save(teacher=user)

    def perform_update(self, serializer):
        user = self.request.user

        if is_admin(user):
            serializer.save()
            return

        teacher = serializer.validated_data.get(
            "teacher",
            serializer.instance.teacher,
        )

        if teacher.pk != user.pk:
            raise PermissionDenied("Заборонено передавати курс іншому викладачеві.")

        serializer.save(teacher=user)


@extend_schema_view(
    list=extend_schema(
        summary="Отримати список уроків",
        description=(
            "Повертає список уроків. "
            "Підтримує фільтрацію, пошук, "
            "сортування та пагінацію."
        ),
    ),
    retrieve=extend_schema(
        summary="Отримати урок",
        description="Повертає інформацію про урок за його ID.",
    ),
    create=extend_schema(
        summary="Створити урок",
        description=(
            "Викладач може створювати уроки власних курсів. "
            "Підтримує завантаження PDF-файлу."
        ),
    ),
    update=extend_schema(
        summary="Оновити урок",
        description="Потребує відповідної ролі та прав власника курсу.",
    ),
    partial_update=extend_schema(
        summary="Частково оновити урок",
        description="Потребує відповідної ролі та прав власника курсу.",
    ),
    destroy=extend_schema(
        summary="Видалити урок",
        description="Доступно власнику курсу або адміністратору.",
    ),
)
class LessonViewSet(viewsets.ModelViewSet):
    serializer_class = LessonSerializer
    permission_classes = [IsTeacherOrAdminOrReadOnly]

    parser_classes = [
        parsers.MultiPartParser,
        parsers.FormParser,
        parsers.JSONParser,
    ]

    queryset = Lesson.objects.select_related(
        "course",
        "course__teacher",
    ).all()

    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]

    filterset_fields = ["course"]

    search_fields = [
        "title",
        "content",
    ]

    ordering_fields = [
        "id",
        "title",
    ]

    ordering = ["id"]

    def perform_create(self, serializer):
        user = self.request.user
        course = serializer.validated_data["course"]

        if not is_admin(user) and course.teacher_id != user.pk:
            raise PermissionDenied(
                "Викладач може створювати уроки лише у власних курсах."
            )

        serializer.save()

    def perform_update(self, serializer):
        user = self.request.user

        course = serializer.validated_data.get(
            "course",
            serializer.instance.course,
        )

        if not is_admin(user) and course.teacher_id != user.pk:
            raise PermissionDenied("Заборонено переносити урок до чужого курсу.")

        serializer.save()


class BackgroundTaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = BackgroundTask
        fields = [
            "id",
            "status",
            "result",
            "error",
            "created_at",
            "started_at",
            "finished_at",
        ]
        read_only_fields = fields


class TaskAcceptedSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    status = serializers.CharField(read_only=True)


@extend_schema(
    summary="Запустити фонову генерацію звіту",
    description=(
        "Доступно лише адміністратору. "
        "Повертає HTTP 202, не очікуючи завершення генерації."
    ),
    request=None,
    responses={
        202: TaskAcceptedSerializer,
        401: OpenApiResponse(description="Необхідна автентифікація"),
        403: OpenApiResponse(description="Недостатньо прав доступу"),
        503: OpenApiResponse(description="Фоновий виконавець недоступний"),
    },
    tags=["Фонові задачі"],
)
@api_view(["POST"])
@permission_classes([IsAdminRole])
def create_courses_report(request):
    task = start_courses_report()

    if task.status == BackgroundTask.Status.FAILED:
        return Response(
            {
                "id": str(task.id),
                "status": task.status,
                "error": task.error,
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    return Response(
        {
            "id": str(task.id),
            "status": task.status,
        },
        status=status.HTTP_202_ACCEPTED,
    )


@extend_schema(
    summary="Перевірити статус фонової задачі",
    description=(
        "Доступно лише адміністратору. " "Повертає статус та результат фонової задачі."
    ),
    responses={
        200: BackgroundTaskSerializer,
        401: OpenApiResponse(description="Необхідна автентифікація"),
        403: OpenApiResponse(description="Недостатньо прав доступу"),
    },
    tags=["Фонові задачі"],
)
@api_view(["GET"])
@permission_classes([IsAdminRole])
def get_background_task(request, task_id):
    task = get_object_or_404(
        BackgroundTask,
        id=task_id,
    )

    serializer = BackgroundTaskSerializer(task)
    return Response(serializer.data)
