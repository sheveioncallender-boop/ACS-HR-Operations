from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged("post_install", "-at_install")
class TestAcknowledgement(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.staff = new_test_user(cls.env, login="acs_ack_staff", groups="base.group_user")
        cls.employee = cls.env["hr.employee"].create({"name": "ACS QA reviewer", "user_id": cls.staff.id})
        cls.review = cls.env["hr.appraisal"].create({"employee_id": cls.employee.id})

    def test_identity_state_and_direct_write(self):
        with self.assertRaises(AccessError):
            self.review.action_acs_acknowledge()
        with self.assertRaises(UserError):
            self.review.with_user(self.staff).action_acs_acknowledge()
        with self.assertRaises(AccessError):
            self.review.write({"acs_acknowledged_by": self.staff.id})

    def test_acknowledgement_and_reopen(self):
        self.review.write({"state": "3_done", "manager_feedback_published": True})
        review = self.review.with_user(self.staff)
        review.action_acs_acknowledge()
        self.assertEqual(review.acs_acknowledged_by, self.staff)
        stamp = review.acs_acknowledged_at
        review.action_acs_acknowledge()
        self.assertTrue(stamp)
        self.assertEqual(stamp, review.acs_acknowledged_at)
        self.review.write({"state": "2_pending"})
        self.assertFalse(self.review.acs_acknowledged_at)
