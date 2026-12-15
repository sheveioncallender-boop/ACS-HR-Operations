from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    acs_probation_notice_date = fields.Date(
        related="version_id.acs_probation_notice_date", readonly=False, inherited=True,
        groups="hr.group_hr_manager",
    )


class HrVersion(models.Model):
    _inherit = "hr.version"

    acs_probation_notice_date = fields.Date(
        string="Probation reminder on", groups="hr.group_hr_manager", copy=False,
        index="btree_not_null",
        help="On this date the daily scheduler creates a To-Do for HR Responsible. "
             "The activity is due at the end of the trial period. The reminder date "
             "clears after scheduling.",
    )
    acs_probation_activity_id = fields.Many2one(
        "mail.activity", readonly=True, ondelete="set null", copy=False,
        groups="hr.group_hr_manager", index="btree_not_null",
    )

    @api.constrains("acs_probation_notice_date", "trial_date_end")
    def _check_acs_probation_dates(self):
        for version in self:
            if version.acs_probation_notice_date and (
                not version.trial_date_end or version.acs_probation_notice_date > version.trial_date_end
            ):
                raise ValidationError(_("Set the trial end date on or after the probation reminder date."))

    @api.model
    def _cron_acs_probation(self):
        today = fields.Date.today()
        versions = self.with_context(active_test=False).search([
            "|", ("acs_probation_notice_date", "<=", today), ("acs_probation_activity_id", "!=", False),
        ])
        hr_group = self.env.ref("hr.group_hr_user")
        for version in versions:
            employee = version.employee_id
            activity = version.acs_probation_activity_id
            current = employee.active and version.active and employee.current_version_id == version
            owner = version.hr_responsible_id
            eligible = (owner.active and hr_group in owner.all_group_ids
                        and employee.company_id in owner.company_ids)
            if not current or not eligible or not version.trial_date_end:
                # Withdraw only this scheduler's open assignment, including on an obsolete version.
                if activity and activity.active:
                    activity.unlink()
                    if current and version.trial_date_end and not version.acs_probation_notice_date:
                        version.acs_probation_notice_date = min(today, version.trial_date_end)
                continue
            if activity and activity.active:
                changes = {}
                if activity.date_deadline != version.trial_date_end:
                    changes["date_deadline"] = version.trial_date_end
                if activity.user_id != owner:
                    changes["user_id"] = owner.id
                if changes:
                    activity.write(changes)
            elif version.acs_probation_notice_date and version.acs_probation_notice_date <= today:
                activity = employee.with_context(mail_activity_quick_update=True).activity_schedule(
                    "mail.mail_activity_data_todo", date_deadline=version.trial_date_end,
                    summary=_("Review probation"), user_id=owner.id,
                )
                version.acs_probation_activity_id = activity
            if version.acs_probation_notice_date and version.acs_probation_notice_date <= today:
                version.acs_probation_notice_date = False
