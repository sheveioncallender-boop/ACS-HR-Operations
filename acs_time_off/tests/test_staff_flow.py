from datetime import timedelta

from odoo import fields
from odoo.addons.hr_holidays.tests.common import TestHrHolidaysCommon
from odoo.tests import tagged


@tagged("post_install", "-at_install")
class TestStaffFlow(TestHrHolidaysCommon):
    def test_request_balance_and_two_distinct_approvers(self):
        today = fields.Date.today()
        monday = today + timedelta(days=7 - today.weekday())
        leave_type = self.env["hr.leave.type"].create({
            "name": "ACS test allocation",
            "requires_allocation": True,
            "leave_validation_type": "both",
            "allocation_validation_type": "hr",
        })
        self.env["hr.leave.allocation"].create({
            "name": "ACS QA five days",
            "employee_id": self.employee_emp.id,
            "holiday_status_id": leave_type.id,
            "number_of_days": 5,
            "date_from": today,
        }).action_approve()

        def check_staff_balance(approved, planned):
            rows = leave_type.with_user(self.user_employee).get_allocation_data_request(
                fields.Date.to_string(monday), False
            )
            balance = next(row[1] for row in rows if row[3] == leave_type.id)
            expected = {
                "max_leaves": 5,
                "leaves_approved": approved,
                "leaves_requested": planned,
                "remaining_leaves": 5 - approved,
                "virtual_remaining_leaves": 5 - approved - planned,
            }
            self.assertEqual({key: balance[key] for key in expected}, expected)

        check_staff_balance(approved=0, planned=0)
        leave = self.env["hr.leave"].with_user(self.user_employee).create({
            "name": "ACS employee request",
            "employee_id": self.employee_emp.id,
            "holiday_status_id": leave_type.id,
            "request_date_from": monday,
            "request_date_to": monday,
        })
        self.assertEqual(leave.state, "confirm")
        self.assertFalse(leave.first_approver_id or leave.second_approver_id)
        check_staff_balance(approved=0, planned=1)
        leave.with_user(self.user_responsible).action_approve()
        self.assertEqual(leave.state, "validate1")
        self.assertEqual(leave.first_approver_id.id, self.employee_responsible.id)
        self.assertFalse(leave.second_approver_id)
        check_staff_balance(approved=0, planned=1)
        leave.with_user(self.user_hruser).action_approve()
        self.assertEqual(leave.state, "validate")
        self.assertEqual(leave.second_approver_id.id, self.employee_hruser.id)
        check_staff_balance(approved=1, planned=0)
        leave.with_user(self.user_employee)._action_user_cancel("ACS isolated QA")
        self.assertEqual(leave.state, "cancel")
        check_staff_balance(approved=0, planned=0)

    def test_native_self_service_updates_linked_employee(self):
        self.user_employee.with_user(self.user_employee).write({"private_phone": "QA-0001"})
        self.assertEqual(self.employee_emp.private_phone, "QA-0001")

    def test_hr_menu_uses_native_actions_for_each_role(self):
        menu = self.env["ir.ui.menu"]
        personal = self.env.ref("acs_time_off.menu_my_time_off")
        review = self.env.ref("acs_time_off.menu_review_requests")
        settings = self.env.ref("acs_time_off.menu_accrual_plans")
        self.assertEqual(personal.action, self.env.ref("hr_holidays.hr_leave_action_new_request"))
        self.assertEqual(review.action, self.env.ref("hr_holidays.hr_leave_action_action_approve_department"))
        for user, can_review, can_configure in [
            (self.user_employee, False, False),
            (self.user_responsible, True, False),
            (self.user_hruser, True, False),
            (self.user_hrmanager, True, True),
        ]:
            with self.subTest(user=user.login):
                visible = menu.with_user(user)._visible_menu_ids()
                self.assertIn(personal.id, visible)
                self.assertEqual(review.id in visible, can_review)
                self.assertEqual(settings.id in visible, can_configure)
