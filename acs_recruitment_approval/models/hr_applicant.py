from markupsafe import Markup
from odoo import fields, models


class HrApplicant(models.Model):
    _inherit = "hr.applicant"

    acs_submission_key = fields.Char(copy=False, readonly=True, groups="hr_recruitment.group_hr_recruitment_user")
    acs_application_lang_id = fields.Many2one("res.lang", string="Application language", readonly=True, copy=False)
    acs_eligibility_answer = fields.Text("Eligibility response", readonly=True, copy=False)
    acs_selection_answer = fields.Text("Selection response", readonly=True, copy=False)
    acs_cv_id = fields.Many2one("ir.attachment", string="Submitted CV", readonly=True, copy=False, ondelete="set null")
    acs_support_ids = fields.Many2many("ir.attachment", string="Supporting documents", readonly=True, copy=False)
    _unique_portal_submission = models.Constraint("UNIQUE(acs_submission_key)", "This application was already submitted.")

    def _acs_queue_receipt(self):
        self.ensure_one()
        app = self.with_context(lang=self.acs_application_lang_id.code)
        subject = app.env._("Application received for %(position)s", position=app.job_id.name)
        message = app.env._("Thank you for applying for %(position)s. Recruitment has received your application and documents.",
                            position=app.job_id.name)
        self.env["mail.mail"].create({
            "model": self._name, "res_id": self.id, "subject": subject,
            "email_from": (app.company_id or app.env.company).partner_id.email_formatted,
            "email_to": self.email_from, "body_html": Markup("<p>%s</p>") % message,
            "auto_delete": True,
        })
