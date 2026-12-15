from odoo import api, fields, models
from odoo.tools.safe_eval import safe_eval


class ACSWorkQueue(models.Model):
    _name = "acs.work.queue"
    _description = "ACS work queue"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    group_id = fields.Many2one("res.groups", required=True, ondelete="restrict")
    action_xmlid = fields.Char(required=True)
    # Domains come only from add-on data. Users have read-only access to queue definitions.
    domain = fields.Char(required=True)
    record_count = fields.Integer(compute="_compute_record_count", compute_sudo=False)

    def _selection(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(self.action_xmlid)
        domain = safe_eval(self.domain, {"uid": self.env.uid, "company_id": self.env.company.id})
        return action, domain

    @api.depends("domain", "action_xmlid")
    @api.depends_context("uid", "company", "allowed_company_ids")
    def _compute_record_count(self):
        for queue in self:
            action, domain = queue._selection()
            target = self.env[action["res_model"]].with_context(active_test=True)
            queue.record_count = target.search_count(domain) if target.has_access("read") else 0

    def action_open_records(self):
        self.ensure_one()
        self.check_access("read")
        action, domain = self._selection()
        self.env[action["res_model"]].check_access("read")
        action.update(name=self.name, display_name=self.name, domain=domain)
        return action
