"""The demo data stays usable on any day, and the seed checks accept a refunded case."""
from tests.support import ROOT, AppTestCase


class SeedTests(AppTestCase):
    def test_demo_dates_follow_today(self):
        upcoming = self.q("SELECT COUNT(*) FROM CONSULTATION WHERE consult_date > date('now')")[0][0]
        self.assertEqual(upcoming, 4)
        self.assertEqual(self.q("SELECT COUNT(*) FROM LEAVE_REQUEST WHERE status = 'Pending' "
                                "AND start_date > date('now')")[0][0], 1)

    def test_checks_accept_a_declined_paid_case(self):
        case, invoice = self.q("SELECT case_id, invoice_id FROM `CASE` WHERE status = 'Pending' "
                               "AND invoice_id = 1")[0]
        partner = self.q("SELECT user_id FROM MANAGING_PARTNER")[0][0]
        admin = self.q("SELECT user_id FROM ADMIN")[0][0]
        client = self.q("SELECT client_id FROM `CASE` WHERE case_id = ?", (case,))[0][0]
        self.run_sql("INSERT INTO PAYMENT (amount, method, invoice_id, admin_id, verified_at, client_id) "
                     "SELECT amount, 'Card', invoice_id, ?, datetime('now'), ? FROM INVOICE "
                     "WHERE invoice_id = ?", (admin, client, invoice))
        self.run_sql("UPDATE `CASE` SET status = 'Declined', partner_id = ?, decline_reason = 'x' "
                     "WHERE case_id = ?", (partner, case))
        self.run_sql("UPDATE INVOICE SET status = 'Refunded' WHERE invoice_id = ?", (invoice,))
        text = (ROOT / "sql" / "seed.sql").read_text(encoding="utf-8").split("-- VERIFICATION:")[1]
        for number in (3, 5):
            query = text.split(f"-- Check {number}:")[1]
            query = query[query.index("SELECT"):].split(";")[0]
            self.assertEqual(self.q(query), [], f"check {number}")
