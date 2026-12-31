"""Features 1 and 2."""
from tests.support import ADMIN, DEMO_PASSWORD, HARVEY, MIKE, AppTestCase


class AdminTests(AppTestCase):
    def save(self, client, name="Tax", fee="900", **extra):
        return self.post(client, "/admin/case-types/save", {"type_name": name, "fee": fee, **extra})

    def types(self):
        return dict(self.q("SELECT type_name, fee FROM CASE_TYPE"))

    def test_case_types(self):
        admin = self.login(ADMIN)
        before = self.types()
        for name, fee in (("Tax", "0"), ("Tax", "-5"), ("Tax", "NaN"), ("Tax", "0.001"), ("corporate", "10")):
            self.save(admin, name, fee)
        self.assertEqual(self.types(), before)
        invoices = self.q("SELECT invoice_id, amount FROM INVOICE")
        type_id = self.q("SELECT type_id FROM CASE_TYPE WHERE type_name = 'Corporate'")[0][0]
        self.save(admin, "Corporate", "6000", type_id=type_id)
        self.assertEqual(self.types()["Corporate"], 6000)
        self.assertEqual(self.q("SELECT invoice_id, amount FROM INVOICE"), invoices)
        self.post(admin, f"/admin/case-types/{type_id}/delete")        # has cases
        self.assertIn("Corporate", self.types())
        self.save(admin)
        new_id = self.q("SELECT type_id FROM CASE_TYPE WHERE type_name = 'Tax'")[0][0]
        self.post(admin, f"/admin/case-types/{new_id}/delete")
        self.assertNotIn("Tax", self.types())

    def add(self, client, lawyer_type="General Attorney"):
        return self.post(client, "/admin/lawyers", {
            "name": "New Lawyer", "email": "new@ashfordlegal.test", "password": DEMO_PASSWORD,
            "lawyer_type": lawyer_type, "registration_number": "T-1", "desk_number": "D-1", "salary": "1000", "expertise": "Tax, tax, Trade"})

    def rows(self, table, user_id):
        return self.q(f"SELECT COUNT(*) FROM {table} WHERE user_id = ?", (user_id,))[0][0]

    def test_account_in_two_subclass_tables_cannot_log_in(self):
        uid = self.uid("mike.ross@ashfordlegal.test")
        self.run_sql("INSERT INTO MANAGING_PARTNER (user_id, appointed_date) VALUES (?, '2026-01-01')", (uid,))
        client = self.app.test_client()
        page = self.html(self.post(client, "/login", {"email": "mike.ross@ashfordlegal.test", "password": DEMO_PASSWORD}))
        self.assertIn("not set up correctly", page)

    def test_add_login_and_remove_lawyer(self):
        admin = self.login(ADMIN)
        self.assertEqual(self.add(admin).status_code, 302)
        self.assertEqual(self.add(admin).status_code, 400)   # duplicate email
        uid = self.uid("new@ashfordlegal.test")
        self.assertEqual((self.rows("GENERAL_ATTORNEY", uid), self.rows("MANAGING_PARTNER", uid),
                          self.rows("LAWYER_EXPERTISE", uid)), (1, 0, 2))
        self.login("new@ashfordlegal.test")
        self.post(admin, f"/admin/lawyers/{uid}/delete")
        for table in ("`USER`", "LAWYER", "GENERAL_ATTORNEY", "LAWYER_EXPERTISE"):
            self.assertEqual(self.rows(table, uid), 0, table)

    def test_referenced_lawyer_stays_and_failed_add_rolls_back(self):
        admin = self.login(ADMIN)
        for email in (MIKE, HARVEY):
            uid = self.uid(email)
            self.post(admin, f"/admin/lawyers/{uid}/delete")
            self.assertEqual(self.rows("LAWYER", uid), 1)
            self.assertGreater(self.rows("LAWYER_EXPERTISE", uid), 0)
        self.run_sql("CREATE TRIGGER boom BEFORE INSERT ON LAWYER_EXPERTISE BEGIN SELECT RAISE(ABORT, 'x'); END")
        self.assertEqual(self.add(admin).status_code, 500)
        self.assertFalse(self.q("SELECT 1 FROM `USER` WHERE email = 'new@ashfordlegal.test'"))

    def test_admin_only(self):
        for email in (MIKE, HARVEY):
            client = self.login(email)
            self.assertEqual(client.get("/admin/lawyers").status_code, 403)
            self.assertEqual(client.get("/admin/case-types").status_code, 403)


class SubtypeAttributeTests(AppTestCase):
    def add(self, email, **extra):
        data = {"name": "New Lawyer", "email": email, "password": "Temp1234!",
                "lawyer_type": "General Attorney", "registration_number": email.split("@")[0], "desk_number": email.split("@")[0][:10], "salary": "5000", "expertise": "Tax", **extra}
        return self.post(self.login(ADMIN), "/admin/lawyers", data)

    def stored(self, table, column, email):
        return self.q(f"SELECT t.{column} FROM {table} t JOIN `USER` usr ON usr.user_id = t.user_id WHERE usr.email = ?", (email,))

    def test_both_lawyer_types_store_a_registration_number(self):
        self.add("ga@x.test", registration_number="reg-77")
        self.add("mp@x.test", registration_number="REG-78", lawyer_type="Managing Partner")
        self.assertEqual(self.stored("LAWYER", "registration_number", "ga@x.test")[0][0], "REG-77")
        self.assertEqual(self.stored("LAWYER", "registration_number", "mp@x.test")[0][0], "REG-78")

    def test_missing_long_or_repeated_registration_number_is_refused(self):
        for bad in ("", "X" * 21, "reg-1001"):
            self.assertEqual(self.add("bad@x.test", registration_number=bad).status_code, 400)
        self.assertEqual(self.q("SELECT COUNT(*) FROM `USER` WHERE email = 'bad@x.test'")[0][0], 0)

    def test_attorney_desk_number_is_saved(self):
        self.add("desk@x.test", desk_number="d-7")
        self.assertEqual(self.stored("GENERAL_ATTORNEY", "desk_number", "desk@x.test")[0][0], "D-7")

    def test_missing_long_or_taken_desk_number_is_refused(self):
        for bad in ("", "X" * 11, "d-101"):
            self.assertEqual(self.add("bad@x.test", desk_number=bad).status_code, 400)
        self.assertEqual(self.q("SELECT COUNT(*) FROM `USER` WHERE email = 'bad@x.test'")[0][0], 0)

    def test_managing_partner_gets_an_appointed_date(self):
        self.add("mp@x.test", lawyer_type="Managing Partner")
        self.assertTrue(self.stored("MANAGING_PARTNER", "appointed_date", "mp@x.test")[0][0])
