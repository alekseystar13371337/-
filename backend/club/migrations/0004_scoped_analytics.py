from django.db import migrations, models
import django.db.models.deletion


def preserve_platform_reports(apps, schema_editor):
    Integration = apps.get_model("club", "Integration")
    ReportSnapshot = apps.get_model("club", "ReportSnapshot")
    database = schema_editor.connection.alias
    snapshots = ReportSnapshot.objects.using(database)
    if snapshots.exists():
        platform, _ = Integration.objects.using(database).get_or_create(club_id=None)
        snapshots.update(integration_id=platform.pk)


class Migration(migrations.Migration):
    dependencies = [("club", "0003_client_signup")]

    operations = [
        migrations.AddField(
            model_name="integration",
            name="club",
            field=models.OneToOneField(null=True, on_delete=django.db.models.deletion.CASCADE, to="club.club"),
        ),
        migrations.AddConstraint(
            model_name="integration",
            constraint=models.UniqueConstraint(models.Value(1), condition=models.Q(club__isnull=True), name="one_platform_integration"),
        ),
        migrations.AddField(
            model_name="reportsnapshot",
            name="integration",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, related_name="reports", to="club.integration"),
        ),
        migrations.RunPython(preserve_platform_reports),
        migrations.AlterField(
            model_name="reportsnapshot",
            name="integration",
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="reports", to="club.integration"),
        ),
        migrations.RemoveConstraint(model_name="reportsnapshot", name="one_report_per_source_and_period"),
        migrations.AddConstraint(
            model_name="reportsnapshot",
            constraint=models.UniqueConstraint(fields=["integration", "source", "start", "end"], name="one_report_per_integration_period"),
        ),
    ]
