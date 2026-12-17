from datetime import timedelta
from uuid import uuid4

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import new_test_user


class RevertExample(Exception):
    """Revert successful checks and all their sample data."""


def expect(value, message):
    if not value:
        raise UserError("ACS leave acceptance: " + message)


def check_leave(env):
    expect("TEST ONLY" in env.company.name, "Select the staging test company.")
    env = env(context=dict(env.context, allowed_company_ids=[env.company.id], tracking_disable=True, no_reset_password=True,
                           mail_create_nosubscribe=True, mail_notify_force_send=False))
    suffix = uuid4().hex
    users = []
    try:
        with env.cr.savepoint():
            for role, group in (
                ("Employee", "base.group_user"),
                ("Approver", "hr_holidays.group_hr_holidays_responsible"),
                ("Officer", "hr_holidays.group_hr_holidays_user"),
            ):
                user = new_test_user(env, login=f"acs-{role.lower()}-{suffix}@example.invalid",
                                     password=uuid4().hex, groups=group,
                                     name=f"ACS QA {role}", company_id=env.company.id)
                users.append(user.id)
            staff, approver, officer = env["res.users"].browse(users)
            employees = env["hr.employee"].create([
                {"name": u.name, "user_id": u.id, "company_id": env.company.id}
                for u in (staff, approver, officer)
            ])
            subject, supervisor, hr = employees
            subject.write({"parent_id": supervisor.id, "leave_manager_id": approver.id})
            for u, is_approver in ((staff, False), (approver, True), (officer, True)):
                visible = env["ir.ui.menu"].with_user(u)._visible_menu_ids()
                expect(env.ref("acs_time_off.menu_my_time_off").id in visible, "Missing personal menu.")
                expect((env.ref("acs_time_off.menu_review_requests").id in visible) == is_approver,
                       "Unexpected access to the approver menu.")
            profile = env.ref("acs_employee_admin.action_my_profile").with_user(staff).run()
            expect(profile["res_id"] == staff.id, "Wrong profile.")
            today = fields.Date.today()
            day = today + timedelta(days=28 + (2 - today.weekday()) % 7)
            kind = env["hr.leave.type"].create({
                "name": "ACS navigation sample", "requires_allocation": True,
                "company_id": env.company.id, "request_unit": "day",
                "leave_validation_type": "both", "allocation_validation_type": "hr",
            })
            env["hr.leave.allocation"].create({
                "name": "ACS QA five days", "employee_id": subject.id,
                "holiday_status_id": kind.id, "number_of_days": 5, "date_from": today,
            }).action_approve()

            def balance(planned, approved, available):
                rows = kind.with_user(staff).get_allocation_data_request(fields.Date.to_string(day), False)
                values = next((row[1] for row in rows if row[3] == kind.id), None)
                expect(values, "The employee balance dashboard did not return the test allocation.")
                keys = ("max_leaves", "leaves_requested", "leaves_approved", "virtual_remaining_leaves")
                expect(tuple(values[k] for k in keys) == (5, planned, approved, available),
                       "The employee's allocation or available balance did not reconcile.")

            balance(0, 0, 5)
            leave = env["hr.leave"].with_user(staff).create({
                "employee_id": subject.id, "holiday_status_id": kind.id, "name": "ACS QA one day",
                "request_date_from": day, "request_date_to": day,
            })
            queue = env.ref("acs_time_off.queue_pending_leave").with_user(staff)

            def check_request(expected_state, in_queue):
                domain = queue.action_open_records()["domain"]
                matches = queue.env["hr.leave"].search(domain)
                expect(leave.state == expected_state and (leave in matches) == in_queue,
                       "Unexpected request status or pending-card membership.")

            check_request("confirm", True)
            balance(1, 0, 4)
            leave.with_user(approver).action_approve()
            check_request("validate1", True)
            expect(leave.first_approver_id == supervisor and not leave.second_approver_id,
                   "First approver mismatch.")
            balance(1, 0, 4)
            leave.with_user(officer).action_approve()
            check_request("validate", False)
            expect(leave.second_approver_id == hr, "Second approver mismatch.")
            balance(0, 1, 4)
            leave.with_user(staff)._action_user_cancel("ACS QA cancellation")
            check_request("cancel", False)
            balance(0, 0, 5)
            raise RevertExample()
    except RevertExample:
        pass
    expect(not env["res.users"].with_context(active_test=False).search_count([("id", "in", users)]),
           "Temporary users survived the rollback.")
