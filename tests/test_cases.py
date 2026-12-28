"""Features 4 and 5, plus paying a new case invoice through Feature 12."""
from tests.support import ADMIN, HARVEY, MIKE, CHARLES, WALTER, AppTestCase


class CaseTests(AppTestCase):
    def register(self, client, **extra):
        type_id, = self.q("SELECT type_id FROM CASE_TYPE WHERE type_name = 'Family Law'")[0]
        data = {"title": "New matter", "description": "Details", "type_id": type_id, **extra}
        return self.post(client, "/cases/new", data)

    def case(self):
        return self.q("SELECT case_id, status, attorney_id, partner_id, assigned_date, invoice_id "
                      "FROM `CASE` WHERE title = 'New matter'")[0]

    def test_register_takes_fee_from_type_and_is_private(self):
        charles = self.login(CHARLES)
        self.assertEqual(self.register(charles, amount="1").status_code, 302)
        _, status, attorney, partner, assigned, invoice = self.case()
        self.assertEqual((status, attorney, partner, assigned), ("Pending", None, None, None))
        self.assertEqual(self.q("SELECT amount, status FROM INVOICE WHERE invoice_id = ?", (invoice,))[0],
                         (2000, "Due"))
        self.assertIn("New matter", self.html(charles.get("/cases/")))
        self.assertNotIn("New matter", self.html(self.login(WALTER).get("/cases/")))

    def test_bad_type_creates_nothing(self):
        before = self.q("SELECT COUNT(*) FROM INVOICE")
        self.assertEqual(self.register(self.login(CHARLES), type_id=999).status_code, 400)
        self.assertEqual(self.q("SELECT COUNT(*) FROM INVOICE"), before)

    def test_failed_case_insert_rolls_back_invoice(self):
        self.run_sql("CREATE TRIGGER boom BEFORE INSERT ON `CASE` BEGIN SELECT RAISE(ABORT, 'x'); END")
        before = self.q("SELECT COUNT(*) FROM INVOICE")
        self.assertEqual(self.register(self.login(CHARLES)).status_code, 500)
        self.assertEqual(self.q("SELECT COUNT(*) FROM INVOICE"), before)

    def test_assign_once_without_payment(self):
        self.register(self.login(CHARLES))
        case_id = self.case()[0]
        harvey = self.login(HARVEY)
        path = f"/partner/cases/{case_id}/assign"
        self.post(harvey, path, {"attorney_id": self.uid(HARVEY)})  # not a General Attorney
        self.assertEqual(self.case()[1], "Pending")
        self.post(harvey, path, {"attorney_id": self.uid(MIKE)})
        self.post(harvey, path, {"attorney_id": self.uid("rachel.zane@ashfordlegal.test")})
        _, status, attorney, partner, assigned, _ = self.case()
        self.assertEqual((status, attorney, partner), ("Ongoing", self.uid(MIKE), self.uid(HARVEY)))
        self.assertIsNotNone(assigned)

    def test_roles(self):
        self.assertEqual(self.login(MIKE).get("/partner/cases").status_code, 403)
        self.assertEqual(self.login(HARVEY).get("/cases/new").status_code, 403)

    def test_new_case_invoice_can_be_paid_and_verified(self):
        charles = self.login(CHARLES)
        self.register(charles)
        invoice = self.case()[5]
        self.post(charles, f"/payments/pay/{invoice}", {"method": "Card"})
        payment, = self.q("SELECT payment_id FROM PAYMENT WHERE invoice_id = ?", (invoice,))[0]
        self.post(self.login(ADMIN), f"/payments/admin/{payment}/verify")
        self.assertEqual(self.q("SELECT status FROM INVOICE WHERE invoice_id = ?", (invoice,))[0][0], "Paid")
