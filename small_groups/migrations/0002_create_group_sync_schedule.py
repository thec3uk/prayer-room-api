from django.db import migrations


def create_schedule(apps, schema_editor):
    CrontabSchedule = apps.get_model("django_celery_beat", "CrontabSchedule")
    PeriodicTask = apps.get_model("django_celery_beat", "PeriodicTask")

    nightly_schedule, _ = CrontabSchedule.objects.get_or_create(
        minute="0",
        hour="2",
        day_of_week="*",
        day_of_month="*",
        month_of_year="*",
        timezone="UTC",
    )

    PeriodicTask.objects.update_or_create(
        name="churchsuite-group-sync-nightly",
        defaults={
            "task": "small_groups.tasks.sync_all_churchsuite_groups",
            "crontab": nightly_schedule,
            "enabled": True,
        },
    )


def reverse_schedule(apps, schema_editor):
    PeriodicTask = apps.get_model("django_celery_beat", "PeriodicTask")
    PeriodicTask.objects.filter(name="churchsuite-group-sync-nightly").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("small_groups", "0001_initial"),
        ("django_celery_beat", "0019_alter_periodictasks_options"),
    ]

    operations = [
        migrations.RunPython(create_schedule, reverse_schedule),
    ]
