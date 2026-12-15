"""Create only the synthetic records needed in the isolated browser database."""
import json
import os
from pathlib import Path
from odoo import Command

assert env.cr.dbname == "acs_vacancy_qa"
company = env.company
actors = {}
for role, name, groups in [
    ("requester", "QA Recruitment Officer", ["hr_recruitment.group_hr_recruitment_user", "website.group_website_designer"]),
    ("approver", "QA Vacancy Approver", ["hr_recruitment.group_hr_recruitment_user"]),
]:
    group_ids = [env.ref(xmlid).id for xmlid in groups]
    actors[role] = env["res.users"].with_context(no_reset_password=True).create({
        "name": name, "login": "qa." + role, "password": os.environ["QA_PASSWORD"],
        "company_id": company.id, "company_ids": [Command.set(company.ids)],
        "group_ids": [Command.set(group_ids)], "lang": "en_US", "tz": "UTC",
    })
company.acs_vacancy_approver_id = actors["approver"]
job = env["hr.job"].with_user(actors["requester"]).create({
    "name": "QA Operations Officer", "company_id": company.id,
    "acs_reason": "Provide coverage for the operations desk during the new intake.",
})
env.cr.commit()
Path("/tmp/fixture.json").write_text(json.dumps({
    "company": company.id, "job": job.id, "job_title": job.name, "url": job.website_url,
    "action": env.ref("hr_recruitment.action_hr_job_config").id,
    "actors": {key: user.id for key, user in actors.items()},
}))
