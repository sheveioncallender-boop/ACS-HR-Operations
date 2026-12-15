from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    acs_vacancy_approver_id = fields.Many2one(
        "res.users", string="Vacancy approver", groups="base.group_system",
        help="Recruitment officer who authorises requests for this company.",
    )


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    acs_vacancy_approver_id = fields.Many2one(
        related="company_id.acs_vacancy_approver_id", readonly=False,
        groups="base.group_system",
    )
