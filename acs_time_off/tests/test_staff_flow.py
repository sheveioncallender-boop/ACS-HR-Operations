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
        self.assert_remaining_leaves_equal(leave_type, 5, self.employee_emp)
        leave = self.env["hr.leave"].with_user(self.user_employee).create({
            "name": "ACS employee request",
            "employee_id": self.employee_emp.id,
            "holiday_status_id": leave_type.id,
            "request_date_from": monday,
            "request_date_to": monday,
        })
        self.assertEqual(leave.state, "confirm")
        leave.with_user(self.user_responsible).action_approve()
        self.assertEqual(leave.state, "validate1")
        self.assertEqual(leave.first_approver_id.id, self.employee_responsible.id)
        leave.with_user(self.user_hruser).action_approve()
        self.assertEqual(leave.state, "validate")
        self.assertEqual(leave.second_approver_id.id, self.employee_hruser.id)
        self.assert_remaining_leaves_equal(leave_type, 4, self.employee_emp, monday)
        leave._action_user_cancel("ACS isolated QA")
        self.assert_remaining_leaves_equal(leave_type, 5, self.employee_emp, monday)

    def test_native_self_service_updates_linked_employee(self):
        self.user_employee.with_user(self.user_employee).write({"private_phone": "QA-0001"})
        self.assertEqual(self.employee_emp.private_phone, "QA-0001")
