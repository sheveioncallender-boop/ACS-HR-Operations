import json
import os
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:8069"
OUT = Path("evidence")
OUT.mkdir(exist_ok=True)
fixture = json.loads(Path("fixture.json").read_text())


def rpc(page, path, params):
    response = page.request.post(BASE+path, data={"jsonrpc":"2.0","id":1,"method":"call","params":params})
    assert response.ok
    return response.json()


def call(page, model, method, args, **kwargs):
    reply = rpc(page,"/web/dataset/call_kw/"+model+"/"+method,{"model":model,"method":method,"args":args,"kwargs":kwargs})
    assert "error" not in reply,reply.get("error",{}).get("data",{}).get("message")
    return reply["result"]


def widget(page, name):
    return page.locator(".o_field_widget[name='"+name+"']")


def hub_menu(page):
    page.goto(BASE+f"/odoo/action-{fixture['hub']}?menu_id={fixture['menu']}")
    page.locator(".o_main_navbar").get_by_text("Recruitment",exact=True).click(timeout=60000)


def report(page, name, take_screens=False):
    hub_menu(page)
    page.locator(".dropdown-menu:visible, [role=menu]:visible").get_by_text("Interview reports",exact=True).first.click()
    page.get_by_role("button",name="New",exact=True).first.click(timeout=30000)
    widget(page,"name").locator("input").fill(name)
    widget(page,"job_id").locator("input").fill("QA Inventory Officer")
    page.get_by_text("QA Inventory Officer",exact=True).last.click()
    widget(page,"policy_ref").locator("input").fill("QA worked example · 60/40")
    widget(page,"tie_rule").click()
    page.get_by_text("Shared rank, skip the next place (1, 1, 3)",exact=True).last.click()
    widget(page,"missing_rule").click()
    page.get_by_text("Rank completed candidates provisionally",exact=True).last.click()
    page.get_by_role("button",name="Load shortlist and criteria",exact=True).click()
    rows = widget(page,"weight_ids").locator("tr.o_data_row")
    expect(rows).to_have_count(2)
    for row,score in zip(rows.all(),["60","40"]):
        cell = row.locator("td[name=weight]")
        cell.click()
        entry = cell.locator("input")
        entry.fill(score)
        entry.press("Tab")
    expect(widget(page,"candidate_ids").locator("tr.o_data_row")).to_have_count(4)
    if take_screens:
        page.locator(".o_form_sheet").screenshot(path=OUT/"01-config.png")
    page.get_by_role("button",name="Generate report",exact=True).click()
    expect(page.get_by_role("button",name="Print report",exact=True)).to_be_visible(timeout=30000)
    summary = widget(page,"summary_html")
    expect(summary).to_contain_text("Candidate ranking",timeout=15000)
    snapshot, = call(page,"acs.interview.report","search_read",[[["name","=",name]]],fields=["snapshot","state"])
    assert snapshot["state"]=="generated"
    return snapshot, summary


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ["CHROME_BIN"],args=["--no-sandbox"])
    pages={}
    try:
        for role in ("hr","a","b"):
            p=browser.new_context(viewport={"width":1380,"height":960},reduced_motion="reduce").new_page()
            who=fixture["people"][role]
            assert rpc(p,"/web/session/authenticate",{"db":"acs_ranking_qa","login":who["login"],"password":os.environ["QA_PASSWORD"]})["result"]["uid"]==who["uid"]
            pages[role]=p
        hr=pages["hr"]
        first, summary=report(hr,"QA Interview Comparison",True)
        expected=[("QA Alpha","80.00",1),("QA Bravo","80.00",1),("QA Charlie","60.00",3),("QA Delta",None,None)]
        def triples(record):
            return [(r["candidate"],r["total"],r["rank"]) for r in record["snapshot"]["rows"]]
        assert triples(first)==expected,triples(first)
        assert first["snapshot"]["rows"][-1]["submitted"]==1
        summary.locator("table").first.screenshot(path=OUT/"02-provisional.png")
        summary.locator("table").nth(2).screenshot(path=OUT/"03-breakdown.png")
        with hr.expect_download(timeout=60000) as pending:
            hr.get_by_role("button",name="Print report",exact=True).click()
        pdf=OUT/"ranking-example.pdf"
        pending.value.save_as(pdf)
        assert pdf.read_bytes().startswith(b"%PDF") and pdf.stat().st_size>4000
        report_id=first["id"]
        hub_menu(pages["a"])
        expect(pages["a"].locator(".dropdown-menu:visible").get_by_text("Interview reports",exact=True)).not_to_be_visible()
        assert call(pages["b"],"acs.interview.report","search_count",[[["id","=",report_id]]])==0
        b=pages["b"]
        b.goto(BASE+f"/odoo/action-{fixture['cards_action']}/{fixture['late_card']}")
        marks=widget(b,"mark_ids").locator("tr.o_data_row")
        expect(marks).to_have_count(2)
        for row,score in zip(marks.all(),["4","3"]):
            row.locator("td[name=points]").click()
            row.locator("td[name=points] input").fill(score)
            comment=row.locator("td[name=comment] textarea,td[name=comment] input").first
            comment.fill("QA final interview evidence entered.");comment.press("Tab")
        b.get_by_role("button",name="Submit scorecard",exact=True).click()
        expect(b.get_by_role("button",name="Submit scorecard",exact=True)).not_to_be_visible()
        second, summary=report(hr,"QA Completed Interview Comparison")
        assert triples(second)==[("QA Delta","82.00",1),("QA Alpha","80.00",2),("QA Bravo","80.00",2),("QA Charlie","60.00",4)],triples(second)
        summary.locator("table").first.screenshot(path=OUT/"04-complete.png")
        old,=call(hr,"acs.interview.report","read",[[report_id],["snapshot"]])
        assert triples(old)==expected
        (OUT/"results.json").write_text(json.dumps({"first":first["snapshot"],"second":second["snapshot"],"pdf_verified":True}))
        print("Verified the ACS menu, criterion weights, individual marks, a tie, an incomplete assessment, the completed ranking and PDF download.")
    except Exception:
        for role,p in pages.items():
            if p.url!="about:blank":
                print(role,p.url,p.locator("body").inner_text()[-2900:],flush=True)
                p.screenshot(path=OUT/f"debug-{role}.png")
        raise
    finally:
        browser.close()
