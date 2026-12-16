import json
import os
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:8069"
OUT = Path("evidence")
OUT.mkdir(exist_ok=True)
config = json.loads(Path("fixture.json").read_text())
log = {}

def call(page, path, params):
    r = page.request.post(BASE+path, data={"jsonrpc":"2.0","id":1,"method":"call","params":params})
    assert r.ok
    return r.json()

def method(page, name, args, expect_error=False):
    data = call(page, "/web/dataset/call_kw/hr.applicant/"+name, {"model":"hr.applicant","method":name,"args":args,"kwargs":{}})
    if expect_error:
        return data["error"]["data"]["message"]
    assert "error" not in data, data.get("error")
    return data["result"]

def capture(page, name):
    pane=page.locator(".o_notebook .tab-pane.active").last
    pane.screenshot(path=OUT/(name+".png"), animations="disabled")

def read(page, ident):
    return method(page,"read",[[ident],["stage_id","acs_review_status","acs_review_note","acs_review_current",
                                       "acs_review_by","acs_review_method","acs_review_evidence"]])[0]

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ["CHROME_BIN"],args=["--no-sandbox"])
    page=browser.new_page(viewport={"width":1360,"height":1000}, reduced_motion="reduce")
    login=call(page,"/web/session/authenticate",{"db":"acs_vacancy_qa","login":config["logins"]["requester"],"password":os.environ["QA_PASSWORD"]})
    assert login["result"]["uid"] == config["actors"]["requester"]
    try:
        titles = {"complete": "Experience managing a warehouse inventory.", "uncertain": "Experience managing a warehouse inventory.",
                  "french":"Expérience en gestion des stocks d’un entrepôt.", "spanish":"Experiencia en gestión de inventarios de almacén."}
        for case,ident in config["applications"].items():
            page.goto(f"{BASE}/odoo/action-{config['application_action']}/{ident}")
            page.get_by_role("tab",name="Shortlist Review").click(timeout=90000)
            start=read(page,ident)
            page.get_by_role("button",name="Find evidence with AI").click()
            field=page.locator(".o_field_widget[name=acs_review_evidence]")
            expect(field).to_contain_text(titles[case],timeout=70000)
            draft=read(page,ident)
            assert draft["acs_review_status"]=="draft" and not draft["acs_review_by"] and draft["stage_id"]==start["stage_id"]
            if case in ("complete","french"):
                expect(field).to_contain_text("CV · Possible supporting passage")
                expect(field).to_contain_text("investigated discrepancies" if case=="complete" else "analyse des écarts")
                capture(page,"01-ai-evidence" if case=="complete" else "05-french")
                assert "must confirm" in method(page,"write",[[ident],{"stage_id":config["panel_stage"]}],True)
                note="Verified inventory responsibility and count coordination against the original CV and both answers."
                target,button="shortlisted","Confirm shortlist"
            else:
                expect(field).to_contain_text("No readable CV text")
                expect(field).to_contain_text("Uncertain wording")
                expect(field).to_contain_text("no experience managing warehouse inventory" if case=="uncertain" else "No tengo experiencia")
                capture(page,"03-uncertain" if case=="uncertain" else "06-spanish")
                note="The applicant explicitly reports no warehouse inventory experience. The CV has no readable text. Review the original and clarify before proceeding."
                target,button="held","Hold for review"
            page.locator("textarea[id^=acs_review_note]").fill(note)
            page.get_by_role("button",name=button,exact=True).click()
            expect(page.get_by_role("button",name="Reopen decision",exact=True)).to_be_visible()
            final=read(page,ident)
            assert final["acs_review_status"]==target and final["acs_review_by"][0]==login["result"]["uid"] and final["acs_review_note"]==note
            assert final["stage_id"]==start["stage_id"] and final["acs_review_current"]
            if case in ("complete","uncertain"):
                capture(page,"02-confirmed" if case=="complete" else "04-held")
            log[case]={"applicant":ident,"stage_before":start["stage_id"][1],"stage_after_decision":final["stage_id"][1],
                       "human_decision":target,"rationale":note,"evidence":draft["acs_review_evidence"],"method":draft["acs_review_method"]}
            if case in ("complete","french"):
                method(page,"write",[[ident],{"stage_id":config["panel_stage"]}])
                assert read(page,ident)["stage_id"][0]==config["panel_stage"]
            else:
                assert "must confirm" in method(page,"write",[[ident],{"stage_id":config["panel_stage"]}],True)
        ids=method(page,"search",[[["acs_review_status","=","shortlisted"],["acs_review_current","=",True]]])
        assert set(ids)=={config["applications"]["complete"],config["applications"]["french"]}
        page.goto(f"{BASE}/odoo/action-{config['application_action']}")
        page.locator("button.o_switch_view.o_list").click(timeout=45000)
        dropdown=page.locator("button.o_searchview_dropdown_toggler, .o_searchview_dropdown_toggler").first
        dropdown.click(timeout=45000)
        page.get_by_text("Confirmed shortlist",exact=True).filter(visible=True).last.click()
        page.keyboard.press("Escape")
        expect(page.get_by_text("QA Applicant A",exact=True).first).to_be_visible()
        expect(page.get_by_text("QA Applicant C",exact=True).first).to_be_visible()
        expect(page.get_by_text("QA Applicant B",exact=True)).to_have_count(0)
        expect(page.get_by_text("QA Applicant D",exact=True)).to_have_count(0)
        page.screenshot(path=OUT/"07-confirmed-list.png",animations="disabled")
        (OUT/"results.json").write_text(json.dumps(log,indent=2,ensure_ascii=False))
        print("Complete and incomplete applications verified with the multilingual model and separate human decisions.")
    except Exception:
        page.screenshot(path=OUT/"debug.png")
        print(page.locator("body").inner_text()[-4000:])
        raise
    finally:
        browser.close()
