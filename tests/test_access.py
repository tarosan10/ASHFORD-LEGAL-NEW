"""Changing an ID in the URL must not open another user's records."""
from tests.support import ADMIN, DEMO_PASSWORD, MIKE, CHARLES, RACHEL, WALTER, AppTestCase


class AccessTests(AppTestCase):
    def test_other_clients_records(self):
        walter = self.uid(WALTER)
        charles = self.login(CHARLES)
        for review_id, in self.q("SELECT review_id FROM DOC_REVIEW WHERE client_id = ?", (walter,)):
            self.assertEqual(charles.get(f"/doc-reviews/{review_id}").status_code, 404)
            self.assertEqual(charles.get(f"/doc-reviews/{review_id}/document").status_code, 404)
        for case_id, invoice_id in self.q("SELECT case_id, invoice_id FROM `CASE` WHERE client_id = ?", (walter,)):
            self.assertEqual(charles.get(f"/cases/{case_id}/feedback").status_code, 404)
            self.assertEqual(self.post(charles, f"/payments/pay/{invoice_id}", {"method": "Card"}).status_code, 404)

    def test_other_attorneys_review(self):
        review_id = self.q("SELECT review_id FROM DOC_REVIEW WHERE attorney_id = ?", (self.uid(MIKE),))[0][0]
        rachel = self.login(RACHEL)
        self.assertEqual(rachel.get(f"/attorney/reviews/{review_id}").status_code, 404)
        self.assertEqual(rachel.get(f"/attorney/reviews/{review_id}/document").status_code, 404)

    def test_removed_lawyer_is_logged_out(self):
        admin = self.login(ADMIN)
        self.post(admin, "/admin/lawyers", {"name": "Z", "email": "z@z.test", "password": DEMO_PASSWORD,
                  "lawyer_type": "Managing Partner", "registration_number": "Z-1", "salary": "1", "expertise": "resume, résumé"})
        lawyer = self.login("z@z.test")
        uid = self.uid("z@z.test")
        self.assertEqual(self.q("SELECT COUNT(*) FROM LAWYER_EXPERTISE WHERE user_id = ?", (uid,))[0][0], 1)
        self.post(admin, f"/admin/lawyers/{uid}/delete")
        self.assertEqual(lawyer.get("/partner/feedback").status_code, 302)
