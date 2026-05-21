"""
Migration 0005 – Data migration
────────────────────────────────
Copy all records from the `places` table → `tourist_places` table,
preserving original PKs so that existing URL references stay valid.
Then copy any `user_ratings` rows → `reviews` (mapped via place name).
Finally, reset the PostgreSQL sequences so new auto-increment inserts
never collide with the migrated IDs.
"""
from django.db import migrations, connection


def copy_places_to_tourist_places(apps, schema_editor):
    Place = apps.get_model('recommendation', 'Place')
    TouristPlace = apps.get_model('recommendation', 'TouristPlace')

    for place in Place.objects.all():
        # Delete any pre-existing TouristPlace row with the same PK
        # (idempotent re-run safety)
        TouristPlace.objects.filter(id=place.id).delete()
        TouristPlace.objects.create(
            id                      = place.id,
            name                    = place.name or '',
            city                    = place.city or '',
            country                 = place.country or '',
            continent               = place.continent or '',
            category                = place.category or '',
            rating                  = place.rating,
            image_url               = place.image_url or '',
            interests               = place.interests or '',
            features                = place.features or '',
            best_visit_season       = place.best_visit_season or '',
            budget_range            = place.budget_range or '',
            family_friendly         = place.family_friendly or '',
            latitude                = place.latitude,
            longitude               = place.longitude,
            semantic_description    = place.semantic_description or '',
            semantic_description_ar = place.semantic_description_ar or '',
        )

    # Reset the auto-increment sequence so new rows get IDs after the
    # highest migrated ID. Works for both SQLite and PostgreSQL.
    vendor = connection.vendor
    with connection.cursor() as cursor:
        if vendor == 'postgresql':
            cursor.execute(
                "SELECT setval("
                "    pg_get_serial_sequence('tourist_places', 'id'),"
                "    COALESCE((SELECT MAX(id) FROM tourist_places), 1)"
                ")"
            )
        elif vendor == 'sqlite':
            cursor.execute("SELECT COALESCE(MAX(id), 0) FROM tourist_places")
            max_id = cursor.fetchone()[0]
            cursor.execute(
                "INSERT OR REPLACE INTO sqlite_sequence (name, seq) VALUES ('tourist_places', %s)",
                [max_id],
            )


def copy_userratings_to_reviews(apps, schema_editor):
    UserRating   = apps.get_model('recommendation', 'UserRating')
    Review       = apps.get_model('recommendation', 'Review')
    TouristPlace = apps.get_model('recommendation', 'TouristPlace')

    for ur in UserRating.objects.select_related('place').all():
        try:
            tp = TouristPlace.objects.get(name=ur.place.name)
        except TouristPlace.DoesNotExist:
            continue
        Review.objects.update_or_create(
            user  = ur.user,
            place = tp,
            defaults={
                'rating':  ur.rating,
                'comment': ur.comment or '',
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        ('recommendation', '0004_touristplace_expand_review_update'),
    ]

    operations = [
        migrations.RunPython(
            copy_places_to_tourist_places,
            reverse_code=migrations.RunPython.noop,
        ),
        migrations.RunPython(
            copy_userratings_to_reviews,
            reverse_code=migrations.RunPython.noop,
        ),
    ]
