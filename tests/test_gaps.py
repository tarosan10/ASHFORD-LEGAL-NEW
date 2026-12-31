"""Leave, payment, cancellation and password rules."""
from datetime import date

from routes.consultations import upcoming_slots
from tests.support import ADMIN, DEMO_PASSWORD, HARVEY, MIKE, CHARLES, RACHEL, WALTER, AppTestCase


class GapTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.run_sql("DELETE FROM CONSULTATION")  # these tests pick their own slots

    def book(self, client, slot, lawyer):
        return self.post(client, "/consultations/book", {"lawyer_id": self.uid(lawyer),
                         "consult_date": slot[0].isoformat(), "start_time": slot[1][:5]}, follow_redirects=True)

    def test_leave_cancel_and_clash(self):
        self.run_sql("UPDATE `CASE` SET status = 'Done' WHERE status = 'Ongoing'")
        slot = upcoming_slots()[3]
        day = slot[0].isoformat()
        # drop the seeded Pending request so these dates are free
        self.run_sql("DELETE FROM LEAVE_REASONS WHERE leave_id = 1")
        self.run_sql("DELETE FROM LEAVE_REQUEST WHERE leave_id = 1")
        charles, mike, harvey = self.login(CHARLES), self.login(MIKE), self.login(HARVEY)
        self.book(charles, slot, MIKE)
        self.assertIn("already have a consultation", self.html(self.book(charles, slot, RACHEL)))
        self.post(mike, "/attorney/leave", {"start_date": day, "end_date": day, "reason": "x"})
        leave = self.q("SELECT MAX(leave_id) FROM LEAVE_REQUEST")[0][0]
        approve = f"/partner/leave/{leave}/decide"
        status = lambda: self.q("SELECT status FROM LEAVE_REQUEST WHERE leave_id = ?", (leave,))[0][0]
        booking = self.q("SELECT MAX(consultation_id) FROM CONSULTATION")[0][0]
        self.post(harvey, approve, {"action": "approve", **{f"case_{c}": self.uid(RACHEL) for c, in self.q(
            "SELECT case_id FROM `CASE` WHERE attorney_id = ? AND status = 'Ongoing'", (self.uid(MIKE),))}})
        self.assertEqual(status(), "Approved")  # the booking does not block it
        lawyers = [l for l, in self.q("SELECT lawyer_id FROM CONSULTATION WHERE client_id = ? AND consult_date = ?",
                                      (self.uid(CHARLES), day))]
        self.assertEqual(lawyers, [self.uid(RACHEL)])  # handed to the free colleague
        self.assertIn("not available", self.html(self.book(charles, slot, MIKE)))

    def test_booking_disappears_when_no_colleague_is_free(self):
        self.run_sql("UPDATE `CASE` SET status = 'Done' WHERE status = 'Ongoing'")
        self.run_sql("DELETE FROM LEAVE_REASONS WHERE leave_id = 1")
        self.run_sql("DELETE FROM LEAVE_REQUEST WHERE leave_id = 1")
        slot = upcoming_slots()[3]
        day = slot[0].isoformat()
        self.book(self.login(CHARLES), slot, MIKE)
        self.book(self.login(WALTER), slot, RACHEL)
        self.post(self.login(MIKE), "/attorney/leave", {"start_date": day, "end_date": day, "reason": "x"})
        leave = self.q("SELECT MAX(leave_id) FROM LEAVE_REQUEST")[0][0]
        page = self.post(self.login(HARVEY), f"/partner/leave/{leave}/decide", {"action": "approve"},
                         follow_redirects=True)
        self.assertIn("no colleague is free", self.html(page))
        self.assertFalse(self.q("SELECT 1 FROM CONSULTATION WHERE client_id = ? AND consult_date = ?",
                                (self.uid(CHARLES), day)))

    def test_leave_dates(self):
        self.run_sql("UPDATE `CASE` SET status = 'Done' WHERE status = 'Ongoing'")
        mike = self.login(MIKE)
        count = lambda: self.q("SELECT COUNT(*) FROM LEAVE_REQUEST")[0][0]
        before = count()
        for start in ("2000-01-01", "2090-01-01", "2090-01-01"):
            self.post(mike, "/attorney/leave", {"start_date": start, "end_date": "2090-01-02", "reason": "x"})
        self.assertEqual(count(), before + 1)

    def test_done_needs_payment(self):
        case, invoice = self.q("SELECT case_id, invoice_id FROM `CASE` WHERE title = 'Trademark infringement claim'")[0]
        status = lambda: self.q("SELECT status FROM `CASE` WHERE case_id = ?", (case,))[0][0]
        mike = self.login(MIKE)
        self.run_sql("UPDATE INVOICE SET status = 'Due' WHERE invoice_id = ?", (invoice,))
        self.post(mike, f"/attorney/cases/{case}/done")
        self.assertEqual(status(), "Ongoing")
        self.run_sql("UPDATE INVOICE SET status = 'Paid' WHERE invoice_id = ?", (invoice,))
        self.post(mike, f"/attorney/cases/{case}/done")
        self.assertEqual(status(), "Done")

    def test_passwords(self):
        charles = self.login(CHARLES)
        self.post(charles, "/account/password", {"current": "wrong", "new": "NewPass123!", "confirm": "NewPass123!"})
        self.login(CHARLES)
        r = self.post(charles, "/account/password",
                      {"current": DEMO_PASSWORD, "new": "NewPass123!", "confirm": "NewPass123!"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.post(charles, "/account/reset", {"user_id": 1, "new": "x" * 9}).status_code, 403)
        r = self.post(self.login(ADMIN), "/account/reset", {"user_id": self.uid(CHARLES), "new": DEMO_PASSWORD})
        self.assertEqual(r.status_code, 302)
        self.login(CHARLES)

    def test_approval_reassigns_cases(self):
        elena, mike = self.login(HARVEY), self.login(MIKE)
        mine = lambda: self.q("SELECT COUNT(*) FROM `CASE` WHERE attorney_id = ? AND status = 'Ongoing'",
                              (self.uid(MIKE),))[0][0]
        ids = [c for c, in self.q("SELECT case_id FROM `CASE` WHERE attorney_id = ? AND status = 'Ongoing'",
                                  (self.uid(MIKE),))]
        self.assertTrue(ids)
        self.post(mike, "/attorney/leave", {"start_date": "2090-01-01", "end_date": "2090-01-02", "reason": "Sick"})
        leave = self.q("SELECT MAX(leave_id) FROM LEAVE_REQUEST")[0][0]
        path = f"/partner/leave/{leave}/decide"
        status = lambda: self.q("SELECT status FROM LEAVE_REQUEST WHERE leave_id = ?", (leave,))[0][0]
        self.post(elena, path, {"action": "approve"})
        self.assertEqual((status(), mine()), ("Pending", len(ids)))
        self.post(elena, path, {"action": "approve", **{f"case_{c}": self.uid(RACHEL) for c in ids}})
        self.assertEqual((status(), mine()), ("Approved", 0))
        # Mike now has leave ahead, so the case cannot be moved back
        self.post(elena, f"/partner/cases/{ids[0]}/reassign", {"attorney_id": self.uid(MIKE)})
        self.assertEqual(mine(), 0)

    def test_only_partner_reassigns(self):
        case = self.q("SELECT case_id FROM `CASE` WHERE status = 'Ongoing'")[0][0]
        r = self.post(self.login(MIKE), f"/partner/cases/{case}/reassign", {"attorney_id": self.uid(RACHEL)})
        self.assertEqual(r.status_code, 403)

    def test_login_locks_after_five_failures(self):
        client = self.app.test_client()
        attempt = lambda pw: self.post(client, "/login", {"email": CHARLES, "password": pw})
        client.get("/login")
        for _ in range(5):
            self.assertEqual(attempt("wrong").status_code, 200)
        self.assertEqual(attempt(DEMO_PASSWORD).status_code, 429)
        self.post(self.login(ADMIN), "/account/reset", {"user_id": self.uid(CHARLES), "new": DEMO_PASSWORD})
        self.assertEqual(attempt(DEMO_PASSWORD).status_code, 302)

    def test_rejection_needs_and_shows_reason(self):
        harvey = self.login(HARVEY)
        row = lambda: self.q("SELECT status, rejection_reason FROM LEAVE_REQUEST WHERE leave_id = 1")[0]
        self.post(harvey, "/partner/leave/1/decide", {"action": "reject", "rejection_reason": "  "})
        self.assertEqual(tuple(row()), ("Pending", None))
        self.post(harvey, "/partner/leave/1/decide", {"action": "reject", "rejection_reason": "Hearing that week"})
        self.assertEqual(tuple(row()), ("Rejected", "Hearing that week"))
        self.assertIn("Hearing that week", self.html(self.login(MIKE).get("/attorney/leave")))

    def test_leave_status_only_for_admin_and_partner(self):
        self.run_sql("UPDATE LEAVE_REQUEST SET status = 'Approved', partner_id = ?, "
                     "start_date = '2000-01-01', end_date = '2099-01-01' WHERE leave_id = 1", (self.uid(HARVEY),))
        for email, paths in ((ADMIN, ("/dashboard/", "/admin/lawyers", "/consultations/")),
                             (HARVEY, ("/dashboard/", "/partner/cases", "/consultations/"))):
            client = self.login(email)
            for path in paths:
                self.assertIn("On leave", self.html(client.get(path)), (email, path))
        for email in (CHARLES, RACHEL):
            client = self.login(email)
            for path in ("/dashboard/", "/consultations/"):
                self.assertNotIn("On leave", self.html(client.get(path)), (email, path))
