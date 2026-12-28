"""Feature 13: client feedback."""
from tests.support import ADMIN, HARVEY, MIKE, CHARLES, WALTER, AppTestCase


class FeedbackTests(AppTestCase):
    def setUp(self):
        super().setUp()
        # the seed's Ongoing case (Walter's, handled by Mike), with no feedback yet
        self.case_id = self.q("SELECT case_id FROM `CASE` WHERE title = 'Trademark infringement claim'")[0][0]
        self.path = f"/cases/{self.case_id}/feedback"

    def count(self):
        return self.q("SELECT COUNT(*) FROM FEEDBACK WHERE case_id = ?", (self.case_id,))[0][0]

    def finish(self):
        self.run_sql("UPDATE `CASE` SET status = 'Done' WHERE case_id = ?", (self.case_id,))

    def send(self, client, rating=4):
        return self.post(client, self.path, {"rating": rating, "comment": "Very clear advice"},
                         follow_redirects=True)

    def test_only_done_own_case_once_with_valid_rating(self):
        walter = self.login(WALTER)
        self.send(walter)                                   # still Ongoing
        self.finish()
        self.assertEqual(self.send(self.login(CHARLES)).status_code, 404)
        self.send(walter, rating=6)
        self.assertEqual(self.count(), 0)
        self.send(walter)
        self.assertIn("already given feedback", self.html(self.send(walter)))
        self.assertEqual(self.count(), 1)

    def test_only_managing_partner_reads_all(self):
        self.finish()
        self.send(self.login(WALTER))
        self.assertIn("Very clear advice", self.html(self.login(HARVEY).get("/partner/feedback")))
        for email in (MIKE, ADMIN, CHARLES):
            self.assertEqual(self.login(email).get("/partner/feedback").status_code, 403, email)
