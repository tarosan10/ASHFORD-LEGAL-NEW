"""Declining a case."""
from tests.support import CHARLES, HARVEY, MIKE, AppTestCase


class DeclineTests(AppTestCase):
    def register(self, title):
        charles = self.login(CHARLES)
        self.post(charles, "/cases/new", {"title": title, "description": "d", "type_id": 1})
        return charles, *self.q("SELECT case_id, invoice_id FROM `CASE` WHERE title = ?", (title,))[0]

    def decline(self, client, case, **extra):
        return self.post(client, f"/partner/cases/{case}/decline",
                         {"category": "Conflict of interest", "details": "We act for the other side", **extra})

    def state(self, case):
        return tuple(self.q("SELECT cas.status, inv.status FROM `CASE` cas JOIN INVOICE inv ON inv.invoice_id = cas.invoice_id "
                            "WHERE cas.case_id = ?", (case,))[0])

    def test_unpaid_is_cancelled_and_client_sees_why(self):
        charles, case, invoice = self.register("One")
        harvey = self.login(HARVEY)
        self.decline(harvey, case, details=" ")
        self.assertEqual(self.state(case), ("Pending", "Due"))
        self.assertEqual(self.decline(self.login(MIKE), case).status_code, 403)
        self.decline(harvey, case)
        self.assertEqual(self.state(case), ("Declined", "Cancelled"))
        self.assertIn("We act for the other side", self.html(charles.get("/cases/")))
        self.post(charles, f"/payments/pay/{invoice}", {"method": "Card"})  # nothing to pay now
        self.assertFalse(self.q("SELECT 1 FROM PAYMENT WHERE invoice_id = ?", (invoice,)))

    def test_waiting_payment_blocks_and_paid_is_refunded(self):
        charles, case, invoice = self.register("Two")
        self.post(charles, f"/payments/pay/{invoice}", {"method": "Card"})
        harvey = self.login(HARVEY)
        self.decline(harvey, case)
        self.assertEqual(self.state(case), ("Pending", "Due"))
        self.run_sql("UPDATE PAYMENT SET admin_id = 1, verified_at = paid_at WHERE invoice_id = ?", (invoice,))
        self.run_sql("UPDATE INVOICE SET status = 'Paid' WHERE invoice_id = ?", (invoice,))
        self.decline(harvey, case)
        self.assertEqual(self.state(case), ("Declined", "Refunded"))
