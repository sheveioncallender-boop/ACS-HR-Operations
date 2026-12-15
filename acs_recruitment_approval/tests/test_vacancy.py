from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged("post_install", "-at_install")
class TestVacancyApproval(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        officer = "hr_recruitment.group_hr_recruitment_user"
        cls.requester = new_test_user(cls.env, login="acs_requester", groups=officer)
        cls.reviewer = new_test_user(cls.env, login="acs_reviewer", groups=officer)
        cls.company.acs_vacancy_approver_id = cls.reviewer
        cls.job = cls.env["hr.job"].with_user(cls.requester).create({
            "name": "QA Operations Officer", "company_id": cls.company.id,
            "acs_reason": "Provide coverage for the operations desk.",
        })
        cls.activity_type = cls.env.ref("acs_recruitment_approval.activity_review_vacancy")

    def test_submit_return_resubmit_approve_and_publish(self):
        job = self.job
        with self.assertRaises(UserError):
            job.website_publish_button()
        job.action_acs_submit()
        self.assertEqual(job.acs_request_state, "pending")
        activity = job.activity_ids.filtered(lambda a: a.activity_type_id == self.activity_type)
        self.assertEqual(activity.user_id, self.reviewer)
        with self.assertRaises(AccessError):
            job.action_acs_approve()
        with self.assertRaises(UserError):
            job.write({"is_published": True})
        job.with_user(self.reviewer).action_acs_return()
        self.assertEqual(job.acs_request_state, "returned")
        self.assertFalse(activity.active)
        self.assertIn("returned for revision", activity.feedback)
        job.acs_reason = "Cover the approved operations desk shifts."
        job.action_acs_submit()
        job.with_user(self.reviewer).action_acs_approve()
        self.assertEqual(job.acs_decided_by, self.reviewer)
        self.assertTrue(job.acs_decided_at)
        self.assertFalse(job.is_published)
        self.assertFalse(job.activity_ids.filtered(lambda a: a.activity_type_id == self.activity_type))
        with self.assertRaises(UserError):
            job.with_user(self.reviewer).action_acs_approve()
        self.assertTrue(job.sudo().website_publish_button())
        with self.assertRaises(UserError):
            job.action_acs_reopen()
        self.assertFalse(job.sudo().website_publish_button())
        job.action_acs_reopen()
        self.assertEqual(job.acs_request_state, "draft")
        with self.assertRaises(UserError):
            job.write({"website_published": True})

    def test_configuration_and_submission(self):
        job = self.job
        self.company.acs_vacancy_approver_id = False
        with self.assertRaises(UserError):
            job.action_acs_submit()
        self.company.acs_vacancy_approver_id = self.requester
        with self.assertRaises(UserError):
            job.action_acs_submit()
        self.company.acs_vacancy_approver_id = self.reviewer
        job.acs_reason = "  "
        with self.assertRaises(UserError):
            job.action_acs_submit()
        self.assertEqual(job.acs_request_state, "draft")

    def test_import_copy_and_material_changes(self):
        job = self.job
        with self.assertRaises(AccessError):
            job.write({"acs_request_state": "approved"})
        with self.assertRaises(UserError):
            job.create({"name": "Already public", "website_published": True})
        duplicate = job.with_context(default_acs_request_state="approved", default_is_published=True).copy({"name": "Copied vacancy"})
        self.assertEqual(duplicate.acs_request_state, "draft")
        self.assertFalse(duplicate.is_published)
        self.assertFalse(duplicate.acs_reason)
        job.action_acs_submit()
        with self.assertRaises(UserError):
            job.write({"acs_reason": "Another position"})
        job.with_user(self.reviewer).action_acs_approve()
        with self.assertRaises(UserError):
            job.write({"name": "Different vacancy"})
        job.sudo().write({"is_published": True})
        job.sudo().action_archive()
        self.assertFalse(job.is_published)
        self.assertEqual(job.acs_request_state, "draft")
        job.sudo().action_unarchive()
        with self.assertRaises(UserError):
            job.sudo().write({"is_published": True})
