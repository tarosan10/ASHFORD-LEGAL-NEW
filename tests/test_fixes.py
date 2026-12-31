"""Leave blocks accepting a review, lock order, and duplicate saves."""
import inspect
import unittest

from tests.support import ADMIN, DEMO_PASSWORD, HARVEY, MIKE, AppTestCase


class FixTests(AppTestCase):
    def test_attorney_on_leave_today_cannot_accept_a_review(self):
        mike = self.login(MIKE)
        review = self.review_id("Non-disclosure agreement")     # paid and Pending
        self.run_sql("INSERT INTO LEAVE_REQUEST (start_date, end_date, status, attorney_id, partner_id) "
                     "VALUES ('2000-01-01', '2999-01-01', 'Approved', ?, ?)", (self.uid(MIKE), self.uid(HARVEY)))
        page = self.html(self.post(mike, f"/attorney/reviews/{review}/accept", follow_redirects=True))
        self.assertIn("on approved leave", page)
        self.assertEqual(self.q("SELECT status FROM DOC_REVIEW WHERE review_id = ?", (review,))[0][0], "Pending")

    def test_verify_and_reject_lock_the_invoice_before_the_payment(self):
        from routes import payments
        for view in (payments.admin_verify, payments.admin_reject):
            source = inspect.getsource(view)
            self.assertLess(source.index("FROM INVOICE WHERE invoice_id = %s FOR UPDATE"),
                            source.index("FROM PAYMENT WHERE payment_id = %s FOR UPDATE"))

    def test_duplicate_that_slips_past_the_check_is_not_a_server_error(self):
        # A trigger saves the same value just before the app does, like a second click.
        admin = self.login(ADMIN)
        self.run_sql("CREATE TRIGGER boom BEFORE INSERT ON `USER` BEGIN SELECT RAISE(ABORT, 'dup'); END")
        r = self.post(admin, "/admin/clients", {"name": "N", "email": "n@x.test", "password": DEMO_PASSWORD,
                      "company_name": "C", "company_address": "A", "contact_phone": "1"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("already registered", self.html(r))


if __name__ == "__main__":
    unittest.main()
