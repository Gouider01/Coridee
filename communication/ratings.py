"""Module 5 - Sprint 2 · story 5.4 · average rating of a user (shown on profiles)."""
from django.db.models import Avg, Count

from .models import Review

MIN_REVIEWS_FOR_AVERAGE = 3  # fewer reviews: the average would not mean much


def rating_summary(user):
    """{"average": 4.3 or None, "count": 5} for the reviews this user received."""
    summary = Review.objects.filter(target_participant__user=user).aggregate(
        count=Count("pk"), average=Avg("rating")
    )
    count = summary["count"]
    average = round(summary["average"], 1) if count >= MIN_REVIEWS_FOR_AVERAGE else None
    return {"average": average, "count": count}
