from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged("post_install", "-at_install")
class TestEmployeeAdmin(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        cls.hr = new_test_user(cls.env, login="acs_hr_owner", groups="hr.group_hr_manager")
        cls.staff = new_test_user(cls.env, login="acs_hr_staff", groups="base.group_user")
        cls.employee = cls.env["hr.employee"].create({"name": "ACS synthetic employee"})
        cls.version = cls.employee.current_version_id
        cls.version.write({"trial_date_end": cls.today + timedelta(days=10), "hr_responsible_id": cls.hr.id})

    def run_reminders(self):
        self.env["hr.version"]._cron_acs_probation()

    def test_employee_form_saves_both_dates_in_one_write(self):
        self.version.trial_date_end = False
        self.employee.with_user(self.hr).write({
            "trial_date_end": self.today + timedelta(days=14),
            "acs_probation_notice_date": self.today,
        })
        self.assertEqual(self.version.acs_probation_notice_date, self.today)
        self.assertEqual(self.version.trial_date_end, self.today + timedelta(days=14))

    def test_schedule_repeat_reschedule_and_complete(self):
        self.version.acs_probation_notice_date = self.today
        self.run_reminders()
        activity = self.version.acs_probation_activity_id
        self.assertTrue(activity)
        self.assertEqual((activity.res_id, activity.user_id, activity.date_deadline),
                         (self.employee.id, self.hr, self.version.trial_date_end))
        self.assertFalse(self.version.acs_probation_notice_date)
        self.version.trial_date_end += timedelta(days=2)
        self.run_reminders()
        self.assertEqual(self.employee.activity_ids, activity)
        self.assertEqual(activity.date_deadline, self.version.trial_date_end)
        activity.action_feedback(feedback="Completed in isolated test")
        self.run_reminders()
        self.assertFalse(self.employee.activity_ids)

    def test_opt_in_and_owner_eligibility(self):
        self.run_reminders()
        self.assertFalse(self.employee.activity_ids)
        self.version.acs_probation_notice_date = self.today + timedelta(days=1)
        self.run_reminders()
        self.assertFalse(self.employee.activity_ids)
        self.version.write({"hr_responsible_id": self.staff.id, "acs_probation_notice_date": self.today})
        self.run_reminders()
        self.assertFalse(self.employee.activity_ids)
        self.assertEqual(self.version.acs_probation_notice_date, self.today)

    def test_native_contract_alert_and_dashboard_use_the_company_window(self):
        self.employee.company_id.contract_expiration_notice_period = 12
        self.employee.write({"contract_date_start": self.today - timedelta(days=30),
                             "contract_date_end": self.today + timedelta(days=12)})
        self.env["hr.employee"].notify_expiring_contract_work_permit()
        native = self.employee.activity_ids.filtered(lambda a: a.user_id == self.hr)
        self.assertEqual(len(native), 1)
        self.assertEqual(native.date_deadline, self.employee.contract_date_end)
        queue = self.env.ref("acs_employee_admin.contracts_ending").with_user(self.hr)
        self.assertIn(self.employee.id, self.env["hr.employee"].search(queue.action_open_records()["domain"]).ids)

    def test_invalid_schedule_rejected(self):
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.version.acs_probation_notice_date = self.version.trial_date_end + timedelta(days=1)

    def test_employee_cannot_read_hr_reminder_or_queue(self):
        self.assertNotIn("acs_probation_notice_date", self.employee.with_user(self.staff).fields_get())
        queue = self.env.ref("acs_employee_admin.probation_ending").with_user(self.staff)
        with self.assertRaises(AccessError):
            queue.action_open_records()

    def test_probation_queue_boundaries(self):
        queue = self.env.ref("acs_employee_admin.probation_ending").with_user(self.hr)
        for offset, visible in [(-1, False), (0, True), (30, True), (31, False)]:
            self.version.trial_date_end = self.today + timedelta(days=offset)
            records = self.env["hr.employee"].with_user(self.hr).search(queue.action_open_records()["domain"])
            self.assertEqual(self.employee.id in records.ids, visible)

    def test_profile_opens_current_user_and_personnel_menu_is_restricted(self):
        self.employee.user_id = self.staff
        staff_menus = self.env["ir.ui.menu"].with_user(self.staff)._visible_menu_ids()
        self.assertIn(self.env.ref("acs_employee_admin.menu_my_profile").id, staff_menus)
        self.assertNotIn(self.env.ref("acs_employee_admin.menu_employees").id, staff_menus)
        result = self.env.ref("acs_employee_admin.action_my_profile").with_user(self.staff).run()
        self.assertEqual(result["res_model"], "res.users")
        self.assertEqual(result["res_id"], self.staff.id)
        self.assertEqual(result["id"], self.env.ref("hr.res_users_action_my").id)
