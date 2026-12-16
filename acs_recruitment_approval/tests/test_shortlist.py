import io
from unittest.mock import patch
from zipfile import ZipFile

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user

from ..models.shortlist_evidence import cv_text, embeddings, evidence_report


@tagged("post_install", "-at_install")
class TestShortlist(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        group = "hr_recruitment.group_hr_recruitment_user"
        cls.hr = new_test_user(cls.env, login="qa_shortlist_hr", groups=group)
        cls.approver = new_test_user(cls.env, login="qa_shortlist_approver", groups=group)
        cls.employee = new_test_user(cls.env, login="qa_shortlist_employee", groups="base.group_user")
        cls.env.company.acs_vacancy_approver_id = cls.approver
        cls.job = cls.env["hr.job"].with_user(cls.hr).create({
            "name": "QA operations", "company_id": cls.env.company.id, "acs_reason": "QA coverage",
            "acs_eligibility": "Operations experience", "acs_selection": "Coordination skills",
        })
        cls.job.action_acs_submit()
        cls.job.with_user(cls.approver).action_acs_approve()
        cls.app = cls.env["hr.applicant"].with_user(cls.hr).create({
            "partner_name": "QA synthetic", "job_id": cls.job.id,
            "acs_application_lang_id": cls.env.ref("base.lang_en").id,
            "acs_eligibility_answer": "Three years in operations.", "acs_selection_answer": "I coordinated meetings.",
        })
        cls.next_stage = cls.env["hr.recruitment.stage"].create({
            "name": "QA Panel", "acs_require_shortlist": True, "sequence": 99, "job_ids": [Command.link(cls.job.id)],
        })

    def test_hr_decision_and_stage(self):
        self.app.action_acs_manual()
        with self.assertRaises(UserError):
            self.app.action_acs_confirm_shortlist()
        self.app.acs_review_note = "Verify the dates."
        self.app.action_acs_hold()
        with self.assertRaises(UserError), self.env.cr.savepoint():
            self.app.write({"stage_id": self.next_stage.id})
        self.app.action_acs_reopen_shortlist()
        self.app.acs_review_note = "Operations experience and coordination verified against the originals."
        self.app.action_acs_confirm_shortlist()
        self.assertEqual(self.app.acs_review_by, self.hr)
        self.app.write({"stage_id": self.next_stage.id})
        self.assertTrue(self.app.acs_review_current)

    def test_changed_inputs_require_a_fresh_review(self):
        self.app.action_acs_manual()
        self.app.acs_review_note = "Original evidence reviewed."
        self.app.acs_selection_answer = "Amended submission."
        self.assertFalse(self.app.acs_review_current)
        with self.assertRaises(UserError):
            self.app.action_acs_confirm_shortlist()
        self.app.action_acs_manual()
        self.assertFalse(self.app.acs_review_note)
        self.assertTrue(self.app.acs_review_current)

    def test_authorisation_and_record_integrity(self):
        with self.assertRaises(AccessError):
            self.app.with_user(self.employee).action_acs_suggest()
        with self.assertRaises(AccessError):
            self.app.write({"acs_review_status": "shortlisted"})
        app = self.env["hr.applicant"].with_context(default_acs_review_status="shortlisted").create({"partner_name": "Import QA"})
        self.assertEqual(app.acs_review_status, "open")
        with patch("requests.post") as outbound, self.assertRaises(UserError):
            self.app.action_acs_suggest()
        outbound.assert_not_called()
        self.assertEqual(self.app.acs_review_status, "open")

    def test_document_sources(self):
        buffer = io.BytesIO()
        with ZipFile(buffer, "w") as archive:
            archive.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>I coordinated tenders.</w:t></w:r></w:p></w:document>')
        att = self.env["ir.attachment"].create({"name":"test.docx", "raw":buffer.getvalue(), "res_model":"hr.applicant", "res_id":self.app.id})
        self.assertEqual(cv_text(att), ("I coordinated tenders.", ""))
        att.name = "damaged.pdf"
        self.assertFalse(cv_text(att)[0])
        self.assertTrue(cv_text(att)[1])

    def test_service_failure_and_uncertainty(self):
        company = self.env.company
        company.write({"acs_semantic_enabled":True, "acs_semantic_url":"https://qa.example.invalid/v1/embeddings","acs_semantic_model":"QA"})
        with patch("requests.post") as http:
            http.return_value.status_code = 200
            http.return_value.json.return_value = {"data": []}
            with self.assertRaises(UserError):
                embeddings(company, ["QA"])
        self.app.acs_selection_answer = False
        with patch("odoo.addons.acs_recruitment_approval.models.shortlist_evidence.embeddings", return_value=[[1.,0.],[0.,1.]]):
            report = evidence_report(self.app, [("Selection", "Coordination")])
        self.assertIn("no close passage", report)
        self.assertIn("No submitted CV", report)
        self.assertIn("Missing source", report)

    def test_reopened_vacancy_invalidates_confirmed_list(self):
        self.app.action_acs_manual()
        self.app.acs_review_note = "Verified criteria."
        self.app.action_acs_confirm_shortlist()
        self.job.action_acs_reopen()
        self.assertFalse(self.app.acs_review_current)
        self.assertFalse(self.env["hr.applicant"].search_count([
            ("id","=",self.app.id), ("acs_review_status","=","shortlisted"), ("acs_review_current","=",True)]))

    def test_negative_answer_and_manual_override(self):
        self.app.acs_eligibility_answer = "I have no experience managing warehouse inventory."
        self.app.acs_selection_answer = False
        with patch("odoo.addons.acs_recruitment_approval.models.shortlist_evidence.embeddings", return_value=[[1.0],[1.0]]):
            report = evidence_report(self.app, [("Eligibility","Warehouse inventory experience")])
        self.assertIn("Uncertain wording", report)
        self.assertIn(self.app.acs_eligibility_answer, report)
        self.app.action_acs_manual()
        self.app.acs_review_note = "Check the original documents."
        self.app.action_acs_manual()
        self.assertEqual(self.app.acs_review_note, "Check the original documents.")
