from modeltranslation.translator import TranslationOptions, register

from .models import Actor, Country, Director, Genre, Movie


@register(Director)
class DirectorTranslationOptions(TranslationOptions):
    fields = ('director_name', 'director_bio')


@register(Actor)
class ActorTranslationOptions(TranslationOptions):
    fields = ('actor_name', 'actor_bio')


@register(Genre)
class GenreTranslationOptions(TranslationOptions):
    fields = ('genre_name',)


@register(Country)
class CountryTranslationOptions(TranslationOptions):
    fields = ('country_name',)


@register(Movie)
class MovieTranslationOptions(TranslationOptions):
    fields = ('movie_name', 'descriptions')