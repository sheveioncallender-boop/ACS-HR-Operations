from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import new_test_user


class RollbackFixtures(Exception):
    pass


def require(test, message):
    if not test:
        raise UserError("ACS QA: " + message)


def check_hr_workflow(env):
    env = env(context=dict(env.context, no_reset_password=True, tracking_disable=True,
                           mail_notify_force_send=False, mail_create_nosubscribe=True))
    groups = ["base.group_user", "hr.group_hr_manager,hr_appraisal.group_hr_appraisal_manager"]
    logins = ["acs_hr_qa_subject@example.invalid", "acs_hr_qa_reviewer@example.invalid"]
    require(not env["res.users"].with_context(active_test=False).search_count([("login", "in", logins)]),
            "The reserved fixture logins must be unused.")
    doc = env["documents.document"].search([("name", "=", "ACS-QA-Personnel-Example.txt"),
                                           ("folder_id.name", "=", "ACS QA Restricted Personnel")])
    require(len(doc) == 1, "Prepare exactly one dummy personnel file in the restricted QA folder.")
    try:
        with env.cr.savepoint():
            employee_user, manager_user = [new_test_user(env, login=login, groups=group)
                                            for login, group in zip(logins, groups)]
            manager = env["hr.employee"].create({"name": "ACS QA supervisor fixture", "user_id": manager_user.id})
            employee = env["hr.employee"].create({"name": "ACS QA employee fixture", "user_id": employee_user.id,
                                                  "parent_id": manager.id})
            for outsider in (employee_user, env.ref("base.public_user")):
                candidate = doc.with_user(outsider)
                try:
                    candidate.check_access("read")
                except AccessError:
                    pass
                else:
                    raise UserError("ACS QA: An unlisted user could read the personnel file.")
            own_profile = employee_user.with_user(employee_user)
            own_profile.write({"private_phone": "ACS-QA-001"})
            require(employee.private_phone == "ACS-QA-001", "The employee could not update their own profile.")
            review = env["hr.appraisal"].with_user(manager_user).create({
                "employee_id": employee.id, "manager_ids": [(6, 0, manager.ids)],
            })
            review.action_confirm()
            staff_review = review.with_user(employee_user)
            try:
                staff_review.action_acs_acknowledge()
            except UserError:
                pass
            else:
                raise UserError("ACS QA: An unfinished review could be acknowledged.")
            rating = env[review._fields["assessment_note"].comodel_name].search([], limit=1)
            require(rating, "The rating scale must include a QA rating.")
            review.write({"accessible_manager_feedback": "<p>QA review complete.</p>",
                          "manager_feedback_published": True, "assessment_note": rating.id})
            review.action_done()
            require(review.state == "3_done", "The supervisor could not complete the review.")
            try:
                review.action_acs_acknowledge()
            except AccessError:
                pass
            else:
                raise UserError("ACS QA: The manager could acknowledge for the employee.")
            try:
                staff_review.write({"acs_acknowledged_at": fields.Datetime.now()})
            except AccessError:
                pass
            else:
                raise UserError("ACS QA: A direct edit could forge an acknowledgement.")
            queue = env.ref("acs_employee_appraisal.my_ack").with_user(employee_user)
            require(staff_review.id in queue.env["hr.appraisal"].search(queue.action_open_records()["domain"]).ids,
                    "The completed review did not appear in the employee's work queue.")
            staff_review.action_acs_acknowledge()
            require(staff_review.acs_acknowledged_by == employee_user and staff_review.acs_acknowledged_at,
                    "The employee acknowledgement lacked an identity or timestamp.")
            receipt_count = len(review.sudo().message_ids)
            stamp = staff_review.acs_acknowledged_at
            staff_review.action_acs_acknowledge()
            require(len(review.sudo().message_ids) == receipt_count and stamp == staff_review.acs_acknowledged_at,
                    "Repeating the acknowledgement changed the receipt.")
            require(staff_review.id not in queue.env["hr.appraisal"].search(queue.action_open_records()["domain"]).ids,
                    "The acknowledged appraisal still appeared in the queue.")
            review.action_reopen()
            require(not review.acs_acknowledged_at, "Reopening preserved a stale acknowledgement.")
            raise RollbackFixtures()
    except RollbackFixtures:
        pass
    require(not env["res.users"].with_context(active_test=False).search_count([("login", "in", logins)]),
            "A fixture user survived the rollback.")
