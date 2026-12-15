from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class HrAppraisal(models.Model):
    _inherit = "hr.appraisal"

    acs_acknowledged_at = fields.Datetime(string="Acknowledged on", readonly=True, copy=False)
    acs_acknowledged_by = fields.Many2one("res.users", string="Acknowledged by", readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([dict(vals, acs_acknowledged_at=False, acs_acknowledged_by=False)
                               for vals in vals_list])

    def write(self, vals):
        if {"acs_acknowledged_at", "acs_acknowledged_by"}.intersection(vals):
            raise AccessError(_("Use the employee acknowledgement action."))
        if ("state" in vals and vals["state"] != "3_done") or {
            "employee_id", "manager_feedback", "accessible_manager_feedback", "assessment_note",
            "manager_feedback_published",
        }.intersection(vals):
            vals = dict(vals, acs_acknowledged_at=False, acs_acknowledged_by=False)
        return super().write(vals)

    def action_acs_acknowledge(self):
        self.ensure_one()
        self.check_access("read")
        if self.employee_id.user_id != self.env.user:
            raise AccessError(_("Only the employee under review can acknowledge this appraisal."))
        if self.state != "3_done" or not self.manager_feedback_published:
            raise UserError(_("The appraisal must be complete and the manager's feedback shared."))
        if not self.acs_acknowledged_at:
            # Employees can read their completed appraisal. Grant only this fixed acknowledgement write.
            super(HrAppraisal, self.sudo()).write({
                "acs_acknowledged_at": fields.Datetime.now(),
                "acs_acknowledged_by": self.env.uid,
            })
            self.sudo()._message_log(body=_("Employee acknowledged receipt of the completed appraisal."),
                                     author_id=self.env.user.partner_id.id)
        return True
