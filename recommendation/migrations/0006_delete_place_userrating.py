"""
Migration 0006 – Cleanup
─────────────────────────
Drop the now-redundant `places` and `user_ratings` tables by deleting
the Place and UserRating models.  All data was copied to tourist_places
and reviews in migration 0005.
"""
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('recommendation', '0005_migrate_data_places_to_tourist_places'),
    ]

    operations = [
        migrations.DeleteModel(name='UserRating'),
        migrations.DeleteModel(name='Place'),
    ]
