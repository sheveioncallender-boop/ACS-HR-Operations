"""Synthetic records for a disposable onboarding walkthrough."""
import json
import os
from pathlib import Path
from datetime import timedelta
from odoo import Command, fields

assert env.cr.dbname == "acs_onboarding_qa"
company = env.company
company.name = "ACS QA"
users = {}
employees = {}
names = {"hr":"QA HR Officer", "it":"QA IT Officer", "manager":"QA Supervisor", "starter":"QA New Hire"}
for role,name in names.items():
    groups = env.ref("base.group_user")
    if role == "hr":
        groups |= env.ref("hr.group_hr_manager")
    users[role] = env["res.users"].with_context(no_reset_password=True).create({
        "name":name,"login":"qa."+role,"password":os.environ["QA_PASSWORD"],
        "tz":"UTC","lang":"en_US","company_id":company.id,"company_ids":[Command.set(company.ids)],
        "group_ids":[Command.set(groups.ids)]})
    employees[role] = env["hr.employee"].create({
        "name":name,"company_id":company.id,"user_id":users[role].id if role!="starter" else False,
    })
employees["starter"].parent_id = employees["manager"]
today=fields.Date.today()
anchor=today+timedelta(days=7-today.weekday())
prep = "QA Before arrival"
first = "QA Orientation"
specs=[
    (prep, "Prepare welcome pack", "hr", -4),
    (prep, "Prepare workstation", "it", -3),
    (first, "Lead orientation", "manager", 0),
    (first, "Confirm attendance", "starter", 1),
]
for label in (prep,first):
    plan=env["mail.activity.plan"].create({"name":label,"res_model":"hr.employee","company_id":company.id})
    sequence=0
    for stage, task, role, offset in specs:
        if stage != label:
            continue
        sequence+=10
        assignment = {"manager":"manager","starter":"employee"}.get(role,"other")
        vals={"plan_id":plan.id,"sequence":sequence,"summary":task,
              "activity_type_id":env.ref("mail.mail_activity_data_todo").id,
              "delay_count":abs(offset),"delay_unit":"days",
              "delay_from":"before_plan_date" if offset<0 else "after_plan_date",
              "responsible_type":assignment}
        if assignment=="other":
            vals["responsible_id"]=users[role].id
        env["mail.activity.plan.template"].create(vals)
env.cr.commit()
Path("/tmp/fixture.json").write_text(json.dumps({"employee":employees["starter"].id,
    "anchor":str(anchor),"company":company.id,"users":{k:v.id for k,v in users.items()},
    "partners":{k:v.partner_id.id for k,v in users.items()},
    "my_activities":env.ref("mail.mail_activity_action_my").id,"tasks":specs}))
