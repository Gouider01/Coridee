"""Module 5 - Sprint 2 · story 5.4 · {% user_rating person %} on profile pages."""
from django import template

from ..ratings import MIN_REVIEWS_FOR_AVERAGE, rating_summary

register = template.Library()


@register.inclusion_tag("communication/_rating.html")
def user_rating(person):
    summary = rating_summary(person)
    return {"person": person, "minimum": MIN_REVIEWS_FOR_AVERAGE, **summary}
