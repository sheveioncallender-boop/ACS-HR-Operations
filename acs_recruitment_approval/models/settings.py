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


class ShortlistCompany(models.Model):
    _inherit = "res.company"

    acs_semantic_enabled = fields.Boolean("Authorise AI evidence review", groups="base.group_system")
    acs_semantic_url = fields.Char("Embeddings endpoint", groups="base.group_system")
    acs_semantic_model = fields.Char("Embeddings model", groups="base.group_system")
    acs_semantic_token = fields.Char("Service token", groups="base.group_system", copy=False)


class ShortlistSettings(models.TransientModel):
    _inherit = "res.config.settings"

    acs_semantic_enabled = fields.Boolean(related="company_id.acs_semantic_enabled", readonly=False, groups="base.group_system")
    acs_semantic_url = fields.Char(related="company_id.acs_semantic_url", readonly=False, groups="base.group_system")
    acs_semantic_model = fields.Char(related="company_id.acs_semantic_model", readonly=False, groups="base.group_system")
    acs_semantic_token = fields.Char(related="company_id.acs_semantic_token", readonly=False, groups="base.group_system")
