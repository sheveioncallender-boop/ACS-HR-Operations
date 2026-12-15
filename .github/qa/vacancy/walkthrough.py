import json
import os
from time import monotonic, sleep
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:8069"
OUT = Path("evidence")
OUT.mkdir(exist_ok=True)
fixture = json.loads(Path("fixture.json").read_text())


def rpc(page, route, params):
    req = page.request.post(BASE + route, data={"jsonrpc": "2.0", "id": 1, "method": "call", "params": params})
    assert req.ok, req.status
    data = req.json()
    assert "error" not in data, data.get("error", {}).get("data", {}).get("message")
    return data["result"]


def read_state(page):
    return rpc(page, "/web/dataset/call_kw/hr.job/read", {
        "model": "hr.job", "method": "read",
        "args": [[fixture["job"]], ["acs_request_state", "is_published", "acs_requested_by", "acs_decided_by"]],
        "kwargs": {},
    })[0]


def open_request(page):
    page.goto(f"{BASE}/odoo/action-{fixture['action']}/{fixture['job']}", wait_until="domcontentloaded")
    tab = page.get_by_role("tab", name="Vacancy Request", exact=True)
    tab.wait_for(timeout=90000)
    tab.click()


def capture(page, name):
    page.screenshot(path=OUT / (name + ".png"), animations="disabled")


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ["CHROME_BIN"], args=["--no-sandbox"])
    pages = {}
    for role, uid in fixture["actors"].items():
        page = browser.new_context(viewport={"width": 1320, "height": 870}).new_page()
        session = rpc(page, "/web/session/authenticate", {
            "db": "acs_vacancy_qa", "login": "qa." + role, "password": os.environ["QA_PASSWORD"],
        })
        assert session["uid"] == uid
        pages[role] = page
    officer, approver = pages["requester"], pages["approver"]
    visitor = browser.new_context(viewport={"width": 1320, "height": 870}).new_page()
    history = []

    def step(page, state, published):
        item = read_state(page)
        assert (item["acs_request_state"], item["is_published"]) == (state, published), item
        history.append(item)

    def check_listing(published):
        visitor.goto(BASE + "/jobs?search=QA%20Operations%20Officer", wait_until="domcontentloaded")
        link = visitor.get_by_role("link", name=fixture["job_title"], exact=False)
        if published:
            expect(link.first).to_be_visible(timeout=20000)
        else:
            expect(link).to_have_count(0)

    try:
        open_request(officer)
        step(officer, "draft", False)
        capture(officer, "01-draft")
        officer.get_by_role("button", name="Submit for Approval", exact=True).click()
        expect(officer.locator(".o_field_widget[name='acs_request_state']")).to_contain_text("Awaiting approval")
        step(officer, "pending", False)
        check_listing(False)
        open_request(approver)
        capture(approver, "02-review")
        approver.get_by_role("button", name="Return for Revision").click()
        expect(approver.locator(".o_field_widget[name='acs_request_state']")).to_contain_text("Returned")
        step(approver, "returned", False)
        open_request(officer)
        officer.get_by_role("button", name="Submit for Approval", exact=True).click()
        expect(officer.locator(".o_field_widget[name='acs_request_state']")).to_contain_text("Awaiting approval")
        open_request(approver)
        approver.get_by_role("button", name="Approve Vacancy", exact=True).click()
        expect(approver.locator(".o_field_widget[name='acs_request_state']")).to_contain_text("Approved")
        step(approver, "approved", False)
        capture(approver, "03-approved")
        check_listing(False)
        open_request(officer)
        # The form label points to the native checkbox even when the widget wrapper changes.
        label = officer.locator("label").filter(has_text="Published on website").first
        control_id = label.get_attribute("for")
        assert control_id, "Publication label must reference a control"
        switch = officer.locator(f"[id='{control_id}']")
        switch.click()
        save = officer.locator(".o_form_button_save:visible")
        if save.count():
            save.click()
        deadline = monotonic() + 20
        while not read_state(officer)["is_published"] and monotonic() < deadline:
            sleep(0.2)
        step(officer, "approved", True)
        check_listing(True)
        capture(visitor, "04-public")
        (OUT / "results.json").write_text(json.dumps(history, indent=2))
    except Exception:
        for role, page in pages.items():
            capture(page, "debug-" + role)
        capture(visitor, "debug-public")
        raise
    finally:
        browser.close()
