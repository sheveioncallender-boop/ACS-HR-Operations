"""Run only on the disposable ACS screenshot database via odoo shell."""
import json
import os
from datetime import timedelta
from pathlib import Path
from odoo import Command, fields

assert env.cr.dbname == "acs_leave_screens"
company = env.company
company.name = "ACS QA"
roles = [
    ("manager", "QA Leave Approver", "hr_holidays.group_hr_holidays_responsible"),
    ("officer", "QA Time Off Officer", "hr_holidays.group_hr_holidays_user"),
    ("employee", "QA Staff Member", None),
]
employees = {}
for role, name, role_group in roles:
    groups = env.ref("base.group_user")
    if role_group:
        groups |= env.ref(role_group)
    user = env["res.users"].with_context(no_reset_password=True).create({
        "name": name, "login": "qa." + role, "password": os.environ["QA_PASSWORD"],
        "company_id": company.id, "company_ids": [Command.set(company.ids)],
        "group_ids": [Command.set(groups.ids)], "tz": "UTC", "lang": "en_US",
    })
    employee = env["hr.employee"].create({
        "name": name, "user_id": user.id, "company_id": company.id,
    })
    employees[role] = employee
employees["employee"].leave_manager_id = employees["manager"].user_id
today = fields.Date.today()
leave_date = today + timedelta(days=7 - today.weekday())
kind = env["hr.leave.type"].create({
    "name": "ACS QA Annual Leave", "requires_allocation": True,
    "leave_validation_type": "both", "allocation_validation_type": "hr",
    "request_unit": "day", "company_id": company.id,
})
env["hr.leave.allocation"].create({
    "name": "QA five-day allocation", "employee_id": employees["employee"].id,
    "holiday_status_id": kind.id, "number_of_days": 5, "date_from": today,
}).action_approve()
env.cr.commit()
Path("/tmp/fixture.json").write_text(json.dumps({
    "roles": {role: {"employee": emp.id, "user": emp.user_id.id} for role, emp in employees.items()},
    "company": company.id, "leave_type": kind.id, "request_date": leave_date.isoformat(),
}))
