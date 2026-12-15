import io
import zipfile

from odoo.tests import TransactionCase, tagged

from ..controllers.application import valid_document


@tagged("post_install", "-at_install")
class TestApplication(TransactionCase):

    def test_document_types_for_cv_and_evidence(self):
        self.assertTrue(valid_document(b"%PDF-1.4", ".pdf", False))
        self.assertFalse(valid_document(b"plain text", ".pdf", False))
        self.assertFalse(valid_document(b"not a document", ".docx", True))
        self.assertFalse(valid_document(b"\x89PNG\r\n\x1a\n", ".png", False))
        self.assertTrue(valid_document(b"\x89PNG\r\n\x1a\n", ".png", True))
        document = io.BytesIO()
        with zipfile.ZipFile(document, "w") as archive:
            archive.writestr("[Content_Types].xml", "<Types/>")
            self.assertFalse(valid_document(document.getvalue(), ".docx", False))
            archive.writestr("word/document.xml", "<document/>")
        self.assertTrue(valid_document(document.getvalue(), ".docx", False))

    def test_internal_applicant_does_not_get_portal_receipt(self):
        app = self.env["hr.applicant"].create({"partner_name": "QA Internal Applicant", "email_from": "internal@example.invalid"})
        self.assertFalse(app.acs_application_lang_id)
        self.assertFalse(self.env["mail.mail"].search_count([("model", "=", "hr.applicant"), ("res_id", "=", app.id),
                                                             ("subject", "ilike", "Application received for")]))
