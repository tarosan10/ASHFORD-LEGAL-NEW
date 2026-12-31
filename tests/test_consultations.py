"""Features 3 and 11."""
from datetime import date, datetime

from routes.consultations import upcoming_slots
from tests.support import ADMIN, DEMO_PASSWORD, HARVEY, MIKE, CHARLES, RACHEL, WALTER, AppTestCase


class ClientRegistrationTests(AppTestCase):
    def register(self, client):
        return self.post(client, "/admin/clients", {
            "name": "New Person", "email": "new@client.test", "password": DEMO_PASSWORD,
            "company_name": "New Co", "company_address": "Dhaka", "contact_phone": "0123"})

    def test_register_login_and_duplicate(self):
        admin = self.login(ADMIN)
        self.assertEqual(self.register(admin).status_code, 302)
        self.assertEqual(self.register(admin).status_code, 400)
        stored, = self.q("SELECT password_hash FROM `USER` WHERE email = 'new@client.test'")[0]
        self.assertNotIn(DEMO_PASSWORD, stored)
        self.login("new@client.test")

    def test_failed_client_insert_rolls_back_user(self):
        self.run_sql("CREATE TRIGGER boom BEFORE INSERT ON CLIENT BEGIN SELECT RAISE(ABORT, 'x'); END")
        self.assertEqual(self.register(self.login(ADMIN)).status_code, 500)
        self.assertFalse(self.q("SELECT 1 FROM `USER` WHERE email = 'new@client.test'"))


class ConsultationTests(AppTestCase):

    def setUp(self):
        super().setUp()
        self.run_sql("DELETE FROM CONSULTATION")  # these tests pick their own slots

    def book(self, client, slot, lawyer=MIKE):
        day, start, _ = slot
        return self.post(client, "/consultations/book", {
            "lawyer_id": self.uid(lawyer), "consult_date": day.isoformat(), "start_time": start[:5]},
            follow_redirects=True)

    def count(self):
        return self.q("SELECT COUNT(*) FROM CONSULTATION")[0][0]

    def test_slot_list_is_office_hours_only(self):
        slots = upcoming_slots(datetime(2026, 12, 24, 15, 30))  # a Thursday afternoon
        self.assertEqual(slots[0][:2], (date(2026, 12, 24), "16:00:00"))
        self.assertEqual(slots[1][:2], (date(2026, 12, 27), "10:00:00"))  # skips Fri and Sat
        self.assertEqual(len({d for d, _, _ in slots}), 7)

    def test_book_once_and_everyone_sees_booked(self):
        slot = upcoming_slots()[3]
        before = self.count()
        self.book(self.login(CHARLES), slot)
        self.assertIn("just been booked", self.html(self.book(self.login(WALTER), slot)))
        self.assertEqual(self.count(), before + 1)
        for email in (CHARLES, WALTER, HARVEY, ADMIN):
            page = self.html(self.login(email).get(f"/consultations/?lawyer_id={self.uid(MIKE)}"))
            self.assertIn("Booked", page, email)
        self.assertNotIn("Forstman Capital", self.html(self.login(WALTER).get(f"/consultations/?lawyer_id={self.uid(MIKE)}")))

    def test_managing_partner_cannot_be_booked(self):
        before = self.count()
        charles = self.login(CHARLES)
        self.assertIn("Choose a General Attorney", self.html(self.book(charles, upcoming_slots()[3], HARVEY)))
        self.assertEqual(self.count(), before)
        page = self.html(charles.get("/consultations/"))
        self.assertIn("<td>Mike", page)
        self.assertNotIn("<td>Harvey", page)

    def test_unlisted_slot_and_non_clients_refused(self):
        before = self.count()
        self.book(self.login(CHARLES), (date(2099, 1, 4), "10:00:00", None))
        self.book(self.login(CHARLES), (upcoming_slots()[0][0], "13:00:00", None))
        self.assertEqual(self.book(self.login(MIKE), upcoming_slots()[3]).status_code, 403)
        self.assertEqual(self.count(), before)

    def test_lawyer_is_notified_until_they_look(self):
        mike = self.login(MIKE)
        mike.get("/consultations/")
        self.book(self.login(CHARLES), upcoming_slots()[3])
        self.assertIn("1 new consultation booking", self.html(mike.get("/attorney/")))
        self.assertIn("Forstman Capital", self.html(mike.get("/consultations/")))
        self.assertNotIn("new consultation booking", self.html(mike.get("/attorney/")))
        self.assertNotIn("new consultation booking", self.html(self.login(RACHEL).get("/attorney/")))
