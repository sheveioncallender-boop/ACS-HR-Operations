import io
import json
import os
from pathlib import Path
from playwright.sync_api import expect, sync_playwright
from reportlab.pdfgen.canvas import Canvas

BASE = "http://127.0.0.1:8069"
OUT = Path("evidence")
OUT.mkdir(exist_ok=True)
fixture = json.loads(Path("fixture.json").read_text())
specimens = {
    "en_US": ("QA Operations Officer", "Apply for this vacancy", "Submit application", "Application received",
              "I coordinated a service desk for three years.", "I recorded handovers and tracked weekly actions."),
    "fr_FR": ("Chargé des opérations (test)", "Postuler à ce poste", "Envoyer la candidature", "Candidature reçue",
              "J’ai coordonné un service pendant trois ans.", "J’ai documenté les passations et suivi les actions chaque semaine."),
    "es_ES": ("Oficial de operaciones (prueba)", "Postularse a esta vacante", "Enviar la postulación", "Postulación recibida",
              "Coordiné un servicio durante tres años.", "Documenté los relevos y di seguimiento a las tareas semanales."),
}

def pdf(label):
    data = io.BytesIO()
    doc = Canvas(data)
    doc.drawString(45, 760, label)
    doc.save()
    return data.getvalue()

def rpc(page, route, params):
    res = page.request.post(BASE + route, data={"jsonrpc": "2.0", "id": 1, "method": "call", "params": params})
    assert res.ok, res.status
    result = res.json()
    assert "error" not in result, result.get("error", {}).get("data", {}).get("message")
    return result["result"]

def read(page, model, method, args, kwargs=None):
    return rpc(page, f"/web/dataset/call_kw/{model}/{method}", {
        "model": model, "method": method, "args": args, "kwargs": kwargs or {},
    })

def run(browser, staff, code):
    title, heading, submit, confirmed, eligibility, selection = specimens[code]
    ctx = browser.new_context(locale=code.replace("_", "-"), viewport={"width": 1240, "height": 1020})
    page = ctx.new_page()
    try:
        prefix = "" if code == "en_US" else "/" + fixture["languages"][code]["url"]
        page.goto(BASE + prefix + "/jobs")
        page.get_by_role("heading", name=title, exact=True).click()
        page.locator("a[href*='/jobs/apply/']").first.click()
        expect(page.get_by_role("heading", name=heading, exact=True)).to_be_visible()
        expect(page.locator("html")).to_have_attribute("lang", code.replace("_", "-"))
        expect(page.locator(".o_files_zone")).to_have_count(2, timeout=25000)
        who = "QA Applicant " + code[:2].upper()
        email = code[:2] + "@example.test"
        page.locator("#acs_name").fill(who)
        page.locator("#acs_email").fill(email)
        page.locator("#acs_eligibility").fill(eligibility)
        page.locator("#acs_selection").fill(selection)
        cv_name, extra_name = "QA-CV-" + code[:2] + ".pdf", "QA-Evidence-" + code[:2] + ".pdf"
        cv, extra = pdf("Isolated sample CV " + code), pdf("Isolated supporting document " + code)
        def upload(field, name, data):
            page.locator("#" + field).set_input_files({"name": name, "mimeType": "application/pdf", "buffer": data})
        submit_button = page.get_by_role("button", name=submit, exact=True)
        upload("acs_cv", cv_name, cv)
        if code == "en_US":
            submit_button.click()
            expect(page.get_by_role("heading", name=confirmed, exact=True)).not_to_be_visible()
            assert not page.locator("#acs_support").evaluate("(e) => e.checkValidity()")
        upload("acs_support", extra_name, extra)
        if code == "en_US":
            upload("acs_cv", "invalid.pdf", b"invalid file submitted for validation")
            submit_button.click()
            expect(page.get_by_text("Check the file format and attach the document again.", exact=False).last).to_be_visible(timeout=15000)
            assert not read(staff, "hr.applicant", "search_count", [[["email_from", "=", email]]])
            upload("acs_cv", cv_name, cv)
        page.locator("form[data-model_name='hr.applicant']").screenshot(path=OUT/f"form-{code}.png")
        token = page.locator("[name=acs_submission_key]").input_value()
        submit_button.click()
        expect(page.get_by_role("heading", name=confirmed, exact=True)).to_be_visible(timeout=30000)
        page.locator(".s_website_form_end_message").screenshot(path=OUT/f"receipt-{code}.png")
        if code == "en_US":
            # Retrying this successful form must not create another record or receipt.
            retry = page.request.post(BASE + "/website/form/hr.applicant", multipart={
                "job_id": str(fixture["job"]), "acs_lang": code, "acs_submission_key": token,
            })
            assert retry.ok and retry.json()["id"]
        rows = read(staff, "hr.applicant", "search_read", [[["email_from", "=", email]]],
                    {"fields": ["partner_name", "job_id", "acs_application_lang_id", "acs_eligibility_answer",
                                "acs_selection_answer", "acs_cv_id", "acs_support_ids", "stage_id"]})
        assert len(rows) == 1, rows
        app, = rows
        assert app["partner_name"] == who and app["job_id"][0] == fixture["job"] and app["stage_id"]
        assert app["acs_eligibility_answer"] == eligibility and app["acs_selection_answer"] == selection
        lang, = read(staff, "res.lang", "read", [[app["acs_application_lang_id"][0]], ["code"]])
        assert lang["code"] == code
        assert len(app["acs_support_ids"]) == 1
        for aid, name, expected in [(app["acs_cv_id"][0], cv_name, cv), (app["acs_support_ids"][0], extra_name, extra)]:
            att, = read(staff, "ir.attachment", "read", [[aid], ["name", "public", "res_model", "res_id"]])
            assert (att["name"], att["public"], att["res_model"], att["res_id"]) == (name, False, "hr.applicant", app["id"])
            response = staff.request.get(BASE + f"/web/content/{aid}?download=true")
            assert response.ok and response.body() == expected
        staff.goto(f"{BASE}/odoo/action-{fixture['application_action']}/{app['id']}")
        staff.get_by_role("tab", name="Application Responses").click(timeout=90000)
        expect(staff.get_by_text(eligibility, exact=True)).to_be_visible()
        expect(staff.get_by_text(selection, exact=True)).to_be_visible()
        expect(staff.get_by_text(cv_name, exact=True).first).to_be_visible()
        staff.locator(".o_form_sheet").first.screenshot(path=OUT/f"staff-{code}.png")
        return {"language": code, "job": app["job_id"][0], "applicant": app["id"], "email": email,
                "cv": cv_name, "evidence": extra_name, "confirmation": confirmed, "stage": app["stage_id"][1]}
    except Exception:
        page.screenshot(path=OUT / f"debug-public-{code}.png")
        staff.screenshot(path=OUT / "debug-staff.png")
        print("Form state", page.locator("form input,form textarea").evaluate_all("(els) => els.map(e=>[e.name,e.type,e.validity.valid,e.disabled,e.type==='file'?e.files.length:e.value.length])"), flush=True)
        print("Page", page.url, page.locator("body").inner_text()[:2500], flush=True)
        raise
    finally:
        ctx.close()

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ["CHROME_BIN"], args=["--no-sandbox"])
    staff = browser.new_context(viewport={"width": 1320, "height": 920}).new_page()
    session = rpc(staff, "/web/session/authenticate", {"db": "acs_vacancy_qa", "login": fixture["logins"]["requester"], "password": os.environ["QA_PASSWORD"]})
    assert session["uid"] == fixture["actors"]["requester"]
    results = [run(browser, staff, code) for code in specimens]
    # Leave a valid form open while the recruiter closes the vacancy.
    visitor = browser.new_context().new_page()
    visitor.goto(BASE + "/jobs")
    visitor.get_by_role("heading", name=specimens["en_US"][0], exact=True).click()
    visitor.locator("a[href*='/jobs/apply/']").first.click()
    stale_key = visitor.locator("[name=acs_submission_key]").input_value()
    read(staff, "hr.job", "website_publish_button", [[fixture["job"]]])
    stale = visitor.request.post(BASE + "/website/form/hr.applicant", multipart={
        "job_id": str(fixture["job"]), "acs_lang": "en_US", "acs_submission_key": stale_key,
    }).json()
    assert "no longer accepting applications" in stale.get("error", ""), stale
    assert read(staff, "hr.applicant", "search_count", [[["job_id", "=", fixture["job"]]]]) == 3
    (OUT / "applications.json").write_text(json.dumps(results, indent=2, ensure_ascii=False))
    browser.close()
