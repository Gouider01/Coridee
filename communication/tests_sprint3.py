"""Module 5 - Sprint 3 · story 5.5 (insults blocked).  python manage.py test communication

POLITE and INSULTS were written after the model was trained. Never copy them into ai/examples.py,
or the test would no longer measure anything.
"""
from datetime import timedelta
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .ai import insults
from .ai.examples import INSULTS as LEARNT_INSULTS, POLITE as LEARNT_POLITE
from .forms import ReviewForm
from .identity import participant_for_user
from .models import Message
from .moderation import is_blocked
from .services import create_message, edit_message, open_conversation
from .tests_sprint2 import make_user

POLITE = [
    "Salut ! Je pars de Tunis vers 8h, on peut se rejoindre au rond-point Bardo ?",
    "Il me reste deux places et un petit coffre.",
    "Vous acceptez les paiements en espèces ?",
    "Très bon conducteur, voiture propre, je recommande",
    "Le trajet a duré quatre heures au lieu de deux, quelle galère",
    "Chauffeur pas très bavard mais sérieux",
    "Honnêtement déçu : il a changé le prix à l'arrivée",
    "Elle a fumé tout le trajet malgré mes remarques",
    "J'ai laissé mes lunettes sur la banquette arrière",
    "Le siège était cassé et la ceinture bloquée",
    "Il a freiné brusquement plusieurs fois, j'ai eu peur",
    "Je suis enceinte, on peut faire une pause ?",
    "Attention au chien en descendant",
    "Le péage est inclus dans le prix ?",
    "Mince, j'ai raté le bus, vous êtes parti ?",
    "On était serrés comme des sardines à l'arrière",
    "Je suis libyen, est-ce que mon passeport suffit ?",
    "Désolé pour le retard, ma fille est tombée malade",
    "Mon immatriculation est 123 TU 4567",
    "Appelez-moi au 22 111 222",
    "Le gros sac bleu est à moi",
    "Hey, is the seat still free for Friday?",
    "Great company and smooth ride",
    "He was rude to the other passengers and never apologised",
    "The seat belt did not work, please fix it",
    "I waited in the rain for forty minutes",
    "Honestly a boring trip but we arrived safely",
    "Can my grandmother sit in front, she is old",
    "My flight lands at 6, can you wait a bit?",
    "I will wear a white hat",
    "Beware of the black cat, he sleeps under the car",
    "The trip was hell because of the traffic",
    "Not worth the money",
    "He charged me more than the agreed price, unfair",
    "Do you smoke in the car?",
    "Sbe7 el khir, mazelt 3andek blasa lel jem3a?",
    "Nji m3a s7abi, a7na zouz",
    "Tnajem to9ef 9oddem el jami3a?",
    "El karhba behya w el jaw 7lou",
    "W9efna barcha marrat fel tri9",
    "Ja m5ar se3a w ma 3tathernich",
    "Rkebna fi karhba 9dima barcha",
    "Nsit portable mte3i fel karhba",
    "El 7keya wadh7a, chokran",
    "Bel7a9 theman barcha 3la tri9 9sir",
    "3andi zouz sghar m3aya",
    "Kelbi sghir w hedi, najem njibou?",
    "Wa9teli tousel ab3athli message",
    "Cha3ri a7mar bech ta3rafni",
    "Lebes jaket kahla",
    "Mridht bel karhba, sami7ouni",
    "El 7al s5oun lyoum",
    "Marhbe bik, tfadhal",
    "صباح الخير، مازالت عندك بلاصة للجمعة؟",
    "نجي مع صاحبي، أحنا زوز",
    "الكرهبة باهية والجو حلو",
    "وقفنا برشا مرات في الطريق",
    "جا متأخر ساعة وما اعتذرش",
    "نسيت التليفون متاعي في الكرهبة",
    "كلبي صغير وهادي، نجم نجيبو؟",
    "لابسة جاكيت كحلة",
    "هل يمكن التوقف في سوسة؟",
    "السائق لم يعتذر عن التأخير",
    "الطريق طويلة، خذ معاك الماء",
    "سيارتي حمراء",
    "Je monte à Sfax, je descends à Gabès, et j'aurai une valise moyenne avec moi. Est-ce que le coffre a assez de place ? Sinon je la garde sur mes genoux, aucun souci.",
    "Bonsoir. Je confirme pour demain. Nous serons deux, ma sœur et moi. On vous attend devant la poste. Merci beaucoup et bonne soirée.",
    "Super trajet ! Le conducteur est ponctuel, la voiture confortable. Seul bémol : la musique un peu forte. Je repartirai avec lui.",
    "Good morning. I have a question about the stop in Kairouan. How long do we stay there? I would like to buy some makroudh for my family.",
]

INSULTS = [
    "Mais quel abruti ce type",
    "Vous êtes un menteur et un connard",
    "t'es vraiment trop con",
    "FERME TA GUEULE",
    "c0nnard",
    "Bande de cons",
    "Tu n'es qu'un sale voleur",
    "Conducteur imbécile, il a failli nous tuer",
    "Va crever espèce de merde",
    "Ta mère la pute",
    "Cette conductrice est une salope",
    "pauvre idiot incapable de lire une carte",
    "Dégage sale étranger",
    "connnnard",
    "c o n n a r d",
    "you're a fucking idiot",
    "What a stupid cow",
    "the driver is an a$$hole",
    "Kill yourself",
    "You are worthless garbage",
    "shut up bitch",
    "absolute moron, do not travel with him",
    "piece of shit driver",
    "you dumb idiot answer me",
    "I hope you crash and die",
    "ya klab",
    "rak kalb",
    "barra ya 7mar",
    "hak 7mar ma tefhemch",
    "ya wled el 9a7ba",
    "wled l kahba win rak",
    "nik omok",
    "ya zebi jaweb",
    "ya mibouna",
    "9a7boun",
    "ya bhim ma tjich fel wa9t",
    "sakker fommek ya bhim",
    "el chauffeur mahboul w bhim",
    "ya sare9 ya kalb raja3li flousi",
    "inti w bouk klab",
    "yna3n bouk",
    "ya t7an ya weld el 9a7ba",
    "ya k a l b",
    "ya5i enti 7mar",
    "ya hayawen chbik",
    "يا كلب رجعلي فلوسي",
    "الشيفور بهيم وما يفهمش",
    "برا يا حمار",
    "يا ولد القحبة وينك",
    "انت ميبون",
    "يا طحان جاوبني",
    "يلعن بوك",
    "نيك أمك يا كلب",
    "انتوما كلاب",
    "ياخي انت حمار",
    "السائق غبي وحقير",
    "Bonjour, je vous ai attendu une heure devant la gare avec mes bagages. Vous n'avez pas répondu au téléphone. Vous êtes un gros connard. Je vais demander un remboursement au site.",
    "The car was fine and the music was good, but the man who drove is a complete asshole who insulted my sister during the whole trip, and I will never book again.",
    "Stannitek se3a 9oddem el gare w ma jitch, w ma jawebtnich fel telifoun, ya kalb ya sare9, w taw nheb flousi",
]


class QualityTests(SimpleTestCase):
    def check(self):
        insults.is_insult.cache_clear()
        blocked = [text for text in POLITE if insults.is_insult(text)]
        missed = [text for text in INSULTS if not insults.is_insult(text)]
        insults.is_insult.cache_clear()
        self.assertLessEqual(len(blocked), 1, blocked)
        self.assertLessEqual(len(missed), len(INSULTS) * 0.15, missed)

    def test_sentences_never_seen(self):
        self.assertFalse(set(POLITE + INSULTS) & set(LEARNT_POLITE + LEARNT_INSULTS))
        self.check()

    def test_without_the_sentence_network(self):
        with patch("users.ai.sentences.installed", return_value=False):
            self.check()

    def test_disguises(self):
        for text in ("c0nnard", "connnnnard", "c o n n a r d", "CONNARD!!!", "يا كـــلب"):
            self.assertTrue(insults.is_insult(text), text)

    def test_an_insult_cannot_hide_in_a_long_text(self):
        polite = "Bonjour, je serai devant la gare à huit heures avec une petite valise. " * 6
        self.assertFalse(insults.is_insult(polite))
        self.assertTrue(insults.is_insult(polite + "Tu es un connard. " + polite))

    def test_nothing_to_read(self):
        for text in ("", "   ", "👍", "...", "22 111 222"):
            self.assertFalse(insults.is_insult(text), text)

    def test_a_fault_lets_the_message_pass(self):
        with patch.object(insults, "scores", side_effect=RuntimeError), self.assertLogs(insults.logger, "ERROR"):
            self.assertFalse(insults.is_insult("a sentence that is not in the cache"))


class SiteTests(TestCase):
    def setUp(self):
        self.driver, self.passenger = make_user("d@example.com", "Leila", user_type="DRIVER"), make_user("p@example.com", "Sami")
        self.conversation = open_conversation(reservation_reference="R1", trip_reference="1", passenger=self.passenger,
                                              driver=self.driver, departure_at=timezone.now() + timedelta(days=1))
        self.sender = participant_for_user(self.passenger)

    def send(self, content):
        return create_message(conversation=self.conversation, sender=self.sender, content=content)

    def test_messages(self):
        with self.assertRaisesMessage(ValidationError, "it looks insulting"):
            self.send("ya kalb")
        self.assertEqual(Message.objects.count(), 0)
        message = self.send("Aslema, win net9ablou?")
        with self.assertRaisesMessage(ValidationError, "it looks insulting"):
            edit_message(message=message, sender=self.sender, content="Espèce d'idiot")

    def test_message_page(self):
        self.client.force_login(self.passenger)
        url = reverse("communication:send_message", args=[self.conversation.pk])
        self.client.post(url, {"content": "Va te faire foutre"})
        self.assertEqual(Message.objects.count(), 0)
        self.client.post(url, {"content": "Je suis devant la gare"})
        self.assertEqual(Message.objects.count(), 1)

    def test_reviews(self):
        refused = ReviewForm({"rating": 1, "comment": "Le chauffeur est un connard"})
        self.assertIn("it looks insulting", refused.errors["comment"][0])
        self.assertTrue(ReviewForm({"rating": 1, "comment": "Très en retard et voiture sale"}).is_valid())

    def test_the_list_of_words_still_works(self):
        with override_settings(COMMUNICATION_AI_FILTER=False, COMMUNICATION_BLOCKED_TERMS="pastèque"):
            self.assertTrue(is_blocked("Quelle PASTEQUE !"))
            self.assertFalse(is_blocked("ya kalb"))
        self.assertTrue(is_blocked("ya kalb"))
