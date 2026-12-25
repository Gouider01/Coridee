"""Module 1 - User management · Sprint 3 tests (AI)  ·  Owner: Alaaeddine Guouider

Run with:  python manage.py test users.tests_sprint3
The tests that need the chatbot's language model are skipped until it is installed
(python manage.py download_ai_models).
"""
from datetime import timedelta
from io import StringIO
from unittest import mock, skipUnless

from django.core.management import call_command
from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import timezone

from .ai import chatbot, faces, risk, sentences
from .ai.faces import FaceResult
from .ai.help_topics import TOPICS
from .models import User
from .tests import BaseTest, adult_birthday, image, make_admin, make_user, signup_data

COMPARE = "users.ai.faces.compare"
MATCH = (FaceResult.MATCH, 0.71)


def add_photos(user):
    user.id_document_image = image("id.png")
    user.selfie = image("selfie.png")
    user.save()
    return user


# --------------------------------------------------------------------------- #
# 1.8 · face check
# --------------------------------------------------------------------------- #
class FaceComparisonTests(BaseTest):
    def test_limits(self):
        for score, expected in [(0.98, FaceResult.SAME_PHOTO), (0.70, FaceResult.MATCH), (0.40, FaceResult.MATCH),
                                (0.39, FaceResult.UNSURE), (0.25, FaceResult.UNSURE), (0.24, FaceResult.NO_MATCH),
                                (-0.1, FaceResult.NO_MATCH)]:
            self.assertEqual(faces.verdict(score), expected, score)

    def test_a_face_lying_on_its_side_is_not_upright(self):
        import numpy as np
        #               box         right eye  left eye   nose       mouth corners       confidence
        upright = np.array([0, 0, 90, 90, 30, 30, 60, 30, 45, 45, 32, 65, 58, 65, 0.9])
        sideways = np.array([0, 0, 90, 90, 30, 60, 30, 30, 45, 45, 65, 58, 65, 32, 0.9])
        upside_down = np.array([0, 0, 90, 90, 60, 65, 30, 65, 45, 45, 58, 30, 32, 30, 0.9])
        self.assertEqual([faces._is_upright(f) for f in (upright, sideways, upside_down)], [True, False, False])

    def test_real_networks_find_no_face_on_a_plain_picture(self):
        """The two networks really load and run: a failure would give ERROR."""
        user = add_photos(make_user())
        self.assertEqual(faces.compare(user.id_document_image, user.selfie), (FaceResult.NO_FACE_ID, None))
        self.assertEqual(len(faces._load()), 2)

    def test_real_recognizer_gives_128_numbers(self):
        import numpy as np
        crop = np.random.default_rng(1).integers(0, 255, (112, 112, 3), dtype=np.uint8)
        numbers = faces._load()[1].feature(crop)
        self.assertEqual(numbers.shape, (1, 128))
        self.assertAlmostEqual(faces.similarity(numbers, numbers), 1, places=3)

    def test_missing_face_on_the_selfie(self):
        user = add_photos(make_user())
        with mock.patch.object(faces, "_describe", side_effect=["numbers", None]):
            self.assertEqual(faces.compare(user.id_document_image, user.selfie), (FaceResult.NO_FACE_SELFIE, None))

    def test_a_failure_never_raises(self):
        user = add_photos(make_user())
        with mock.patch.object(faces, "_load", side_effect=RuntimeError("no model")), self.assertLogs("users.ai.faces", "ERROR"):
            self.assertEqual(faces.compare(user.id_document_image, user.selfie), (FaceResult.ERROR, None))


class FaceCheckTests(BaseTest):
    def setUp(self):
        self.admin = make_admin()
        self.user = add_photos(make_user())

    def test_sign_up_compares_the_faces_but_does_not_verify(self):
        with mock.patch(COMPARE, return_value=MATCH) as compare:
            self.client.post(reverse("users:signup"), signup_data())
        leila = User.objects.get(email="leila@example.com")
        compare.assert_called_once()
        self.assertEqual((leila.face_result, leila.face_score), MATCH)
        self.assertFalse(leila.identity_verified)

    def test_sign_up_works_when_the_ai_fails(self):
        with mock.patch.object(faces, "_load", side_effect=RuntimeError), self.assertLogs("users.ai.faces", "ERROR"):
            self.client.post(reverse("users:signup"), signup_data())
        self.assertEqual(User.objects.get(email="leila@example.com").face_result, FaceResult.ERROR)

    def edit_profile(self, **extra):
        self.client.force_login(self.user)
        data = {"first_name": "Sami", "last_name": "Ben Ali", "email": self.user.email, "phone_number": "22123456",
                "date_of_birth": adult_birthday().isoformat(), "city": "Tunis",
                "id_document_type": "CIN", "id_document_number": "12345678", **extra}
        with mock.patch(COMPARE, return_value=(FaceResult.NO_MATCH, 0.05)) as compare:
            self.assertEqual(self.client.post(reverse("users:profile_edit"), data).status_code, 302)
        self.user.refresh_from_db()
        return compare

    def test_a_new_selfie_is_compared_again(self):
        self.edit_profile(selfie=image("new.png")).assert_called_once()
        self.assertEqual(self.user.face_result, FaceResult.NO_MATCH)

    def test_other_changes_do_not_compare_again(self):
        self.edit_profile().assert_not_called()

    def test_admin_runs_the_check_and_sees_the_result(self):
        self.client.force_login(self.admin)
        with mock.patch(COMPARE, return_value=MATCH):
            response = self.client.post(reverse("users:manage_check_faces", args=[self.user.pk]), follow=True)
        self.assertContains(response, "Faces match")
        self.assertContains(response, "71%")

    def test_only_administrators_can_run_it(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(reverse("users:manage_check_faces", args=[self.user.pk])).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("users:manage_check_faces", args=[self.user.pk])).status_code, 405)

    def test_deleting_the_account_erases_the_result(self):
        with mock.patch(COMPARE, return_value=MATCH):
            self.user.check_faces()
        self.user.anonymize()
        self.user.refresh_from_db()
        self.assertEqual((self.user.face_result, self.user.face_score, self.user.face_checked_at), ("", None, None))

    def test_command_checks_only_new_accounts(self):
        make_user(email="nophoto@example.com", phone="98111222")
        with mock.patch(COMPARE, return_value=MATCH) as compare:
            call_command("check_faces", stdout=StringIO())
            call_command("check_faces", stdout=StringIO())
            self.assertEqual(compare.call_count, 1)
            call_command("check_faces", "--all", stdout=StringIO())
            self.assertEqual(compare.call_count, 2)


# --------------------------------------------------------------------------- #
# 1.9 · fake-account risk
# --------------------------------------------------------------------------- #
class RiskSignalTests(SimpleTestCase):
    def test_names(self):
        for name in ["Khemiri", "Ben Salah", "Mghirbi", "Schmidt", "Gabès", "Ng", "محمد", "Abdelkbir", "Chtourou"]:
            self.assertFalse(risk.looks_odd(name), name)
        for name in ["Azertyui", "Xxxx", "Bcdfgh", "Test", "Qsdfg"]:
            self.assertTrue(risk.looks_odd(name), name)

    def test_emails(self):
        for email in ["sami.1998@x.tn", "a.bensalah12@x.tn", "jlassi@x.tn", "mohamed_ali2001@x.tn"]:
            self.assertFalse(risk.email_looks_random(email), email)
        for email in ["xk49qz81@x.tn", "83746521@x.tn", "qzkxwv@x.tn"]:
            self.assertTrue(risk.email_looks_random(email), email)

    def test_the_model_makes_sense(self):
        """Every bad signal raises the score and every reassuring one lowers it."""
        weights = risk.load_model()["weights"]
        for name, weight in weights.items():
            (self.assertLess if name in ("face_match", "verified") else self.assertGreater)(weight, 0, name)


class RiskTests(BaseTest):
    def setUp(self):
        self.admin = make_admin()
        self.honest = make_user(id_document_number="11111111", face_result=FaceResult.MATCH)
        add_photos(self.honest)
        self.fake = make_user(email="xk49qz81@yopmail.com", phone="98111222", first_name="Azertyui", last_name="Test",
                              id_document_number="22222222", email_confirmed=False)
        self.client.force_login(self.admin)

    def test_honest_is_low_and_fake_is_high(self):
        scores = {user.pk: r for user, r in risk.assess(User.objects.all())}
        self.assertEqual(scores[self.honest.pk].level, "low")
        self.assertEqual(scores[self.fake.pk].level, "high")
        self.assertIn("The e-mail address is a disposable one", scores[self.fake.pk].reasons)
        self.assertIn("The selfie matches the ID photo", scores[self.honest.pk].reassuring)

    def test_id_number_of_a_suspended_account(self):
        banned = make_user(email="old@example.com", phone="55111222", id_document_number="11111111")
        before = risk.assess_one(self.honest)
        self.assertIn(risk.SIGNALS["id_reused"], before.reasons)
        banned.suspend("Fake identity documents sent.")
        after = risk.assess_one(self.honest)
        self.assertIn(risk.SIGNALS["id_suspended"], after.reasons)
        self.assertGreater(after.score, before.score)

    def test_verifying_the_identity_lowers_the_score(self):
        User.objects.filter(pk=self.honest.pk).update(face_result="", email_confirmed=False)
        self.honest.refresh_from_db()
        before = risk.assess_one(self.honest).score
        self.honest.verify_identity(self.admin)
        self.assertLess(risk.assess_one(self.honest).score, before)

    def test_an_old_account_is_not_new(self):
        self.assertIn(risk.SIGNALS["new_account"], risk.assess_one(self.fake).reasons)
        self.fake.date_joined = timezone.now() - timedelta(days=8)
        self.assertNotIn(risk.SIGNALS["new_account"], risk.assess_one(self.fake).reasons)

    def test_page_sorts_and_filters(self):
        response = self.client.get(reverse("users:manage_risk"))
        self.assertEqual([p.pk for p, _ in response.context["page"].object_list], [self.fake.pk, self.honest.pk])
        response = self.client.get(reverse("users:manage_risk"), {"level": "low"})
        self.assertEqual([p.pk for p, _ in response.context["page"].object_list], [self.honest.pk])
        self.assertEqual(self.client.get(reverse("users:manage_risk"), {"level": "x", "page": "y"}).context["total"], 2)

    def test_the_whole_list_needs_few_queries(self):
        for n in range(12):
            make_user(email=f"p{n}@example.com", phone=f"5000000{n % 10}" if n < 10 else f"5100000{n % 10}", id_document_number=f"3000{n:04}")
        with self.assertNumQueries(3):
            risk.assess(User.objects.all())

    def test_detail_and_list_pages(self):
        self.assertContains(self.client.get(reverse("users:manage_detail", args=[self.fake.pk])), "Fake-account risk")
        self.assertNotContains(self.client.get(reverse("users:manage_detail", args=[self.admin.pk])), "Fake-account risk")
        self.assertContains(self.client.get(reverse("users:manage")), "risk--high")

    def test_administrators_only(self):
        self.client.force_login(self.honest)
        self.assertEqual(self.client.get(reverse("users:manage_risk")).status_code, 403)

    def test_the_model_can_be_trained_again(self):
        saved = risk.MODEL_FILE.read_bytes()
        out = StringIO()
        call_command("train_risk_model", "--dry-run", stdout=out)
        self.assertIn("SIMULATED", out.getvalue())
        self.assertEqual(risk.MODEL_FILE.read_bytes(), saved)


# --------------------------------------------------------------------------- #
# 1.10 · help chatbot
# --------------------------------------------------------------------------- #
# Written after the examples of help_topics.py and never copied into them: they measure how the
# bot does with questions it has not seen. Do not add them to the examples.
UNSEEN_QUESTIONS = """
signup|which papers should i prepare before joining
signup|puis-je utiliser l'application sans carte d'identité
signup|can my 16 year old daughter get an account
verification|i uploaded everything last week and still nothing
verification|à quoi sert le badge sur mon profil
verification|who validates the selfie
photos_privacy|i am worried about identity theft
photos_privacy|est-ce que ma pièce d'identité est stockée chez vous
email_confirm|the yellow message at the top does not go away
email_confirm|j'attends toujours votre courrier électronique
password|how to set a stronger password
password|mdp oublié
locked|why do i have to wait 15 minutes
locked|le site refuse mon mot de passe alors qu'il est correct
suspended|i want to appeal against my ban
suspended|mon profil a été désactivé par la modération
edit_profile|i got married and my surname is different
edit_profile|ajouter une image à mon profil
delete_account|how to quit coride for good
delete_account|que deviennent mes données si je pars
search_trip|carpool to hammamet next monday
search_trip|y a-t-il des voitures pour mahdia dimanche soir
search_trip|show me the cheapest ride
book|can we travel together with three friends
book|j'ai envoyé une demande, et maintenant
book|the driver said no, what now
cancel_booking|i am sick and will not travel tomorrow
cancel_booking|libérer ma place
ticket|my phone camera cannot read the code
ticket|que montrer au conducteur en montant
no_show|what is the punishment if i do not come
no_show|j'ai été marqué absent par erreur
payment|do i need a credit card
payment|le trajet est à combien de dinars
payment|is there an extra fee for luggage
become_driver|what is needed to drive for coride
become_driver|ma carte grise n'est plus valable
become_driver|how long until my car is approved
publish_trip|i go to work in sfax every day and want company
publish_trip|jusqu'à quelle date puis-je programmer un départ
cancel_trip|i cannot do the trip i announced
cancel_trip|repousser mon départ d'une heure, j'ai déjà des passagers
messages|where do i write to the person who drives me
messages|comment prévenir mon passager que je suis en retard
reviews|someone wrote something unfair about me
reviews|combien d'étoiles a ce conducteur
greeting|hiya
thanks|you solved my problem
off_topic|which team will win the league
off_topic|comment réparer un vélo
off_topic|i need a doctor
off_topic|explain quantum physics
off_topic|quelle est la meilleure pizza
off_topic|do you like music
off_topic|how do i learn english
off_topic|traduire bonjour en allemand
""".strip().splitlines()


class ChatbotPageTests(BaseTest):
    """What works even without the language model."""

    def ask(self, question):
        return self.client.post(reverse("users:help_ask"), {"question": question})

    def test_every_answer_and_link_is_valid(self):
        for key, topic in TOPICS.items():
            data = self.ask(topic["title"]).json()
            self.assertNotIn("{", data["answer"], key)
            self.assertEqual(bool(data["link"]), bool(topic["link"]), key)

    def test_limits_come_from_the_code(self):
        with mock.patch("reservations.services.CANCEL_LIMIT_HOURS", 7):
            self.assertIn("7 hours before departure", self.ask("How do I cancel my booking?").json()["answer"])

    def test_personal_answers(self):
        question = TOPICS["verification"]["title"]
        self.assertTrue(self.ask(question).json()["answer"].startswith("An administrator compares"))      # visitor
        user = make_user()
        self.client.force_login(user)
        self.assertIn("missing", self.ask(question).json()["answer"])
        add_photos(user)
        self.assertIn("waiting for an administrator", self.ask(question).json()["answer"])
        user.verify_identity(make_admin())
        self.assertEqual(self.ask(question).json()["answer"], "Your identity is verified: your seal is on your profile.")

    def test_opening_the_chat_prepares_the_model(self):
        with mock.patch.object(chatbot, "warm_up") as warm_up:
            self.assertEqual(self.client.post(reverse("users:help_ask"), {"open": "1"}).status_code, 204)
        warm_up.assert_called_once()

    def test_bad_requests(self):
        self.assertEqual(self.ask("   ").status_code, 400)
        self.assertEqual(self.client.get(reverse("users:help_ask")).status_code, 405)

    def test_without_the_model_the_topics_still_work(self):
        with mock.patch.object(chatbot, "_get_model", side_effect=FileNotFoundError), self.assertLogs("users.ai.chatbot", "ERROR"):
            data = self.ask("anything at all").json()
        self.assertEqual(len(data["suggestions"]), len(TOPICS) - 2)

    def test_help_is_on_the_pages_of_visitors_and_members(self):
        self.assertContains(self.client.get(reverse("home")), 'id="help-bot"')
        self.client.force_login(make_user())
        self.assertContains(self.client.get(reverse("users:profile")), 'id="help-bot"')

    def test_a_changed_model_file_is_refused(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(sentences, "MODELS", Path(folder)), \
                mock.patch("urllib.request.urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value.read.return_value = b"not the model"
            with self.assertRaises(ValueError):
                sentences.download(say=lambda text: None)
            self.assertEqual(list(Path(folder).iterdir()), [])


@skipUnless(sentences.installed(), "run: python manage.py download_ai_models")
class ChatbotModelTests(BaseTest):
    def test_quality_on_unseen_questions(self):
        right = offered = wrong = off_topic_answered = 0
        about_coride = 0
        for line in UNSEEN_QUESTIONS:
            key, question = line.split("|")
            ranked = chatbot.classify(question)
            best, chance = ranked[0]
            answered = best != chatbot.OTHER and chance >= chatbot.SURE_FROM
            if key == chatbot.OTHER:
                off_topic_answered += answered
                continue
            about_coride += 1
            close = [k for k, _ in ranked if k not in chatbot.NOT_SUGGESTED][:3]
            right += answered and best == key
            wrong += answered and best != key
            offered += not answered and key in close
        self.assertGreaterEqual((right + offered) / about_coride, 0.75)
        self.assertLessEqual(wrong / about_coride, 0.10)
        self.assertLessEqual(off_topic_answered, 1)

    def test_english_and_french(self):
        user = make_user()
        for question, words in [("i forgot my password", "Forgot your password"), ("j'ai oublié mon mot de passe", "Forgot your password"),
                                ("comment annuler ma réservation", "before departure")]:
            self.assertIn(words, chatbot.answer(question, user)["answer"], question)

    def test_off_topic_question_gets_no_answer(self):
        self.assertIn("not sure", chatbot.answer("what is the weather in paris", make_user())["answer"])
