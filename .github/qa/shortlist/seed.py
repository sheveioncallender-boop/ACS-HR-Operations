import io
import json
from pathlib import Path

from odoo import Command
from reportlab.pdfgen.canvas import Canvas

assert env.cr.dbname == "acs_vacancy_qa"
fixture = json.loads(Path("/tmp/fixture.json").read_text())
job = env["hr.job"].browse(fixture["job"]).sudo()
job.website_publish_button()
job.with_user(job.acs_requested_by).action_acs_reopen()
job.write({"acs_eligibility":"Experience managing a warehouse inventory.",
           "acs_selection":"Coordinate stock counts and investigate discrepancies."})
for field, fr, es in [
    ("acs_eligibility", "Expérience en gestion des stocks d’un entrepôt.", "Experiencia en gestión de inventarios de almacén."),
    ("acs_selection", "Coordonner les inventaires et analyser les écarts.", "Coordinar los recuentos de existencias e investigar las diferencias."),
]:
    job.update_field_translations(field, {"fr_FR":fr, "es_ES":es})
job.with_user(fixture["actors"]["requester"]).action_acs_submit()
job.with_user(fixture["actors"]["approver"]).action_acs_approve()
env.company.write({"acs_semantic_enabled":True, "acs_semantic_url":"http://127.0.0.1:8099/v1/embeddings",
                   "acs_semantic_model":"sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"})
stage = env["hr.recruitment.stage"].create({"name":"QA Panel Interview", "sequence":99, "acs_require_shortlist":True,
                                           "job_ids":[Command.link(job.id)]})
fixture["panel_stage"] = stage.id
fixture["applications"] = {}
for key, code, name, eligibility, selection, cv_text in [
    ("complete", "en_US", "QA Applicant A", "I managed warehouse inventory for four years.",
     "I coordinated stock counts and investigated discrepancies.", "Warehouse inventory supervisor. Coordinated monthly stock counts and investigated discrepancies."),
    ("uncertain", "en_US", "QA Applicant B", "I have no experience managing warehouse inventory.",
     "I can provide more details at interview.", None),
    ("french", "fr_FR", "QA Applicant C", "J’ai géré les stocks d’un entrepôt pendant quatre ans.",
     "J’ai coordonné les inventaires et analysé les écarts.", "Gestion des stocks en entrepôt. Coordination des inventaires et analyse des écarts."),
    ("spanish", "es_ES", "QA Applicant D", "No tengo experiencia en gestión de inventarios de almacén.",
     "Puedo ampliar mi respuesta en la entrevista.", None),
]:
    app = env["hr.applicant"].create({"job_id":job.id, "partner_name":name, "acs_application_lang_id":env["res.lang"]._lang_get(code).id,
                                      "acs_eligibility_answer":eligibility, "acs_selection_answer":selection})
    output = io.BytesIO()
    doc = Canvas(output)
    if cv_text:
        doc.drawString(30,750,cv_text)
    else:
        doc.rect(30,600,150,100,stroke=1)
    doc.showPage()
    doc.save()
    attached = env["ir.attachment"].create({"name":"QA-"+key+".pdf", "raw":output.getvalue(), "res_model":"hr.applicant", "res_id":app.id})
    app.acs_cv_id = attached
    fixture["applications"][key] = app.id
Path("/tmp/fixture.json").write_text(json.dumps(fixture))
env.cr.commit()
