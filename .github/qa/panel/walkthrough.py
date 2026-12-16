import json
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE="http://127.0.0.1:8069"
OUT=Path("evidence")
OUT.mkdir(exist_ok=True)
fix=json.loads(Path("fixture.json").read_text())
result={}


def rpc(page,route,params):
    response=page.request.post(BASE+route,data={"jsonrpc":"2.0","id":1,"method":"call","params":params})
    assert response.ok, response.status
    return response.json()


def orm(page,model,method,args,kwargs=None):
    data=rpc(page,"/web/dataset/call_kw/"+model+"/"+method,{"model":model,"method":method,"args":args,"kwargs":kwargs or {}})
    assert "error" not in data, data.get("error",{}).get("data",{}).get("message")
    return data["result"]


def widget(page,name):
    return page.locator(".o_field_widget[name='"+name+"']")


def cards(page,event):
    return orm(page,"acs.interview.scorecard","search_read",[[["event_id","=",event]]],
               {"fields":["user_id","state","max_points","mark_ids","submitted_at"],"order":"user_id"})


def field_input(row,name):
    return row.locator("td[name='"+name+"'] input,td[name='"+name+"'] textarea").first


def save_if_needed(page):
    save=page.locator("button.o_form_button_save")
    if save.count() and save.is_visible():
        save.click()
        expect(save).not_to_be_visible()


def open_hub(page):
    page.goto(BASE+f"/odoo/action-{fix['hub_action']}?menu_id={fix['hub_menu']}")
    return page.locator(".o_kanban_record button")


def open_recruitment_menu(page, label):
    print("Opening ACS Recruitment menu item", label, flush=True)
    open_hub(page)
    nav = page.locator(".o_main_navbar")
    nav.get_by_text("Recruitment", exact=True).click(timeout=35000)
    page.locator(".dropdown-menu:visible, [role=menu]:visible").get_by_text(label, exact=True).first.click()


def assess(page,role,event,values):
    tile = open_hub(page).filter(has_text="My pending scorecards")
    expect(tile).to_contain_text("1", timeout=45000)
    if role == "a":
        page.locator(".o_kanban_renderer").screenshot(path=OUT/"00-my-work.png", animations="disabled")
    tile.click()
    row=page.locator("tr.o_data_row")
    expect(row).to_have_count(1,timeout=45000)
    row.click()
    who=fix["people"][role]
    expect(widget(page,"user_id")).to_contain_text(who["name"])
    rows=page.locator(".o_field_widget[name='mark_ids'] tr.o_data_row")
    expect(rows).to_have_count(2)
    for index,(criterion,score,comment) in enumerate(values):
        r=rows.nth(index)
        expect(r.locator("td[name=criterion]")).to_contain_text(criterion)
        r.locator("td[name=points]").click()
        field_input(r,"points").fill(score)
        field_input(r,"comment").fill(comment)
        field_input(r,"comment").press("Tab")
    save_if_needed(page)
    mine,=cards(page,event)
    assert mine["state"]=="draft" and mine["user_id"][0]==who["uid"]
    page.get_by_role("button",name="Submit scorecard",exact=True).click()
    expect(page.get_by_role("button",name="Submit scorecard",exact=True)).not_to_be_visible(timeout=20000)
    saved,=cards(page,event)
    assert saved["state"]=="submitted" and saved["submitted_at"]
    marks=orm(page,"acs.interview.mark","read",[saved["mark_ids"],["criterion","points","comment"]])
    assert [(x["criterion"],x["points"],x["comment"]) for x in marks]==values,marks
    page.locator(".o_form_sheet").first.screenshot(path=OUT/("0"+("3" if role=="a" else "4")+"-panel-"+role+".png"),animations="disabled")
    return saved,marks


with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ["CHROME_BIN"],args=["--no-sandbox"])
    pages={}
    try:
        for key in ["hr","a","b","other"]:
            p=browser.new_context(viewport={"width":1380,"height":960},reduced_motion="reduce").new_page()
            actor=fix["people"][key]
            auth=rpc(p,"/web/session/authenticate",{"db":"acs_panel_qa","login":actor["login"],"password":os.environ["QA_PASSWORD"]})
            assert auth["result"]["uid"]==actor["uid"]
            pages[key]=p
        hr=pages["hr"]
        tile = open_hub(hr).filter(has_text="Confirmed shortlist")
        expect(tile).to_contain_text("1", timeout=60000)
        tile.click()
        hr.get_by_text("QA Interview Candidate", exact=True).first.click(timeout=40000)
        hr.get_by_role("tab",name="Shortlist Review").click(timeout=75000)
        hr.get_by_role("button",name="Schedule panel interview",exact=True).click()
        dialog=hr.get_by_role("dialog")
        dialog.locator("input[id^=location]").fill("QA Interview Room")
        dialog.locator("input[id^=max_points]").fill("5")
        for k in ("a","b"):
            name=fix["people"][k]["name"]
            search=widget(dialog,"panel_ids").locator("input")
            search.fill(name)
            dialog.get_by_text(name,exact=True).last.click()
        dialog.screenshot(path=OUT/"01-schedule.png",animations="disabled")
        dialog.get_by_role("button",name="Schedule interview",exact=True).click()
        expect(widget(hr,"acs_panel_progress")).to_contain_text("0 of 2 submitted",timeout=30000)
        found=orm(hr,"calendar.event","search_read",[[["applicant_id","=",fix["app"]]]],
                  {"fields":["name","start","stop","location","privacy","acs_panel_ids","partner_ids"]})
        event,=found
        assert event["privacy"]=="private" and len(event["partner_ids"])==4 and set(event["acs_panel_ids"])=={fix["people"][k]["uid"] for k in ("a","b")}
        hr.locator(".o_form_sheet").first.screenshot(path=OUT/"02-meeting.png",animations="disabled")
        assert cards(hr,event["id"])==[] and cards(pages["other"],event["id"])==[]
        ready={}
        ready["a"]=assess(pages["a"],"a",event["id"],[
            ("Plan an inventory count.","4","Set a count timetable and assigned independent counters."),
            ("Investigate a stock variance.","3.5","Checked movement history and identified one posting delay.")])
        assert len(cards(hr,event["id"]))==1
        b_visible=cards(pages["b"],event["id"])
        assert len(b_visible)==1 and b_visible[0]["user_id"][0]==fix["people"]["b"]["uid"]
        ready["b"]=assess(pages["b"],"b",event["id"],[
            ("Plan an inventory count.","0","The follow-up example did not establish an independent count."),
            ("Investigate a stock variance.","4.5","Reconciled the unexplained difference against receiving and issue records.")])
        hr.reload()
        expect(widget(hr,"acs_panel_progress")).to_contain_text("2 of 2 submitted",timeout=45000)
        hr.get_by_role("button",name="Submitted scorecards",exact=True).click()
        hrows=hr.locator("tr.o_data_row")
        expect(hrows).to_have_count(2)
        hr.screenshot(path=OUT/"05-submissions.png",animations="disabled")
        for key in ("a","b"):
            hr.get_by_text(fix["people"][key]["name"],exact=True).first.click()
            expect(widget(hr,"mark_ids")).to_contain_text(ready[key][1][0]["comment"])
            assert not hr.get_by_role("button",name="Submit scorecard",exact=True).is_visible()
            if key=="a":
                hr.go_back()
                expect(hrows).to_have_count(2)
        assert cards(pages["other"],event["id"])==[]
        assert all(len(cards(pages[k],event["id"]))==1 for k in ("a","b"))
        for key in ("a", "b", "other"):
            tile = open_hub(pages[key]).filter(has_text="My pending scorecards")
            expect(tile).to_contain_text("0", timeout=45000)
        for label, item in (("Vacancy requests", "QA Inventory Officer"), ("Applications", "QA Interview Candidate"),
                            ("Confirmed shortlist", "QA Interview Candidate"), ("Submitted panel scorecards", fix["people"]["b"]["name"])):
            open_recruitment_menu(hr, label)
            expect(hr.locator(".o_content").get_by_text(item, exact=True).first).to_be_visible(timeout=30000)
        open_recruitment_menu(pages["a"], "My Panel Scorecards")
        expect(pages["a"].locator("tr.o_data_row")).to_have_count(1)
        expect(pages["a"].locator("tr.o_data_row")).to_contain_text("Submitted")
        pages["a"].locator(".o_main_navbar").get_by_text("Recruitment", exact=True).click()
        expect(pages["a"].get_by_text("Submitted panel scorecards", exact=True)).not_to_be_visible()
        result={"hub_verified": True, "recruitment_menu_verified": True, "event":event,"cards":{k:{"state":v[0]["state"],"marks":v[1]} for k,v in ready.items()},
                "hr_visible_before":0,"hr_visible_after":2,"unassigned_visible":0}
        (OUT/"results.json").write_text(json.dumps(result,indent=2))
        print("Verified native calendar meeting, two private scorecards, zero and decimal scores, and HR review.")
    except Exception:
        for key,p in pages.items():
            if p.url != "about:blank":
                print(key,p.url,p.locator("body").inner_text()[-1600:],flush=True)
                p.screenshot(path=OUT/f"debug-{key}.png")
        raise
    finally:
        browser.close()
