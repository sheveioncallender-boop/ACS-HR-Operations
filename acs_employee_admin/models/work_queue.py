from datetime import timedelta

from odoo import fields, models


class ACSWorkQueue(models.Model):
    _inherit = "acs.work.queue"

    def _selection(self):
        action, domain = super()._selection()
        if self.action_xmlid == "acs_employee_admin.action_contract_watch":
            today = fields.Date.context_today(self)
            horizon = today + timedelta(days=self.env.company.contract_expiration_notice_period)
            domain += [("contract_date_end", ">=", today), ("contract_date_end", "<=", horizon)]
        elif self.action_xmlid == "acs_employee_admin.action_probation_watch":
            today = fields.Date.context_today(self)
            domain += [("trial_date_end", ">=", today), ("trial_date_end", "<=", today + timedelta(days=30))]
        return action, domain
