"""Module 1 - User management · Sprint 2 tests  ·  Owner: Alaaeddine Guouider

Run with:  python manage.py test users
"""
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from .models import User
from .tests import PASSWORD, BaseTest, make_admin, make_user


def joined(user, days_ago):
    User.objects.filter(pk=user.pk).update(date_joined=timezone.now() - timedelta(days=days_ago))


class UserListFilterTests(BaseTest):
    """Story 1.11 · filters, advanced search, sort and pagination of the users list."""

    def setUp(self):
        self.admin = make_admin()
        self.client.force_login(self.admin)
        self.sami = make_user(email="sami@example.com", phone="22123456", city="Tunis")
        self.leila = make_user(email="leila@example.com", phone="55111222", first_name="Leila",
                               last_name="Karoui", city="Sousse")
        self.leila.promote_to_driver()
        self.nour = make_user(email="nour@example.com", phone="98111222", first_name="Nour",
                              last_name="Trabelsi", city="Sfax")
        self.nour.suspend("Fake identity documents sent.")
        User.objects.filter(pk=self.leila.pk).update(identity_verified=True)

    def get(self, **params):
        return self.client.get(reverse("users:manage"), params)

    def emails(self, response):
        return [p.email for p in response.context["page"].object_list]

    def test_filter_by_type(self):
        self.assertEqual(self.emails(self.get(type="DRIVER")), ["leila@example.com"])

    def test_filter_by_status(self):
        self.assertEqual(self.emails(self.get(status="SUSPENDED")), ["nour@example.com"])

    def test_filter_by_identity(self):
        self.assertEqual(self.emails(self.get(identity="verified")), ["leila@example.com"])
        pending = self.emails(self.get(identity="pending"))
        self.assertIn("sami@example.com", pending)
        self.assertNotIn("admin@coride.tn", pending)       # administrators are never "pending"

    def test_filter_by_city(self):
        self.assertEqual(self.emails(self.get(city="sous")), ["leila@example.com"])

    def test_filter_by_sign_up_dates(self):
        joined(self.sami, 40)
        joined(self.leila, 10)
        today = timezone.localdate()
        response = self.get(joined_from=(today - timedelta(days=50)).isoformat(),
                            joined_to=(today - timedelta(days=30)).isoformat())
        self.assertEqual(self.emails(response), ["sami@example.com"])

    def test_filters_combine(self):
        self.assertEqual(self.emails(self.get(type="PASSENGER", status="ACTIVE", city="tunis")), ["sami@example.com"])

    def test_multi_word_search(self):
        self.assertEqual(self.emails(self.get(q="leila karoui")), ["leila@example.com"])
        self.assertEqual(self.emails(self.get(q="sfax trabelsi")), ["nour@example.com"])
        self.assertEqual(self.emails(self.get(q="leila trabelsi")), [])
        self.assertEqual(self.emails(self.get(q="22 123 456")), ["sami@example.com"])

    def test_sort_by_name(self):
        names = [p.last_name for p in self.get(sort="name").context["page"].object_list]
        self.assertEqual(names, sorted(names, key=str.lower))
        names_desc = [p.last_name for p in self.get(sort="-name").context["page"].object_list]
        self.assertEqual(names_desc, list(reversed(names)))

    def test_sort_oldest_first(self):
        joined(self.nour, 100)
        self.assertEqual(self.emails(self.get(sort="oldest"))[0], "nour@example.com")

    def test_pagination_keeps_filters(self):
        for k in range(12):
            make_user(email=f"p{k}@example.com", phone=f"2{k:07d}"[:8].ljust(8, "0"))
        first = self.get(type="PASSENGER")
        self.assertEqual(len(first.context["page"].object_list), 10)
        self.assertEqual(first.context["page"].paginator.count, 14)   # 12 + Sami + Nour
        self.assertContains(first, "type=PASSENGER&amp;page=2")
        second = self.get(type="PASSENGER", page=2)
        self.assertEqual(len(second.context["page"].object_list), 4)
        self.assertContains(second, "Showing 11–14 of 14")

    def test_bad_values_are_ignored(self):
        response = self.get(type="PILOT", joined_from="abc", sort="x", page="999")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["page"].paginator.count, 4)   # filters dropped, every user

    def test_active_filter_chips_and_empty_state(self):
        response = self.get(city="Bizerte")
        self.assertContains(response, "Clear all")
        self.assertContains(response, "No user matches these filters")

    def test_deleted_users_hidden(self):
        self.sami.anonymize()
        self.assertNotIn(self.sami.email, self.emails(self.get()))


class UserStatsTests(BaseTest):
    """Story 1.7 · statistics by type, status and month."""

    def setUp(self):
        self.admin = make_admin()
        self.sami = make_user(email="sami@example.com", phone="22123456", city="Tunis")
        self.leila = make_user(email="leila@example.com", phone="55111222", city="Tunis")
        self.leila.promote_to_driver()
        User.objects.filter(pk=self.leila.pk).update(identity_verified=True)
        self.gone = make_user(email="gone@example.com", phone="98111222", city="Sfax")
        self.gone.anonymize()

    def test_counts_exclude_deleted_users(self):
        from .queries import user_stats
        stats = user_stats()
        self.assertEqual(stats["total"], 3)                 # admin, Sami, Leila
        self.assertEqual(stats["passengers"], 1)
        self.assertEqual(stats["drivers"], 1)
        self.assertEqual(stats["administrators"], 1)
        self.assertEqual(stats["verified"], 1)
        self.assertEqual(stats["pending"], 1)               # Sami (admins never pending)
        self.assertEqual(stats["verified_pct"], 50)         # 1 of the 2 members who need a check
        self.assertEqual(stats["by_city"], [("Tunis", 2)])

    def test_twelve_months_oldest_first(self):
        from .queries import user_stats
        joined(self.sami, 70)
        months = user_stats()["months"]
        self.assertEqual(len(months), 12)
        self.assertEqual(months[-1]["total"], 2)            # admin + Leila joined this month
        self.assertEqual(sum(m["total"] for m in months), 3)
        self.assertEqual(user_stats()["this_month"], 2)

    def test_page_for_admins_only(self):
        self.client.force_login(self.sami)
        self.assertEqual(self.client.get(reverse("users:manage_stats")).status_code, 403)
        self.client.force_login(self.admin)
        response = self.client.get(reverse("users:manage_stats"))
        self.assertContains(response, "Sign-ups per month")
        self.assertContains(response, "Tunis")


class UserExportTests(BaseTest):
    """Story 6.1 (users part) · CSV, Excel and PDF exports of the filtered list."""

    def setUp(self):
        self.admin = make_admin()
        self.client.force_login(self.admin)
        self.sami = make_user(email="sami@example.com", phone="22123456", first_name="Sami", last_name="Bén Ali",
                              city="Tunis", id_document_type="CIN", id_document_number="09876543")
        self.leila = make_user(email="leila@example.com", phone="55111222", first_name="Leila", city="Sousse")
        self.leila.promote_to_driver()

    def export(self, fmt, **params):
        return self.client.get(reverse("users:manage_export", args=[fmt]), params)

    def test_csv_bom_header_filters_and_no_documents(self):
        response = self.export("csv", type="PASSENGER")
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertRegex(response["Content-Disposition"], r'attachment; filename="coride-users-\d{4}-\d{2}-\d{2}\.csv"')
        body = response.content.decode("utf-8")
        self.assertTrue(body.startswith("\ufeff"))
        lines = body.lstrip("\ufeff").splitlines()
        self.assertTrue(lines[0].startswith("First name,Last name,E-mail"))
        self.assertIn("Bén Ali", body)
        self.assertNotIn("leila@example.com", body)          # filtered out: she is a driver
        self.assertNotIn("09876543", body)                   # never the ID document number

    def test_xlsx_has_bold_header_and_rows(self):
        from io import BytesIO
        from openpyxl import load_workbook
        response = self.export("xlsx", sort="name")
        sheet = load_workbook(BytesIO(response.content)).active
        self.assertEqual(sheet["A1"].value, "First name")
        self.assertTrue(sheet["A1"].font.bold)
        emails = [sheet.cell(row=r, column=3).value for r in range(2, sheet.max_row + 1)]
        self.assertEqual(sorted(emails), sorted(["admin@coride.tn", "sami@example.com", "leila@example.com"]))
        self.assertEqual(sheet.auto_filter.ref[:2], "A1")

    def test_pdf_report(self):
        response = self.export("pdf", city="tunis")
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))
        self.assertRegex(response["Content-Disposition"], r'coride-users-\d{4}-\d{2}-\d{2}\.pdf')

    def test_empty_result_gives_header_only(self):
        body = self.export("csv", city="Bizerte").content.decode("utf-8").lstrip("\ufeff")
        self.assertEqual(len(body.splitlines()), 1)
        self.assertTrue(self.export("pdf", city="Bizerte").content.startswith(b"%PDF"))

    def test_unknown_format_and_non_admin(self):
        self.assertEqual(self.export("doc").status_code, 404)
        self.client.force_login(self.sami)
        self.assertEqual(self.export("csv").status_code, 403)

    def test_list_page_links_keep_filters(self):
        response = self.client.get(reverse("users:manage"), {"type": "DRIVER"})
        self.assertContains(response, reverse("users:manage_export", args=["csv"]) + "?type=DRIVER")


class LoginLockTests(BaseTest):
    """Story 1.6 · 5 failed logins in a row lock the account for 15 minutes."""

    def setUp(self):
        self.user = make_user(email="sami@example.com")

    def login(self, password):
        return self.client.post(reverse("users:login"), {"username": "sami@example.com", "password": password})

    def test_four_failures_do_not_lock(self):
        for _ in range(4):
            self.login("wrong-password")
        self.user.refresh_from_db()
        self.assertEqual(self.user.failed_login_count, 4)
        self.assertFalse(self.user.is_locked())

    def test_fifth_failure_locks_for_15_minutes(self):
        for _ in range(4):
            self.login("wrong-password")
        response = self.login("wrong-password")
        self.assertContains(response, "locked for 15 minutes")
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_locked())
        self.assertAlmostEqual((self.user.locked_until - timezone.now()).total_seconds(), 15 * 60, delta=5)

    def test_right_password_refused_while_locked(self):
        for _ in range(5):
            self.login("wrong-password")
        response = self.login(PASSWORD)
        self.assertContains(response, "Try again at")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_lock_expires_and_success_resets_counter(self):
        for _ in range(5):
            self.login("wrong-password")
        User.objects.filter(pk=self.user.pk).update(locked_until=timezone.now() - timedelta(seconds=1))
        response = self.login(PASSWORD)
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertEqual(self.user.failed_login_count, 0)
        self.assertIsNone(self.user.locked_until)

    def test_unknown_email_gives_generic_error(self):
        response = self.client.post(reverse("users:login"), {"username": "nobody@example.com", "password": "x" * 9})
        self.assertContains(response, "The e-mail or the password is incorrect.")

    def test_admin_sees_lock_and_unlocks(self):
        admin = make_admin()
        for _ in range(5):
            self.login("wrong-password")
        self.client.force_login(admin)
        detail = self.client.get(reverse("users:manage_detail", args=[self.user.pk]))
        self.assertContains(detail, "Locked until")
        self.client.post(reverse("users:manage_unlock", args=[self.user.pk]))
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_locked())
        self.assertEqual(self.user.failed_login_count, 0)


class PasswordResetTests(BaseTest):
    """Story 1.5 · reset my password with a link sent by e-mail."""

    def setUp(self):
        self.user = make_user(email="sami@example.com")

    def request_reset(self, email):
        return self.client.post(reverse("users:password_reset"), {"email": email})

    def link_from_mail(self):
        import re
        from django.core import mail
        return re.search(r"https?://[^/]+(/\S+/)", mail.outbox[-1].body).group(1)

    def test_login_page_links_to_reset(self):
        self.assertContains(self.client.get(reverse("users:login")), reverse("users:password_reset"))

    def test_known_email_gets_a_link(self):
        from django.core import mail
        response = self.request_reset("Sami@Example.com")
        self.assertRedirects(response, reverse("users:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["sami@example.com"])
        self.assertIn("/users/reset/", mail.outbox[0].body)

    def test_unknown_email_same_answer_no_mail(self):
        from django.core import mail
        response = self.request_reset("nobody@example.com")
        self.assertRedirects(response, reverse("users:password_reset_done"))
        self.assertEqual(len(mail.outbox), 0)

    def test_link_sets_new_password_and_clears_lock(self):
        User.objects.filter(pk=self.user.pk).update(failed_login_count=5,
                                                    locked_until=timezone.now() + timedelta(minutes=15))
        self.request_reset("sami@example.com")
        form_url = self.client.get(self.link_from_mail(), follow=True).redirect_chain[-1][0]
        response = self.client.post(form_url, {"new_password1": "N3w-Road-Trip!", "new_password2": "N3w-Road-Trip!"})
        self.assertRedirects(response, reverse("users:password_reset_complete"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("N3w-Road-Trip!"))
        self.assertFalse(self.user.is_locked())
        self.assertTrue(self.client.login(username="sami@example.com", password="N3w-Road-Trip!"))

    def test_bad_link_is_refused(self):
        response = self.client.get(reverse("users:password_reset_confirm", args=["MQ", "bad-token"]))
        self.assertContains(response, "This link is no longer valid")


class EmailConfirmationTests(BaseTest):
    """Story 1.4 · confirm my e-mail address with a link."""

    def confirm_link(self):
        import re
        from django.core import mail
        return re.search(r"https?://[^/]+(/users/confirm/\S+/)", mail.outbox[-1].body).group(1)

    def test_signup_sends_link_and_account_is_unconfirmed(self):
        from django.core import mail
        from .tests import signup_data
        self.client.post(reverse("users:signup"), signup_data())
        user = User.objects.get(email="leila@example.com")
        self.assertFalse(user.email_confirmed)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["leila@example.com"])
        self.assertContains(self.client.get(reverse("users:profile")), "Confirm your e-mail address")

    def test_link_confirms(self):
        from .tests import signup_data
        self.client.post(reverse("users:signup"), signup_data())
        response = self.client.get(self.confirm_link())
        self.assertRedirects(response, reverse("users:profile"))
        user = User.objects.get(email="leila@example.com")
        self.assertTrue(user.email_confirmed)
        self.assertIsNotNone(user.email_confirmed_at)
        self.assertNotContains(self.client.get(reverse("users:profile")), "Confirm your e-mail address")

    def test_tampered_and_expired_links_refused(self):
        from unittest import mock
        from .tests import signup_data
        self.client.post(reverse("users:signup"), signup_data())
        link = self.confirm_link()
        bad = self.client.get(link[:-3] + "xx/", follow=True)
        self.assertContains(bad, "This confirmation link is not valid")
        with mock.patch("users.emails.CONFIRM_MAX_AGE", -1):
            self.assertContains(self.client.get(link, follow=True), "This confirmation link is not valid")
        self.assertFalse(User.objects.get(email="leila@example.com").email_confirmed)

    def test_changing_email_needs_a_new_confirmation(self):
        from django.core import mail
        user = make_user(email="sami@example.com", id_document_type="CIN", id_document_number="12345678")
        self.assertTrue(user.email_confirmed)                 # accounts created by the system start confirmed
        self.client.force_login(user)
        self.client.post(reverse("users:profile_edit"), {
            "first_name": "Sami", "last_name": "Ben Ali", "email": "sami.new@example.com", "phone_number": "22123456",
            "date_of_birth": "1999-01-15", "city": "Tunis", "id_document_type": "CIN", "id_document_number": "12345678",
        })
        user.refresh_from_db()
        self.assertEqual(user.email, "sami.new@example.com")
        self.assertFalse(user.email_confirmed)
        self.assertEqual(mail.outbox[-1].to, ["sami.new@example.com"])

    def test_link_for_an_old_address_is_refused(self):
        from .emails import confirmation_token
        user = make_user(email="sami@example.com")
        old = confirmation_token(user)
        User.objects.filter(pk=user.pk).update(email="sami.new@example.com", email_confirmed=False)
        self.client.force_login(user)
        response = self.client.get(reverse("users:confirm_email", args=[old]), follow=True)
        self.assertContains(response, "This confirmation link is not valid")

    def test_resend(self):
        from django.core import mail
        user = make_user(email="sami@example.com", email_confirmed=False)
        self.client.force_login(user)
        self.client.post(reverse("users:resend_confirmation"))
        self.assertEqual(len(mail.outbox), 1)

    def test_admin_filter_by_email_confirmation(self):
        make_user(email="new@example.com", phone="98765432", email_confirmed=False)
        make_user(email="sami@example.com")
        self.client.force_login(make_admin())
        response = self.client.get(reverse("users:manage"), {"email": "unconfirmed"})
        self.assertEqual([p.email for p in response.context["page"].object_list], ["new@example.com"])
        self.assertIn("E-mail confirmed", self.client.get(reverse("users:manage_export", args=["csv"])).content.decode())


class ExportSafetyTests(BaseTest):
    """Review finding · a cell starting with = + - @ must not become a spreadsheet formula."""

    def test_formula_like_city_is_neutralised(self):
        from io import BytesIO
        from openpyxl import load_workbook
        make_user(email="evil@example.com", city='=HYPERLINK("http://x.test","click")')
        self.client.force_login(make_admin())
        csv_body = self.client.get(reverse("users:manage_export", args=["csv"])).content.decode()
        self.assertIn("'=HYPERLINK", csv_body)
        sheet = load_workbook(BytesIO(self.client.get(reverse("users:manage_export", args=["xlsx"])).content)).active
        cities = [sheet.cell(row=r, column=5).value for r in range(2, sheet.max_row + 1)]
        self.assertIn("'=HYPERLINK(\"http://x.test\",\"click\")", cities)
