"""Feature 10 and the mark-case-Done action."""
from tests.support import ADMIN, HARVEY, MIKE, CHARLES, RACHEL, WALTER, AppTestCase

TITLE = "Trademark infringement claim"  # seed: Walter's Ongoing case, handled by Mike


class DashboardTests(AppTestCase):
    def status(self):
        return self.q("SELECT status FROM `CASE` WHERE title = ?", (TITLE,))[0][0]

    def done_path(self, title=TITLE):
        return "/attorney/cases/%d/done" % self.q("SELECT case_id FROM `CASE` WHERE title = ?", (title,))[0][0]

    def test_visibility_and_no_salary(self):
        titles = [t for t, in self.q("SELECT title FROM `CASE`")]
        for email, column in ((ADMIN, None), (HARVEY, None), (WALTER, "client_id"),
                              (CHARLES, "client_id"), (MIKE, "attorney_id"), (RACHEL, "attorney_id")):
            page = self.html(self.login(email).get("/dashboard/"))
            own = titles if column is None else [
                t for t, in self.q(f"SELECT title FROM `CASE` WHERE {column} = ?", (self.uid(email),))]
            for title in titles:
                self.assertEqual(title in page, title in own, (email, title))
            self.assertNotIn("salary", page.lower())

    def test_only_assigned_attorney_can_mark_done_once(self):
        self.post(self.login(RACHEL), self.done_path())
        self.assertEqual(self.status(), "Ongoing")
        self.run_sql("UPDATE INVOICE SET status = 'Paid' WHERE invoice_id = "
                     "(SELECT invoice_id FROM `CASE` WHERE title = ?)", (TITLE,))
        mike = self.login(MIKE)
        self.post(mike, self.done_path())
        self.assertEqual(self.status(), "Done")
        page = self.post(mike, self.done_path(), follow_redirects=True)
        self.assertIn("Only your own Ongoing case", self.html(page))

    def test_pending_case_cannot_be_done_and_roles(self):
        self.post(self.login(MIKE), self.done_path("Share purchase agreement review"))
        self.assertEqual(self.q("SELECT status FROM `CASE` WHERE title = 'Share purchase agreement review'")[0][0],
                         "Pending")
        self.assertEqual(self.post(self.login(HARVEY), self.done_path()).status_code, 403)
        self.assertEqual(self.app.test_client().get("/dashboard/").status_code, 302)
