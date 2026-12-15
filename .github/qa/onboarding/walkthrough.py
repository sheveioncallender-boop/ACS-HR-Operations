import json
import os
from datetime import date, timedelta
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

BASE="http://127.0.0.1:8069"
OUT=Path("evidence")
OUT.mkdir(exist_ok=True)
f=json.loads(Path("fixture.json").read_text())
anchor=date.fromisoformat(f["anchor"])
roster=f["users"]
plans=["QA Before arrival","QA Orientation"]
feedback={"hr":"Welcome pack prepared.", "it":"Workstation ready for the first day.",
          "manager":"Orientation delivered.", "starter":"I attended orientation."}

def rpc(page,route,params):
    result=page.request.post(BASE+route,data={"jsonrpc":"2.0","id":1,"method":"call","params":params})
    assert result.ok, (route,result.status)
    data=result.json()
    if "error" in data:
        raise RuntimeError(data["error"]["data"].get("message","Odoo error"))
    return data["result"]

def model(page,name,method,args,**kw):
    return rpc(page,f"/web/dataset/call_kw/{name}/{method}",{
        "model":name,"method":method,"args":args,"kwargs":{
            "context":{"allowed_company_ids":[f["company"]],"lang":"en_US","tz":"UTC"},**kw}})

def staff_form():
    hr.goto(f"{BASE}/odoo/employees/{f['employee']}",wait_until="domcontentloaded")
    expect(hr.get_by_role("button",name="Launch Plan",exact=True).first).to_be_visible(timeout=90000)

def preview(plan,enter_date=True):
    staff_form()
    hr.get_by_role("button",name="Launch Plan",exact=True).first.click()
    dialog=hr.get_by_role("dialog")
    dialog.get_by_text(plan,exact=True).first.click()
    for which,summary,role,offset in f["tasks"]:
        if which==plan:
            expect(dialog.get_by_text(summary,exact=False).first).to_be_visible()
    if enter_date:
        widget=dialog.locator(".o_field_widget[name='plan_date']")
        widget.locator("[data-field='plan_date']").click()
        field=widget.locator("input")
        field.fill(anchor.strftime("%m/%d/%Y"))
        field.press("Tab")
        dialog.get_by_text("Plan Summary",exact=True).click()
        for which,summary,role,offset in f["tasks"]:
            if which==plan:
                expected_date=(anchor+timedelta(days=offset)).strftime("%b %-d, %Y")
                row=dialog.locator("tr").filter(has_text=summary)
                expect(row).to_contain_text(expected_date)
    return dialog

def activities(page):
    return model(page,"mail.activity","search_read",[[["res_model","=","hr.employee"],["res_id","=",f["employee"]]]],
        fields=["id","summary","user_id","date_deadline"])

def verify_scheduled(plans_expected):
    actual={x["summary"]:x for x in activities(hr)}
    tasks=[s for s in f["tasks"] if s[0] in plans_expected]
    assert set(actual)=={s[1] for s in tasks},actual
    for plan,summary,role,offset in tasks:
        row=actual[summary]
        assert row["user_id"][0]==roster[role] and row["date_deadline"]==str(anchor+timedelta(days=offset)),row
    return actual

def finish_task(role,task):
    page=pages[role]
    own=model(page,"mail.activity","search_read",[[["id","=",task["id"]],["user_id","=",roster[role]]]],fields=["summary","date_deadline"])
    assert len(own)==1 and own[0]["summary"]==task["summary"]
    if role=="it":
        row=page.locator("tr.o_data_row").filter(has_text=task["summary"])
        row.locator("button[name='action_done']").click()
        expect(row).to_have_count(0)
        matches=model(hr,"mail.message","search_read",[[["model","=","hr.employee"],["res_id","=",f["employee"]],["author_id","=",f["partners"][role]],["body","ilike",task["summary"]]]], fields=["id","body","author_id","model","res_id"],limit=1)
        assert matches and task["summary"] in matches[0]["body"],matches
        proof=matches[0]
    else:
        message=model(page,"mail.activity","action_feedback",[[task["id"]]],feedback=feedback[role])
        proof=model(hr,"mail.message","read",[[message],["body","author_id","model","res_id"]])[0]
        assert feedback[role] in proof["body"],proof
    assert proof["model"]=="hr.employee" and proof["res_id"]==f["employee"]
    assert proof["author_id"][0]==f["partners"][role]
    return {"task":task["summary"],"owner":task["user_id"][1],"deadline":task["date_deadline"],
            "feedback":feedback[role] if role!="it" else None}


def capture(page,tag):
    page.screenshot(path=OUT/f"{tag}.png",animations="disabled")

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ["CHROME_BIN"],args=["--no-sandbox"])
    pages={}
    for role,uid in roster.items():
        ctx=browser.new_context(viewport={"width":1340,"height":900},device_scale_factor=1)
        page=ctx.new_page()
        session=rpc(page,"/web/session/authenticate",{"db":"acs_onboarding_qa","login":"qa."+role,"password":os.environ["QA_PASSWORD"]})
        assert session["uid"]==uid
        pages[role]=page
    hr=pages["hr"]
    try:
        assert model(hr,"hr.employee","read",[[f["employee"]],["user_id"]])[0]["user_id"] is False
        prompt=preview(plans[1],False)
        def visible_owner(dialog, summary, role):
            row=dialog.locator("tr").filter(has_text=summary)
            avatar=row.locator("img").first
            expect(avatar).to_be_visible()
            attributes=avatar.evaluate("(img) => ({src: img.getAttribute('src'), alt: img.alt, title: img.title, container: img.parentElement.outerHTML.slice(0,950)})")
            print("SUMMARY OWNER", summary, attributes, flush=True)
            src=attributes["src"] or ""
            uid=str(roster[role])
            return ("/"+uid+"/") in src or ("id="+uid+"&") in src or src.endswith("id="+uid)
        assert visible_owner(prompt,"Confirm attendance","manager")
        print("EARLY PREVIEW", prompt.locator(".alert-warning:visible").count(), flush=True)
        capture(hr,"01-before-login")
        prompt.get_by_role("button",name="Discard",exact=True).last.click()
        verify_scheduled([])
        prompt=preview(plans[0])
        capture(hr,"02-before-arrival")
        prompt.get_by_role("button",name="Schedule",exact=True).click()
        prompt.wait_for(state="hidden")
        before=verify_scheduled(plans[:1])
        it=pages["it"]
        it.goto(f"{BASE}/odoo/action-{f['my_activities']}",wait_until="domcontentloaded")
        it.locator(".o_searchview").first.wait_for(timeout=90000)
        for facet in it.locator(".o_searchview_facet").all():
            if any(term in facet.inner_text().lower() for term in ("overdue", "today", "late", "past")):
                facet.locator(".o_facet_remove").click()
                break
        expect(it.get_by_text("Prepare workstation",exact=True).first).to_be_visible(timeout=90000)
        capture(it,"03-it-assignment")
        proof=[finish_task("it",before["Prepare workstation"]),finish_task("hr",before["Prepare welcome pack"])]
        verify_scheduled([])
        model(hr,"hr.employee","write",[[f["employee"]],{"user_id":roster["starter"]}])
        assert model(hr,"hr.employee","read",[[f["employee"]],["user_id"]])[0]["user_id"][0]==roster["starter"]
        prompt=preview(plans[1])
        assert visible_owner(prompt,"Lead orientation","manager")
        assert visible_owner(prompt,"Confirm attendance","starter")
        assert not prompt.locator(".alert-danger:visible").count()
        capture(hr,"04-orientation")
        prompt.get_by_role("button",name="Schedule",exact=True).click()
        prompt.wait_for(state="hidden")
        after=verify_scheduled(plans[1:])
        proof.extend([finish_task("manager",after["Lead orientation"]),finish_task("starter",after["Confirm attendance"])])
        verify_scheduled([])
        staff_form()
        chatter=hr.locator(".o-mail-Chatter")
        expect(chatter.get_by_text(feedback["starter"],exact=False).first).to_be_visible(timeout=30000)
        chatter.get_by_text(feedback["starter"],exact=False).first.scroll_into_view_if_needed()
        capture(hr,"05-completed-history")
        (OUT/"results.json").write_text(json.dumps({"plan_date":str(anchor),"early_preview_discarded":True,"open_after":0,"tasks":proof},indent=2))
        print("ONBOARDING RESULT",json.dumps(proof),flush=True)
    except Exception:
        for key,page in pages.items():
            if page.url!="about:blank":
                print("SCREEN",key,page.locator("body").inner_text()[-3500:],flush=True)
                capture(page,"debug-"+key)
        raise
    finally:
        browser.close()
