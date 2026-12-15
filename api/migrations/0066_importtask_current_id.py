from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0065_rename_bhr_sfr_registration_types"),
    ]

    operations = [
        migrations.AddField(
            model_name="importtask",
            name="current_id",
            field=models.CharField(
                blank=True,
                help_text="BRO-ID currently being imported. An interrupted import resumes here.",
                max_length=20,
                null=True,
            ),
        ),
    ]
