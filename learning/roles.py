from django.contrib.auth.models import Group

ROLE_STUDENT = "Student"
ROLE_TEACHER = "Teacher"
ROLE_ADMIN = "Admin"

ROLES = (
    ROLE_STUDENT,
    ROLE_TEACHER,
    ROLE_ADMIN,
)


def has_role(user, role):
    if not user.is_authenticated or not user.is_active:
        return False

    return user.groups.filter(name=role).exists()


def is_admin(user):
    if not user.is_authenticated or not user.is_active:
        return False

    return user.is_superuser or has_role(user, ROLE_ADMIN)


def is_teacher(user):
    return has_role(user, ROLE_TEACHER)


def is_student(user):
    return has_role(user, ROLE_STUDENT)


def get_user_role(user):
    if not user.is_authenticated or not user.is_active:
        return "Guest"

    if is_admin(user):
        return ROLE_ADMIN

    if is_teacher(user):
        return ROLE_TEACHER

    if is_student(user):
        return ROLE_STUDENT

    return "Unassigned"


def assign_student_role(user):
    group, _ = Group.objects.get_or_create(
        name=ROLE_STUDENT,
    )
    user.groups.add(group)
