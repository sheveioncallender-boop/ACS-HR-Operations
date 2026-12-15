from odoo import Command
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
        cls.website = cls.env["website"].search([], limit=1)
        french = cls.env["res.lang"]._activate_lang("fr_FR")
        spanish = cls.env["res.lang"]._activate_lang("es_ES")
        cls.website.language_ids = [Command.link(french.id), Command.link(spanish.id)]
        cls.job.website_id = cls.website
        for field, values in {
            "name": {"fr_FR": "Chargé des opérations", "es_ES": "Oficial de operaciones"},
            "acs_eligibility": {"en_US": "Two years of experience.", "fr_FR": "Deux ans d’expérience.", "es_ES": "Dos años de experiencia."},
            "acs_selection": {"en_US": "Coordination skills.", "fr_FR": "Aptitude à la coordination.", "es_ES": "Capacidad de coordinación."},
        }.items():
            cls.job.update_field_translations(field, values)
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


    def test_missing_translation_blocks_approved_publication(self):
        job = self.job
        job.update_field_translations("acs_selection", {"es_ES": False})
        self.assertTrue(job.with_context(lang="es_ES").acs_selection)  # Odoo displays English as a fallback.
        job.action_acs_submit()
        job.with_user(self.reviewer).action_acs_approve()
        with self.assertRaisesRegex(UserError, "Selection criteria"):
            job.sudo().website_publish_button()
        self.assertFalse(job.is_published)
        with self.assertRaises(UserError):
            job.update_field_translations("acs_selection", {"es_ES": "Nuevo criterio."})
        job.action_acs_reopen()
        job.update_field_translations("acs_selection", {"es_ES": "   "})
        with self.assertRaisesRegex(UserError, "Selection criteria"):
            job.action_acs_check_public_text()
        job.update_field_translations("acs_selection", {"es_ES": "Gestión de equipos."})
        job.action_acs_submit()
        job.with_user(self.reviewer).action_acs_approve()
        self.assertTrue(job.sudo().website_publish_button())
        self.assertEqual(job.with_context(lang="es_ES").acs_selection, "Gestión de equipos.")

    def test_check_website_languages_and_lock_reviewed_text(self):
        job = self.job
        website = self.website
        spanish = self.env["res.lang"]._lang_get("es_ES")
        website.language_ids = [Command.unlink(spanish.id)]
        with self.assertRaisesRegex(UserError, "Spanish"):
            job.action_acs_check_public_text()
        website.language_ids = [Command.link(spanish.id)]
        job.action_acs_check_public_text()
        job.action_acs_submit()
        for key in ("name", "acs_eligibility", "acs_selection"):
            with self.assertRaises(UserError):
                job.update_field_translations(key, {"fr_FR": "Nouveau texte."})
        with self.assertRaises(UserError):
            job.with_context(lang="es_ES").write({"acs_eligibility": "Cambio."})

    def test_new_job_omits_example_body_and_retains_authored_copy(self):
        self.assertFalse(self.job.website_description)
        details = "<p>Coordinate approved operations projects.</p>"
        self.job.write({"website_description": details})
        self.assertIn("Coordinate approved operations projects.", self.job.website_description)
