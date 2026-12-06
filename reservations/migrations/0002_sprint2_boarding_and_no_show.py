from django.db import migrations, models


class Migration(migrations.Migration):
    """Sprint 2 · 4.4 (boarded_at) and 4.5 (no_show_at). Only the reservations app changes."""

    dependencies = [
        ("reservations", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="reservation",
            name="boarded_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="reservation",
            name="no_show_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddIndex(
            model_name="reservation",
            index=models.Index(fields=["status", "no_show_at"], name="resa_status_noshow_idx"),
        ),
    ]
