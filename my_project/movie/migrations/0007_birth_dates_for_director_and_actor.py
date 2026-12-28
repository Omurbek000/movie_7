from datetime import date

import django.core.validators
from django.db import migrations, models

import movie.validators


def _age(birth_date, today):
    return today.year - birth_date.year - (
        (today.month, today.day) < (birth_date.month, birth_date.day)
    )


def ages_to_birth_dates(apps, schema_editor):
    today = date.today()
    Director = apps.get_model('movie', 'Director')
    for director in Director.objects.all().iterator():
        if director.director_age_old is not None:
            director.director_birth_date = date(
                today.year - director.director_age_old, 1, 1
            )
            director.save(update_fields=['director_birth_date'])
    Actor = apps.get_model('movie', 'Actor')
    for actor in Actor.objects.all().iterator():
        if actor.actor_age_old is not None:
            actor.actor_birth_date = date(
                today.year - actor.actor_age_old, 1, 1
            )
            actor.save(update_fields=['actor_birth_date'])


def birth_dates_to_ages(apps, schema_editor):
    today = date.today()
    Director = apps.get_model('movie', 'Director')
    for director in Director.objects.all().iterator():
        if director.director_birth_date is not None:
            director.director_age_old = _age(
                director.director_birth_date, today
            )
            director.save(update_fields=['director_age_old'])
    Actor = apps.get_model('movie', 'Actor')
    for actor in Actor.objects.all().iterator():
        if actor.actor_birth_date is not None:
            actor.actor_age_old = _age(actor.actor_birth_date, today)
            actor.save(update_fields=['actor_age_old'])


class Migration(migrations.Migration):

    dependencies = [
        ('movie', '0006_alter_movie_year'),
    ]

    operations = [
        migrations.RenameField(
            model_name='director',
            old_name='director_age',
            new_name='director_age_old',
        ),
        migrations.AlterField(
            model_name='director',
            name='director_age_old',
            field=models.PositiveSmallIntegerField(
                null=True,
                validators=[
                    django.core.validators.MinValueValidator(16),
                    django.core.validators.MaxValueValidator(95),
                ],
            ),
        ),
        migrations.AddField(
            model_name='director',
            name='director_birth_date',
            field=models.DateField(
                null=True,
                validators=[movie.validators.validate_birth_date],
            ),
        ),
        migrations.RenameField(
            model_name='actor',
            old_name='actor_age',
            new_name='actor_age_old',
        ),
        migrations.AlterField(
            model_name='actor',
            name='actor_age_old',
            field=models.PositiveSmallIntegerField(
                null=True,
                validators=[
                    django.core.validators.MinValueValidator(0),
                    django.core.validators.MaxValueValidator(100),
                ],
            ),
        ),
        migrations.AddField(
            model_name='actor',
            name='actor_birth_date',
            field=models.DateField(
                null=True,
                validators=[movie.validators.validate_birth_date],
            ),
        ),
        migrations.RunPython(ages_to_birth_dates, birth_dates_to_ages),
        migrations.AlterField(
            model_name='director',
            name='director_birth_date',
            field=models.DateField(
                validators=[movie.validators.validate_birth_date],
            ),
        ),
        migrations.AlterField(
            model_name='actor',
            name='actor_birth_date',
            field=models.DateField(
                validators=[movie.validators.validate_birth_date],
            ),
        ),
        migrations.RemoveField(
            model_name='director',
            name='director_age_old',
        ),
        migrations.RemoveField(
            model_name='actor',
            name='actor_age_old',
        ),
    ]
