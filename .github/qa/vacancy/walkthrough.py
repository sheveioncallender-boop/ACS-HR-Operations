import json
import os
from time import monotonic, sleep
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from languages import prepare_public_text, check_public_languages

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
        "args": [[fixture["job"]], ["acs_request_state", "is_published", "acs_requested_by", "acs_decided_by", "acs_reviewer_id", "acs_reason"]],
        "kwargs": {},
    })[0]


def open_request(page):
    page.goto(f"{BASE}/odoo/action-{fixture['action']}/{fixture['job']}", wait_until="domcontentloaded")
    tab = page.get_by_role("tab", name="Vacancy Request", exact=True)
    tab.wait_for(timeout=90000)
    tab.click()


def read_records(page, model, method, args):
    return rpc(page, f"/web/dataset/call_kw/{model}/{method}", {
        "model": model, "method": method, "args": args, "kwargs": {},
    })


def wait_for_value(read, expected):
    deadline = monotonic() + 30
    while True:
        result = read()
        if result == expected:
            return
        if monotonic() >= deadline:
            raise AssertionError(f"Expected {expected!r}; last value {result!r}")
        sleep(0.25)


def open_settings(admin):
    admin.goto(f"{BASE}/odoo/action-{fixture['settings_action']}", wait_until="domcontentloaded")
    field = admin.locator("input[id^='acs_vacancy_approver_id'], .o_field_widget[name='acs_vacancy_approver_id'] input").first
    field.wait_for(timeout=90000)
    return field


def configure_approver(admin):
    field = open_settings(admin)
    expect(field).to_have_value("")
    field.fill("QA Vacancy Approver")
    admin.get_by_text("QA Vacancy Approver", exact=True).last.click()
    admin.get_by_role("button", name="Save", exact=True).first.click()
    def company_approver():
        company, = read_records(admin, "res.company", "read", [[fixture["company"]], ["acs_vacancy_approver_id"]])
        selected = company["acs_vacancy_approver_id"]
        return selected and selected[0]
    wait_for_value(company_approver, fixture["actors"]["approver"])
    field = open_settings(admin)
    expect(field).to_have_value("QA Vacancy Approver")
    field.scroll_into_view_if_needed()
    capture(admin, "00-settings")
    setting = field.locator("xpath=ancestor::*[contains(concat(' ',normalize-space(@class),' '),' o_setting_box ')][1]")
    if setting.count():
        setting.screenshot(path=OUT / "00-setting-detail.png")


def create_position(officer):
    officer.goto(f"{BASE}/odoo/action-{fixture['action']}/new", wait_until="domcontentloaded")
    officer.get_by_role("tab", name="Vacancy Request", exact=True).click(timeout=90000)
    officer.locator("textarea[id^='name_'],input[id^='name_']").filter(visible=True).first.fill(fixture["job_title"])
    officer.locator("textarea[id^='acs_reason']").fill("Provide coverage for the operations desk during the new intake.")
    officer.locator("button.o_form_button_save").click()
    def find_job():
        ids = read_records(officer, "hr.job", "search", [[["name", "=", fixture["job_title"]]]])
        if len(ids) == 1:
            fixture["job"] = ids[0]
        return len(ids)
    wait_for_value(find_job, 1)


def change_visibility(officer, published):
    label = officer.locator("label").filter(has_text="Published on website").first
    control_id = label.get_attribute("for")
    assert control_id
    officer.locator(f"[id='{control_id}']").click()
    wait_for_value(lambda: read_state(officer)["is_published"], published)


def capture(page, name):
    page.screenshot(path=OUT / (name + ".png"), animations="disabled")


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ["CHROME_BIN"], args=["--no-sandbox"])
    pages = {}
    for role, uid in fixture["actors"].items():
        page = browser.new_context(viewport={"width": 1320, "height": 870}).new_page()
        session = rpc(page, "/web/session/authenticate", {
            "db": "acs_vacancy_qa", "login": fixture["logins"][role], "password": os.environ["QA_PASSWORD"],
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
        configure_approver(pages["settings"])
        create_position(officer)
        open_request(officer)
        step(officer, "draft", False)
        capture(officer, "01-draft")
        prepare_public_text(officer, fixture, OUT)
        officer.get_by_role("button", name="Submit for Approval", exact=True).click()
        expect(officer.locator(".o_field_widget[name='acs_request_state']")).to_contain_text("Awaiting approval")
        step(officer, "pending", False)
        assert history[-1]["acs_reviewer_id"][0] == fixture["actors"]["approver"]
        expect(officer.get_by_role("button", name="Approve Vacancy")).to_have_count(0)
        check_listing(False)
        open_request(approver)
        capture(approver, "02-review")
        approver.get_by_role("button", name="Return for Revision").click()
        expect(approver.locator(".o_field_widget[name='acs_request_state']")).to_contain_text("Returned")
        step(approver, "returned", False)
        open_request(officer)
        officer.locator("textarea[id^='acs_reason']").fill("Cover the approved operations desk shifts during the new intake.")
        officer.get_by_role("button", name="Submit for Approval", exact=True).click()
        expect(officer.locator(".o_field_widget[name='acs_request_state']")).to_contain_text("Awaiting approval")
        open_request(approver)
        approver.get_by_role("button", name="Approve Vacancy", exact=True).click()
        expect(approver.locator(".o_field_widget[name='acs_request_state']")).to_contain_text("Approved")
        step(approver, "approved", False)
        capture(approver, "03-approved")
        check_public_languages(browser, BASE, fixture, OUT, False)
        check_listing(False)
        open_request(officer)
        change_visibility(officer, True)
        step(officer, "approved", True)
        check_listing(True)
        capture(visitor, "04-public")
        check_public_languages(browser, BASE, fixture, OUT, True)
        expect(officer.get_by_role("button", name="Reopen Request")).to_have_count(0)
        change_visibility(officer, False)
        step(officer, "approved", False)
        check_listing(False)
        expect(officer.get_by_role("button", name="Reopen Request")).to_be_visible()
        capture(officer, "05-unpublished")
        check_public_languages(browser, BASE, fixture, OUT, False)
        officer.get_by_role("button", name="Reopen Request").click()
        expect(officer.locator(".o_field_widget[name='acs_request_state']")).to_contain_text("Draft")
        step(officer, "draft", False)
        assert not history[-1]["acs_decided_by"]
        revised = "Cover the revised operations desk schedule."
        officer.locator("textarea[id^='acs_reason']").fill(revised)
        officer.get_by_role("button", name="Submit for Approval", exact=True).click()
        expect(officer.locator(".o_field_widget[name='acs_request_state']")).to_contain_text("Awaiting approval")
        step(officer, "pending", False)
        assert history[-1]["acs_reason"] == revised and not history[-1]["acs_decided_by"]
        open_request(approver)
        capture(approver, "06-reopened")
        check_listing(False)
        (OUT / "results.json").write_text(json.dumps(history, indent=2))
    except Exception:
        for role, page in pages.items():
            capture(page, "debug-" + role)
        capture(visitor, "debug-public")
        raise
    finally:
        browser.close()
