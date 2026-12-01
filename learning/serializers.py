from pathlib import Path

from django.conf import settings
from rest_framework import serializers

from .models import Course, Lesson


class StrictFieldsMixin:
    """Захист від передачі недозволених полів."""

    def to_internal_value(self, data):
        if hasattr(data, "keys"):
            allowed_fields = {
                name for name, field in self.fields.items() if not field.read_only
            }

            invalid_fields = set(data.keys()) - allowed_fields

            if invalid_fields:
                raise serializers.ValidationError(
                    {"fields": ("Запит містить недозволені " "або невідомі поля.")}
                )

        return super().to_internal_value(data)


class LessonSerializer(
    StrictFieldsMixin,
    serializers.ModelSerializer,
):
    class Meta:
        model = Lesson

        fields = [
            "id",
            "course",
            "title",
            "content",
            "video_url",
            "pdf_file",
        ]

        read_only_fields = [
            "id",
        ]

    def validate_title(self, value):
        value = value.strip()

        if len(value) < 3:
            raise serializers.ValidationError(
                "Назва уроку повинна містити мінімум 3 символи."
            )

        return value

    def validate_content(self, value):
        if len(value) > settings.MAX_LESSON_CONTENT_LENGTH:
            raise serializers.ValidationError(
                "Вміст уроку перевищує допустиму довжину."
            )

        return value

    def validate_pdf_file(self, value):
        if value is None:
            return value

        if value.size > settings.MAX_UPLOAD_SIZE:
            raise serializers.ValidationError(
                "Розмір PDF-файлу не повинен перевищувати 5 МБ."
            )

        if value.size == 0:
            raise serializers.ValidationError("Завантажений файл порожній.")

        extension = Path(value.name).suffix.lower()

        if extension != ".pdf":
            raise serializers.ValidationError(
                "Дозволено завантажувати тільки PDF-файли."
            )

        content_type = getattr(value, "content_type", None)

        if content_type != "application/pdf":
            raise serializers.ValidationError("Файл повинен мати тип application/pdf.")

        try:
            value.seek(0)
            signature = value.read(5)
            value.seek(0)

        except (OSError, ValueError):
            raise serializers.ValidationError(
                "Не вдалося перевірити завантажений файл."
            ) from None

        if signature != b"%PDF-":
            raise serializers.ValidationError("Вміст файлу не відповідає формату PDF.")

        return value


class CourseSerializer(
    StrictFieldsMixin,
    serializers.ModelSerializer,
):
    lessons = LessonSerializer(
        many=True,
        read_only=True,
    )

    teacher_name = serializers.CharField(
        source="teacher.username",
        read_only=True,
    )

    class Meta:
        model = Course

        fields = [
            "id",
            "title",
            "description",
            "teacher",
            "teacher_name",
            "created_at",
            "lessons",
        ]

        read_only_fields = [
            "id",
            "created_at",
            "teacher_name",
            "lessons",
        ]

    def validate_title(self, value):
        value = value.strip()

        if len(value) < 3:
            raise serializers.ValidationError(
                "Назва курсу повинна містити мінімум 3 символи."
            )

        return value

    def validate_description(self, value):
        if len(value) > settings.MAX_COURSE_DESCRIPTION_LENGTH:
            raise serializers.ValidationError("Опис курсу перевищує допустиму довжину.")

        return value
