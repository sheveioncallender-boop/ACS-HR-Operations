"""Create model-backed test records only inside the disposable interview reporting database."""
import json
import os
from pathlib import Path
from odoo import Command

assert env.cr.dbname == "acs_ranking_qa"
officer = "hr_recruitment.group_hr_recruitment_user"
interviewer = "hr_recruitment.group_hr_recruitment_interviewer"
people = {}
for key, name, group in [("hr", "QA Reporting Officer", officer), ("approver", "QA Vacancy Approver", officer),
                         ("a", "QA Panel A", interviewer), ("b", "QA Panel B", officer)]:
    people[key] = env["res.users"].with_context(no_reset_password=True).create({
        "name":name, "login":"qa.ranking."+key, "email":key+"@example.test", "password":os.environ["QA_PASSWORD"],
        "company_id":env.company.id, "company_ids":[Command.set(env.company.ids)], "group_ids":[Command.set([env.ref(group).id])]})
hr = people["hr"]
env.company.acs_vacancy_approver_id = people["approver"]
job = env["hr.job"].with_user(hr).create({"name":"QA Inventory Officer", "company_id":env.company.id,
    "acs_reason":"QA reporting exercise", "acs_eligibility":"Operations experience",
    "acs_selection":"Plan an inventory count.\nInvestigate a stock variance."})
job.action_acs_submit()
job.with_user(people["approver"]).action_acs_approve()
out = {}
for label, values in [("Alpha",[(4,4),(4,4)]),("Bravo",[(3,4.5),(4,5)]),
                      ("Charlie",[(5,0),(5,0)]),("Delta",[(5,4),None])]:
    app = env["hr.applicant"].with_user(hr).create({"partner_name":"QA "+label, "email_from":label.lower()+"@example.test",
        "job_id":job.id, "acs_application_lang_id":env.ref("base.lang_en").id})
    app.action_acs_manual()
    app.acs_review_note = "Synthetic eligibility and selection evidence checked."
    app.action_acs_confirm_shortlist()
    wizard = env["acs.interview.schedule"].with_user(hr).create({"applicant_id":app.id, "max_points":5,
        "panel_ids":[Command.set([people["a"].id,people["b"].id])]})
    event = wizard.action_schedule()["res_id"]
    for key, scores in zip(("a","b"),values):
        card = env["acs.interview.scorecard"].with_user(people[key]).search([("event_id","=",event),("user_id","=",people[key].id)])
        if scores:
            for mark, score in zip(card.mark_ids, scores):
                mark.write({"points":str(score),"comment":"Synthetic criterion evidence recorded."})
            card.action_submit()
        else:
            out["late_card"] = card.id
out.update(hub=env.ref("acs_hr_operations.action_acs_my_work").id, menu=env.ref("acs_hr_operations.menu_acs_root").id,
           cards_action=env.ref("acs_recruitment_approval.panel_cards_action").id,
           people={k:{"uid":v.id,"login":v.login} for k,v in people.items()})
env.cr.commit()
Path("/tmp/fixture.json").write_text(json.dumps(out))
