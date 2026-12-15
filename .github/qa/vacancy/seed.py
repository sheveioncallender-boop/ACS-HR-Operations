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
assert not company.acs_vacancy_approver_id
administrator = env.ref("base.user_admin")
administrator.password = os.environ["QA_PASSWORD"]
actors["settings"] = administrator
env.cr.commit()
Path("/tmp/fixture.json").write_text(json.dumps({
    "company": company.id, "job_title": "QA Operations Officer",
    "settings_action": env.ref("hr_recruitment.action_hr_recruitment_configuration").id,
    "logins": {key: user.login for key, user in actors.items()},
    "action": env.ref("hr_recruitment.action_hr_job_config").id,
    "actors": {key: user.id for key, user in actors.items()},
}))
