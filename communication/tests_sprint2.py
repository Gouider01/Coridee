"""Module 5 - Sprint 2 · story 5.4 (average rating on profiles) and 6.1 (reviews export)."""
from datetime import timedelta
from io import BytesIO

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .identity import participant_for_user
from .models import Review
from .ratings import rating_summary
from .services import open_conversation

User = get_user_model()


def make_user(email, first, **kw):
    return User.objects.create_user(email=email, password="pw-12345-xyz", first_name=first, last_name="Test", **kw)


class ReviewDataMixin:
    def setUp(self):
        self.driver = make_user("d@example.com", "Leila", user_type=User.UserType.DRIVER)
        self.passengers = [make_user(f"p{i}@example.com", f"Pass{i}") for i in range(4)]
        self.admin = make_user("admin@example.com", "Admin", is_staff=True, user_type=User.UserType.ADMINISTRATOR)

    def review(self, passenger, rating, comment="Good trip", trip="1"):
        conversation = open_conversation(
            reservation_reference=f"R{passenger.pk}-{trip}", trip_reference=trip,
            passenger=passenger, driver=self.driver,
            departure_at=timezone.now() + timedelta(days=1),
        )
        return Review.objects.create(
            conversation=conversation, trip_reference=trip,
            reviewer=passenger, target=self.driver,
            reviewer_participant=participant_for_user(passenger),
            target_participant=participant_for_user(self.driver),
            rating=rating, comment=comment,
        )


class AverageRatingTests(ReviewDataMixin, TestCase):
    def test_no_average_under_three_reviews(self):
        self.review(self.passengers[0], 5)
        self.review(self.passengers[1], 4)
        self.assertEqual(rating_summary(self.driver), {"average": None, "count": 2})

    def test_average_from_three_reviews(self):
        for passenger, rating in zip(self.passengers, (5, 4, 4)):
            self.review(passenger, rating)
        self.assertEqual(rating_summary(self.driver), {"average": 4.3, "count": 3})

    def test_own_profile_shows_the_average(self):
        for passenger, rating in zip(self.passengers, (5, 5, 4)):
            self.review(passenger, rating)
        self.client.force_login(self.driver)
        page = self.client.get(reverse("users:profile"))
        self.assertContains(page, "Average rating")
        self.assertContains(page, "★ 4.7")
        self.assertContains(page, reverse("communication:user_reviews", args=[self.driver.pk]))

    def test_profile_without_reviews(self):
        self.client.force_login(self.driver)
        self.assertContains(self.client.get(reverse("users:profile")), "No reviews yet")

    def test_profile_with_too_few_reviews(self):
        self.review(self.passengers[0], 2)
        self.client.force_login(self.driver)
        self.assertContains(self.client.get(reverse("users:profile")), "Not enough reviews yet (1 of 3)")

    def test_admin_user_page_shows_the_average(self):
        for passenger, rating in zip(self.passengers, (3, 4, 5)):
            self.review(passenger, rating)
        self.client.force_login(self.admin)
        page = self.client.get(reverse("users:manage_detail", args=[self.driver.pk]))
        self.assertContains(page, "★ 4.0")


class ReviewExportTests(ReviewDataMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.review(self.passengers[0], 5, "Great driver")
        self.review(self.passengers[1], 1, "=HYPERLINK(\"http://evil\")")

    def url(self, fmt):
        return reverse("communication:admin_review_export", args=[fmt])

    def test_only_staff_can_export(self):
        self.client.force_login(self.driver)
        for fmt in ("xlsx", "pdf"):
            self.assertEqual(self.client.get(self.url(fmt)).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.url("pdf")).status_code, 302)

    def test_excel_export(self):
        from openpyxl import load_workbook

        self.client.force_login(self.admin)
        response = self.client.get(self.url("xlsx"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("coride-reviews-", response["Content-Disposition"])
        sheet = load_workbook(BytesIO(response.content)).active
        rows = list(sheet.values)
        self.assertEqual(rows[0], ("Trip", "Reviewer", "Reviewed user", "Rating", "Comment", "Date"))
        self.assertEqual(len(rows), 3)
        comments = [row[4] for row in rows[1:]]
        self.assertIn("Great driver", comments)
        self.assertTrue(any(c.startswith("'=") for c in comments))  # formula neutralised

    def test_pdf_export(self):
        self.client.force_login(self.admin)
        response = self.client.get(self.url("pdf"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_unknown_format_is_404_and_csv_still_works(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.url("doc")).status_code, 404)
        csv = self.client.get(reverse("communication:admin_review_export_csv"))
        self.assertContains(csv, "Great driver")

    def test_moderation_page_links_the_three_formats(self):
        self.client.force_login(self.admin)
        page = self.client.get(reverse("communication:admin_review_list"))
        for fmt in ("xlsx", "pdf"):
            self.assertContains(page, self.url(fmt))
        self.assertContains(page, reverse("communication:admin_review_export_csv"))
