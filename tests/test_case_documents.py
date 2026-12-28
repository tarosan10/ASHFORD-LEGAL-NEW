"""PDFs attached at case registration."""
from tests.support import ADMIN, HARVEY, MIKE, CHARLES, RACHEL, PDF_BYTES, WALTER, AppTestCase, pdf_upload


class CaseDocumentTests(AppTestCase):
    def register(self, client, files):
        return self.post(client, "/cases/new", {"title": "With files", "description": "d",
                                                "type_id": 1, "documents": files})

    def count(self, table):
        return self.q(f"SELECT COUNT(*) FROM {table}")[0][0]

    def test_optional_saved_and_limited(self):
        charles = self.login(CHARLES)
        before = self.count("`CASE`"), self.count("INVOICE")
        for files in ([pdf_upload() for _ in range(4)], [pdf_upload(), pdf_upload("a.pdf", b"not a pdf")],
                      [pdf_upload("big.pdf", PDF_BYTES + b"0" * (5 * 1024 * 1024))]):
            self.assertEqual(self.register(charles, files).status_code, 400)
        self.assertEqual((self.count("`CASE`"), self.count("INVOICE")), before)
        self.assertEqual(self.register(charles, []).status_code, 302)
        self.assertEqual(self.count("CASE_DOCUMENT"), 0)
        self.assertEqual(self.register(charles, [pdf_upload() for _ in range(3)]).status_code, 302)
        self.assertEqual(self.count("CASE_DOCUMENT"), 3)

    def test_who_can_download(self):
        self.register(self.login(CHARLES), [pdf_upload("evidence.pdf")])
        doc, case = self.q("SELECT document_id, case_id FROM CASE_DOCUMENT")[0]
        path = f"/cases/documents/{doc}"
        harvey = self.login(HARVEY)
        self.assertEqual(self.login(MIKE).get(path).status_code, 404)  # not assigned yet
        self.assertIn("evidence.pdf", self.html(harvey.get("/partner/cases")))
        self.post(harvey, f"/partner/cases/{case}/assign", {"attorney_id": self.uid(MIKE)})
        for email in (CHARLES, HARVEY, MIKE):
            client = self.login(email)
            self.assertTrue(client.get(path).data.startswith(b"%PDF-"), email)
            self.assertIn("evidence.pdf", self.html(client.get("/dashboard/")))
        for email in (WALTER, RACHEL, ADMIN):
            client = self.login(email)
            self.assertEqual(client.get(path).status_code, 404, email)
            self.assertNotIn("evidence.pdf", self.html(client.get("/dashboard/")))
