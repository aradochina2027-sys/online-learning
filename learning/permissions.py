from rest_framework.permissions import SAFE_METHODS, BasePermission

from .roles import is_admin, is_teacher


class IsAdminRole(BasePermission):
    message = "Доступ дозволено лише адміністратору."

    def has_permission(self, request, view):
        return is_admin(request.user)


class IsTeacherOrAdminOrReadOnly(BasePermission):
    message = "Недостатньо прав для виконання цієї операції."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True

        return is_admin(request.user) or is_teacher(request.user)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True

        if is_admin(request.user):
            return True

        if not is_teacher(request.user):
            return False

        if hasattr(obj, "teacher_id"):
            return obj.teacher_id == request.user.pk

        if hasattr(obj, "course"):
            return obj.course.teacher_id == request.user.pk

        return False
