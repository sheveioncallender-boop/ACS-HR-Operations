import io
import json
import os
from pathlib import Path

from odoo import Command
from reportlab.pdfgen.canvas import Canvas

assert env.cr.dbname == "acs_panel_qa"
officer = "hr_recruitment.group_hr_recruitment_user"
interviewer = "hr_recruitment.group_hr_recruitment_interviewer"
actors={}
env.company.email="hr@acs.example.test"
env["ir.mail_server"].create({"name":"QA mailbox","smtp_host":"mailbox","smtp_port":1025,"sequence":1})
for key,name,group in [("hr","QA Recruitment Officer",officer),("approver","QA Vacancy Approver",officer),
                       ("a","QA Panel A",interviewer),("b","QA Panel B",officer),("other","QA Unassigned Interviewer",interviewer)]:
    actors[key]=env["res.users"].with_context(no_reset_password=True).create({
        "name":name,"login":"qa.panel."+key,"email":key+"@example.test","password":os.environ["QA_PASSWORD"],
        "company_id":env.company.id,"company_ids":[Command.set(env.company.ids)],
        "group_ids":[Command.set([env.ref(group).id])],"tz":"America/Port_of_Spain","lang":"en_US",
    })
env.company.acs_vacancy_approver_id=actors["approver"]
job=env["hr.job"].with_user(actors["hr"]).create({"name":"QA Inventory Officer","company_id":env.company.id,
    "acs_reason":"QA interview exercise","acs_eligibility":"Inventory experience",
    "acs_selection":"Plan an inventory count.\nInvestigate a stock variance."})
job.action_acs_submit()
job.with_user(actors["approver"]).action_acs_approve()
app=env["hr.applicant"].with_user(actors["hr"]).create({"partner_name":"QA Interview Candidate",
    "email_from":"candidate@example.test","job_id":job.id,"acs_application_lang_id":env.ref("base.lang_en").id})
document=io.BytesIO()
canvas=Canvas(document)
canvas.drawString(32,740,"Private synthetic CV for the interview scheduling check.")
canvas.save()
cv=env["ir.attachment"].create({"name":"QA-private-CV.pdf","raw":document.getvalue(),"res_model":"hr.applicant","res_id":app.id})
app.acs_cv_id=cv
app.action_acs_manual()
app.acs_review_note="Review completed for the isolated panel test."
app.action_acs_confirm_shortlist()
env.cr.commit()
Path("/tmp/fixture.json").write_text(json.dumps({
    "people":{k:{"uid":v.id,"login":v.login,"name":v.name} for k,v in actors.items()},
    "app":app.id,"app_action":env.ref("hr_recruitment.crm_case_categ0_act_job").id,
    "hub_action":env.ref("acs_hr_operations.action_acs_my_work").id,
    "hub_menu":env.ref("acs_hr_operations.menu_acs_root").id,
}))
