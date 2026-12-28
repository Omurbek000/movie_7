from datetime import date

from django.db import migrations, models


def copy_year_to_integer(apps, schema_editor):
    Movie = apps.get_model('movie', 'Movie')
    for movie in Movie.objects.all().iterator():
        if movie.year_date is not None:
            movie.year = movie.year_date.year
            movie.save(update_fields=['year'])


def copy_year_to_date(apps, schema_editor):
    Movie = apps.get_model('movie', 'Movie')
    for movie in Movie.objects.all().iterator():
        if movie.year is not None:
            movie.year_date = date(movie.year, 1, 1)
            movie.save(update_fields=['year_date'])


class Migration(migrations.Migration):

    dependencies = [
        ('movie', '0005_alter_actor_actor_image_and_more'),
    ]

    operations = [
        migrations.RenameField(
            model_name='movie',
            old_name='year',
            new_name='year_date',
        ),
        migrations.AlterField(
            model_name='movie',
            name='year_date',
            field=models.DateField(null=True),
        ),
        migrations.AddField(
            model_name='movie',
            name='year',
            field=models.PositiveSmallIntegerField(null=True),
        ),
        migrations.RunPython(copy_year_to_integer, copy_year_to_date),
        migrations.AlterField(
            model_name='movie',
            name='year',
            field=models.PositiveSmallIntegerField(),
        ),
        migrations.RemoveField(
            model_name='movie',
            name='year_date',
        ),
    ]
