"""Executed by odoo shell in the disposable CI database."""
from datetime import timedelta

from odoo import fields

today = fields.Date.today()
Employee = env["hr.employee"]
recovery_case = Employee.create({"name": "ACS CI retained employee"})
recovery_case.write({"trial_date_end": today + timedelta(days=7), "acs_probation_notice_date": today,
                     "hr_responsible_id": env.ref("base.user_admin").id})
env["hr.version"]._cron_acs_probation()
activity_id = recovery_case.current_version_id.acs_probation_activity_id.id
assert activity_id
pending = Employee.create({"name": "ACS CI pending employee"})
pending.write({"trial_date_end": today + timedelta(days=14), "acs_probation_notice_date": today + timedelta(days=7)})
# Export the version identifier and pending reminder date before removing the add-on.
version_id, notice_date = pending.current_version_id.id, pending.acs_probation_notice_date
employee_id, trial_end = recovery_case.id, recovery_case.trial_date_end
module = env["ir.module.module"].search([("name", "=", "acs_employee_admin")])
module.button_immediate_uninstall()
assert module.state == "uninstalled"
assert env["hr.employee"].browse(employee_id).trial_date_end == trial_end
assert env["mail.activity"].browse(activity_id).exists()
assert "acs_probation_notice_date" not in env["hr.version"]._fields
module.button_immediate_install()
assert module.state == "installed"
env["hr.version"].browse(version_id).acs_probation_notice_date = notice_date
env["hr.version"]._cron_acs_probation()
assert env["hr.employee"].browse(employee_id).activity_ids.ids == [activity_id]
assert env["hr.version"].browse(version_id).acs_probation_notice_date == notice_date
print("ACS employee reminder removal, reinstall and pending-date recovery passed")
