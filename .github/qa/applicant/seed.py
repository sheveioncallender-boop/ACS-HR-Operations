import json
from pathlib import Path

assert env.cr.dbname == "acs_vacancy_qa"
fixture = json.loads(Path("/tmp/fixture.json").read_text())
users = env["res.users"]
officer = users.browse(fixture["actors"]["requester"])
approver = users.browse(fixture["actors"]["approver"])
env.company.acs_vacancy_approver_id = approver
env.company.email = "recruitment@acs.example.test"
env["ir.mail_server"].create({"name": "Isolated test mailbox", "smtp_host": "mailbox", "smtp_port": 1025, "sequence": 1})
env.ref("base.user_admin").email = "admin@acs.example.test"
officer.email = "officer@acs.example.test"
approver.email = "approver@acs.example.test"
job = env["hr.job"].with_user(officer).create({
    "name": "QA Operations Officer", "company_id": env.company.id,
    "acs_reason": "Staff the QA operations desk.", "acs_support_required": True,
    "acs_eligibility": "Describe your operations experience.",
    "acs_selection": "Give an example of coordinating a project.",
})
for field, fr, es in [
    ("name", "Chargé des opérations (test)", "Oficial de operaciones (prueba)"),
    ("acs_eligibility", "Décrivez votre expérience des opérations.", "Describa su experiencia en operaciones."),
    ("acs_selection", "Donnez un exemple de coordination de projet.", "Dé un ejemplo de coordinación de proyectos."),
]:
    job.update_field_translations(field, {"fr_FR": fr, "es_ES": es})
job.action_acs_submit()
job.with_user(approver).action_acs_approve()
job.sudo().website_publish_button()
fixture.update(job=job.id, application_action=env.ref("hr_recruitment.crm_case_categ0_act_job").id)
Path("/tmp/fixture.json").write_text(json.dumps(fixture))
env.cr.commit()
