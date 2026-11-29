from django.db import migrations


def create_roles(apps, schema_editor):
    Group = apps.get_model("auth", "Group")

    for role in ("Student", "Teacher", "Admin"):
        Group.objects.using(schema_editor.connection.alias).get_or_create(name=role)


class Migration(migrations.Migration):
    dependencies = [
        ("learning", "0003_course_idx_course_title"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RunPython(
            create_roles,
            migrations.RunPython.noop,
        ),
    ]
