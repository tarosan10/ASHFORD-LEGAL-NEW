"""Features 8 and 9: leave application and decision."""
from tests.support import HARVEY, MIKE, RACHEL, AppTestCase


class LeaveTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.run_sql("UPDATE `CASE` SET status = 'Done' WHERE status = 'Ongoing'")

    def apply(self, client, end="2027-02-03", reasons=("Family", "Travel")):
        return self.post(client, "/attorney/leave",
                         {"start_date": "2027-02-01", "end_date": end, "reason": list(reasons)})

    def count(self):
        return self.q("SELECT COUNT(*) FROM LEAVE_REQUEST")[0][0]

    def newest(self):
        return self.q("SELECT leave_id, status, partner_id FROM LEAVE_REQUEST ORDER BY leave_id DESC LIMIT 1")[0]

    def test_apply_saves_reasons_and_rejects_bad_input(self):
        mike = self.login(MIKE)
        before = self.count()
        for bad in ({"end": "2027-01-01"}, {"reasons": ("  ",)}, {"reasons": ("Sick", "sick")}, {"end": "x"}):
            self.assertEqual(self.apply(mike, **bad).status_code, 400, bad)
        self.assertEqual(self.count(), before)
        self.assertEqual(self.apply(mike).status_code, 302)
        leave_id, status, partner = self.newest()
        self.assertEqual((status, partner), ("Pending", None))
        self.assertEqual(self.q("SELECT COUNT(*) FROM LEAVE_REASONS WHERE leave_id = ?", (leave_id,))[0][0], 2)

    def test_reason_failure_rolls_back(self):
        self.run_sql("CREATE TRIGGER boom BEFORE INSERT ON LEAVE_REASONS BEGIN SELECT RAISE(ABORT, 'x'); END")
        before = self.count()
        self.assertEqual(self.apply(self.login(MIKE)).status_code, 500)
        self.assertEqual(self.count(), before)

    def test_decide_once_and_roles(self):
        self.apply(self.login(RACHEL))
        leave_id = self.newest()[0]
        path = f"/partner/leave/{leave_id}/decide"
        self.assertEqual(self.post(self.login(MIKE), path, {"action": "approve"}).status_code, 403)
        harvey = self.login(HARVEY)
        self.post(harvey, path, {"action": "approve"})
        self.post(harvey, path, {"action": "reject", "rejection_reason": "No"})
        self.assertEqual(self.newest()[1:], ("Approved", self.uid(HARVEY)))

    def test_late_approve_on_a_rejected_leave_changes_nothing(self):
        self.apply(self.login(RACHEL))
        leave_id = self.newest()[0]
        self.run_sql("INSERT INTO CONSULTATION (consult_date, start_time, end_time, client_id, lawyer_id) "
                     "SELECT '2027-02-01', '10:00:00', '11:00:00', (SELECT MIN(user_id) FROM CLIENT), attorney_id "
                     f"FROM LEAVE_REQUEST WHERE leave_id = {leave_id}")
        sql = "SELECT consultation_id, lawyer_id FROM CONSULTATION ORDER BY consultation_id"
        harvey = self.login(HARVEY)
        path = f"/partner/leave/{leave_id}/decide"
        self.post(harvey, path, {"action": "reject", "rejection_reason": "Busy week"})
        before = self.q(sql)
        self.post(harvey, path, {"action": "approve"})
        self.assertEqual(self.q(sql), before)
        self.assertEqual(self.newest()[1], "Rejected")
