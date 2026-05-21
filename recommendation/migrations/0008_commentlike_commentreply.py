from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('recommendation', '0007_alter_recommendation_recommendation_score'),
    ]

    operations = [
        migrations.CreateModel(
            name='CommentLike',
            fields=[
                ('id', models.AutoField(primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('review', models.ForeignKey(
                    db_column='review_id',
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='likes',
                    to='recommendation.review',
                )),
                ('user', models.ForeignKey(
                    db_column='user_id',
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='comment_likes',
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                'db_table': 'comment_likes',
            },
        ),
        migrations.AlterUniqueTogether(
            name='commentlike',
            unique_together={('user', 'review')},
        ),
        migrations.CreateModel(
            name='CommentReply',
            fields=[
                ('id', models.AutoField(primary_key=True, serialize=False)),
                ('text', models.TextField()),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('review', models.ForeignKey(
                    db_column='review_id',
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='replies',
                    to='recommendation.review',
                )),
                ('user', models.ForeignKey(
                    db_column='user_id',
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='comment_replies',
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                'db_table': 'comment_replies',
                'ordering': ['created_at'],
            },
        ),
    ]
