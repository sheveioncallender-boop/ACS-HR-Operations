from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged("post_install", "-at_install")
class TestWorkQueue(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.employee = new_test_user(cls.env, login="acs_queue_employee", groups="base.group_user")
        cls.queue = cls.env["acs.work.queue"].create({
            "name": "Own contact",
            "group_id": cls.env.ref("base.group_user").id,
            "action_xmlid": "base.action_partner_form",
            "domain": "[('id', '=', %d)]" % cls.employee.partner_id.id,
        })

    def test_count_and_destination_use_same_domain(self):
        queue = self.queue.with_user(self.employee)
        action = queue.action_open_records()
        self.assertEqual(action["res_model"], "res.partner")
        records = queue.env[action["res_model"]].search(action["domain"])
        self.assertEqual(records.ids, [self.employee.partner_id.id])
        self.assertEqual(queue.record_count, len(records))

    def test_kanban_count_uses_native_web_read(self):
        queue = self.queue.with_user(self.employee)
        fields = {"name": {}, "record_count": {}}
        for context in ({}, {"active_test": False}, {"active_test": True}):
            with self.subTest(context=context):
                result = queue.with_context(**context).web_read(fields)
                self.assertEqual(result[0]["record_count"], 1)

    def test_hidden_queue_cannot_be_opened_directly(self):
        self.queue.group_id = self.env.ref("base.group_system")
        queue = self.queue.with_user(self.employee)
        self.assertFalse(queue.search_count([("id", "=", queue.id)]))
        with self.assertRaises(AccessError):
            queue.action_open_records()

    def test_employee_cannot_change_a_queue_definition(self):
        with self.assertRaises(AccessError):
            self.queue.with_user(self.employee).write({"domain": "[]"})

    def test_installed_integrations_resolve_to_their_native_views(self):
        for queue in self.env["acs.work.queue"].search([("id", "!=", self.queue.id)]):
            with self.subTest(queue=queue.name):
                action = queue.action_open_records()
                self.assertEqual(action["type"], "ir.actions.act_window")
                self.assertEqual(queue.record_count, self.env[action["res_model"]].search_count(action["domain"]))
