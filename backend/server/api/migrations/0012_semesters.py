import datetime
import uuid

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


def current_semester(apps, schema_editor):
  """Puts everything that already exists into the semester running today."""
  Semester = apps.get_model("api", "Semester")
  if Semester.objects.exists():
    return
  today = django.utils.timezone.localdate()
  y = today.year
  if today.month >= 8:
    year, term, start, end = f"{y}-{y + 1}", "1ST", datetime.date(y, 8, 1), datetime.date(y, 12, 31)
  elif today.month <= 5:
    year, term, start, end = f"{y - 1}-{y}", "2ND", datetime.date(y, 1, 1), datetime.date(y, 5, 31)
  else:
    year, term, start, end = f"{y - 1}-{y}", "SUMMER", datetime.date(y, 6, 1), datetime.date(y, 7, 31)
  semester = Semester.objects.create(school_year=year, term=term, start_date=start, end_date=end, is_active=True)
  apps.get_model("api", "Event").objects.filter(semester__isnull=True).update(semester=semester)
  apps.get_model("api", "Requirement").objects.filter(semester__isnull=True).update(semester=semester)
  apps.get_model("api", "ClearanceSetting").objects.filter(semester__isnull=True).update(semester=semester)


class Migration(migrations.Migration):

  dependencies = [
    ("api", "0011_event_times_and_close"),
  ]

  operations = [
    migrations.CreateModel(
      name="Semester",
      fields=[
        ("semester_id", models.UUIDField(default=uuid.uuid4, primary_key=True, serialize=False)),
        ("school_year", models.CharField(max_length=9)),
        ("term", models.CharField(choices=[("1ST", "1st Semester"), ("2ND", "2nd Semester"), ("SUMMER", "Summer")], max_length=10)),
        ("start_date", models.DateField()),
        ("end_date", models.DateField()),
        ("is_active", models.BooleanField(default=False)),
        ("closed_at", models.DateTimeField(blank=True, null=True)),
        ("final_clearance", models.JSONField(blank=True, default=list)),
        ("created_at", models.DateTimeField(default=django.utils.timezone.now)),
      ],
      options={"constraints": [models.UniqueConstraint(fields=("school_year", "term"), name="unique_semester")]},
    ),
    migrations.AddField(model_name="event", name="semester", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="events", to="api.semester")),
    migrations.AddField(model_name="requirement", name="semester", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="requirements", to="api.semester")),
    migrations.AddField(model_name="clearancesetting", name="semester", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="clearance_settings", to="api.semester")),
    migrations.RunPython(current_semester, migrations.RunPython.noop),
  ]
