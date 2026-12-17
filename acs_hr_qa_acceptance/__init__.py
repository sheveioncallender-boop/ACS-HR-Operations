from base64 import b64encode
from uuid import uuid4

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import new_test_user


class UndoFixture(Exception):
    pass


def require(ok, message):
    if not ok:
        raise UserError("ACS Documents QA: " + message)


def denied(callback, message):
    try:
        callback()
    except AccessError:
        return
    raise UserError("ACS Documents QA: " + message)


def check_documents(env):
    require("TEST ONLY" in env.company.name, "Select the staging test company.")
    env = env(context=dict(env.context, allowed_company_ids=[env.company.id],
                           tracking_disable=True, no_reset_password=True,
                           mail_create_nosubscribe=True, mail_notify_force_send=False))
    suffix = uuid4().hex
    user_ids = []
    try:
        with env.cr.savepoint():
            for role, groups in (
                ("Owner", "hr.group_hr_manager,documents.group_documents_manager"),
                ("Reviewer", "hr.group_hr_user"),
                ("Employee", "base.group_user"),
            ):
                u = new_test_user(env, login=f"acs-doc-{role.lower()}-{suffix}@example.invalid",
                                  name=f"ACS QA File {role}", password=uuid4().hex, groups=groups,
                                  company_id=env.company.id)
                user_ids.append(u.id)
            owner, viewer, staff = env["res.users"].browse(user_ids)
            employee = env["hr.employee"].create({
                "name": "ACS QA Personnel Fixture", "user_id": staff.id, "company_id": env.company.id,
            })
            denied(lambda: employee.with_user(staff).action_acs_prepare_personnel_folder(),
                   "The employee could run HR folder setup.")
            employee.action_open_documents()
            parent = employee.hr_employee_folder_id
            require(parent and parent.folder_id, "The synthetic employee needs its own native folder.")
            # The HR role does not by itself grant access to an employee's native folder.
            # Assign this new fixture folder to the fixture owner, as a Documents administrator would.
            parent.owner_id = owner
            hr_employee = employee.with_user(owner)
            try:
                hr_employee.action_acs_prepare_personnel_folder()
            except AccessError as exc:
                raise UserError("ACS Documents QA: setup from the named native folder owner: " + str(exc)) from exc
            folder = hr_employee.acs_personnel_folder_id
            require(folder and folder.folder_id == employee.hr_employee_folder_id, "Wrong parent folder.")
            require(folder.owner_id == owner and folder.access_internal == folder.access_via_link == "none",
                    "Incorrect owner or general access.")
            hr_employee.action_acs_prepare_personnel_folder()
            require(hr_employee.acs_personnel_folder_id == folder, "Setup created a second folder.")
            payload = b64encode(b"ACS synthetic personnel document")
            doc = env["documents.document"].with_user(owner).create({
                "name": "ACS-QA-confidential.txt", "type": "binary", "datas": payload,
                "folder_id": folder.id, "mimetype": "text/plain",
            })
            require(doc.datas == payload, "The owner could not read the uploaded sample.")
            for other in (staff, viewer, env.ref("base.public_user")):
                denied(lambda: doc.with_user(other).read(["datas"]), "An unlisted identity could read the file.")
                denied(lambda: doc.attachment_id.with_user(other).read(["datas"]),
                       "An unlisted identity could read the linked attachment.")
            doc.write({"access_ids": [Command.create({"partner_id": viewer.partner_id.id, "role": "view"})]})
            require(doc.with_user(viewer).read(["datas"])[0]["datas"] == payload, "Named viewer could not read.")
            denied(lambda: doc.with_user(viewer).write({"name": "Edited by viewer"}),
                   "Named viewer could edit the file.")
            folder.write({"access_internal": "view"})
            try:
                with env.cr.savepoint():
                    hr_employee.action_acs_prepare_personnel_folder()
            except UserError:
                pass
            else:
                raise UserError("ACS Documents QA: setup accepted broader internal sharing.")
            require(folder.access_internal == "view", "Setup silently changed an existing folder.")
            raise UndoFixture()
    except UndoFixture:
        pass
    require(not env["res.users"].with_context(active_test=False).search_count([("id", "in", user_ids)]),
            "Temporary user records survived rollback.")
