from odoo import Command, fields, models
from odoo.exceptions import AccessError, UserError


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    acs_personnel_folder_id = fields.Many2one(
        "documents.document", string="Restricted personnel folder", copy=False,
        readonly=True, ondelete="set null", groups="hr.group_hr_manager",
    )

    def action_acs_prepare_personnel_folder(self):
        self.ensure_one()
        if not self.env.user.has_group("hr.group_hr_manager"):
            raise AccessError(self.env._("An HR administrator must set up the personnel folder."))
        self.check_access("write")
        if self.company_id != self.env.company:
            raise UserError(self.env._("Select the employee’s company before setting up their folder."))

        # Serialise creation on the employee. Concurrent transactions retry through Odoo.
        self.env.cr.execute("SELECT id FROM hr_employee WHERE id = %s FOR UPDATE", [self.id])
        self.invalidate_recordset(["acs_personnel_folder_id", "hr_employee_folder_id"])
        action = self.action_open_documents()
        parent = self.hr_employee_folder_id
        if not parent:
            raise UserError(self.env._("Enable employee documents and open the employee’s Documents folder first."))
        parent.check_access("read")
        folder = self.acs_personnel_folder_id
        if not folder:
            # A native folder survives uninstall; detect a name collision even if it is private.
            # Apply the caller's file permissions before using any matching record.
            docs = self.env["documents.document"].with_context(active_test=False)
            ids = docs.sudo().search([
                ("folder_id", "=", parent.id), ("name", "=", "Restricted Personnel"),
            ], limit=2).ids
            if len(ids) > 1:
                raise UserError(self.env._("The folder needs review by its Documents administrator."))
            folder = docs.browse(ids)
        if not folder:
            folder = self.env["documents.document"].create({
                "type": "folder", "name": "Restricted Personnel", "folder_id": parent.id,
                "owner_id": self.env.uid, "company_id": self.company_id.id,
                "access_internal": "none", "access_via_link": "none",
                "access_ids": [Command.clear()],
            })
            # Only the fresh, empty folder may have its inherited grants cleared.
            if folder.access_ids:
                folder.write({"access_ids": [Command.clear()]})
            if folder.access_ids:
                raise UserError(self.env._("Odoo could not create an owner-only personnel folder."))

        folder.check_access("read")
        if (not folder.active or folder.type != "folder" or folder.folder_id != parent
                or folder.company_id != self.company_id or folder.shortcut_document_id
                or folder.access_internal != "none" or folder.access_via_link != "none"):
            raise UserError(self.env._(
                "Ask the Documents owner to verify the employee folder, its company "
                "and its internal and link access before continuing."
            ))
        if not self.acs_personnel_folder_id:
            self.acs_personnel_folder_id = folder
        return action
