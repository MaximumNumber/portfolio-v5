"""
Migration 0004 – Schema expansion
──────────────────────────────────
• TouristPlace: remove legacy `average_rating` (DecimalField),
  add `rating` (FloatField 0-5) plus all fields previously living
  only on the now-to-be-deleted Place model.
• Review: change `rating` from SmallIntegerField → FloatField (1-5),
  add unique_together constraint.
"""
from django.db import migrations, models
import django.core.validators


class Migration(migrations.Migration):

    dependencies = [
        ('recommendation', '0003_userrating_comment'),
    ]

    operations = [

        # ── TouristPlace: drop the old DecimalField ──────────────────────
        migrations.RemoveField(
            model_name='touristplace',
            name='average_rating',
        ),

        # ── TouristPlace: add rating (FloatField, 0.0–5.0) ───────────────
        migrations.AddField(
            model_name='touristplace',
            name='rating',
            field=models.FloatField(
                null=True,
                blank=True,
                validators=[
                    django.core.validators.MinValueValidator(0.0),
                    django.core.validators.MaxValueValidator(5.0),
                ],
            ),
        ),

        # ── TouristPlace: merge fields from Place ────────────────────────
        migrations.AddField(
            model_name='touristplace',
            name='image_url',
            field=models.TextField(blank=True, default=''),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='touristplace',
            name='interests',
            field=models.TextField(blank=True, default=''),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='touristplace',
            name='features',
            field=models.TextField(blank=True, default=''),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='touristplace',
            name='continent',
            field=models.TextField(blank=True, default=''),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='touristplace',
            name='best_visit_season',
            field=models.TextField(blank=True, default=''),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='touristplace',
            name='budget_range',
            field=models.TextField(blank=True, default=''),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='touristplace',
            name='family_friendly',
            field=models.TextField(blank=True, default=''),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='touristplace',
            name='semantic_description',
            field=models.TextField(blank=True, default=''),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='touristplace',
            name='semantic_description_ar',
            field=models.TextField(blank=True, default=''),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='touristplace',
            name='latitude',
            field=models.FloatField(
                null=True,
                blank=True,
                validators=[
                    django.core.validators.MinValueValidator(-90.0),
                    django.core.validators.MaxValueValidator(90.0),
                ],
            ),
        ),
        migrations.AddField(
            model_name='touristplace',
            name='longitude',
            field=models.FloatField(
                null=True,
                blank=True,
                validators=[
                    django.core.validators.MinValueValidator(-180.0),
                    django.core.validators.MaxValueValidator(180.0),
                ],
            ),
        ),

        # ── Review: replace SmallIntegerField with FloatField (1.0–5.0) ──
        migrations.AlterField(
            model_name='review',
            name='rating',
            field=models.FloatField(
                validators=[
                    django.core.validators.MinValueValidator(1.0),
                    django.core.validators.MaxValueValidator(5.0),
                ],
            ),
        ),

        # ── Review: one review per user per place ─────────────────────────
        migrations.AlterUniqueTogether(
            name='review',
            unique_together={('user', 'place')},
        ),
    ]
