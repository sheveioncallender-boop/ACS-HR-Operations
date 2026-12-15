"""Capture staff-facing Odoo screens and reconcile the same request across three sessions."""
from pathlib import Path
import json
import os
import re
import time
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8069"
DB = "acs_leave_screens"
OUT = Path("evidence")
OUT.mkdir(exist_ok=True)
fixture = json.loads(Path("fixture.json").read_text())
roles = fixture["roles"]
rows = []

def rpc(page, path, params):
    res = page.request.post(BASE + path, data={"jsonrpc": "2.0", "method": "call", "params": params, "id": 1})
    res.raise_for_status() if hasattr(res, "raise_for_status") else None
    data = res.json()
    if "error" in data:
        raise RuntimeError(data["error"]["data"].get("message", "Odoo request failed"))
    return data["result"]

def model(page, name, method, args, **kwargs):
    ctx = {"lang": "en_US", "tz": "UTC", "allowed_company_ids": [fixture["company"]]}
    return rpc(page, "/web/dataset/call_kw/" + name + "/" + method, {
        "model": name, "method": method, "args": args, "kwargs": {"context": ctx, **kwargs},
    })

def record():
    return model(staff, "hr.leave", "read", [[leave_id], ["state", "number_of_days", "first_approver_id", "second_approver_id"]])[0]

def form(page, route, tag):
    page.goto(f"{BASE}/odoo/{route}/{leave_id}", wait_until="domcontentloaded")
    page.locator(".o_form_view .o_statusbar_status").filter(visible=True).first.wait_for(timeout=90000)
    page.screenshot(path=OUT / f"{tag}-request.png", animations="disabled")
    return page.locator(".o_form_view").inner_text()

def balance(tag, expected_state, approved, planned):
    data = model(staff, "hr.leave.type", "get_allocation_data_request", [fixture["request_date"], False])
    val = next(row[1] for row in data if row[3] == fixture["leave_type"])
    values = {key: val[key] for key in ["max_leaves", "leaves_approved", "leaves_requested", "remaining_leaves", "virtual_remaining_leaves"]}
    assert list(values.values()) == [5, approved, planned, 5 - approved, 5 - approved - planned], values
    rec = record() if expected_state else {}
    assert rec.get("state") == expected_state, rec
    approvers = [rec.get(f"{level}_approver_id") or False for level in ["first", "second"]]
    if expected_state == "confirm":
        assert not any(approvers), approvers
    if expected_state in ("validate1", "validate"):
        assert approvers[0][0] == roles["manager"]["employee"], approvers
        assert (approvers[1][0] if approvers[1] else False) == (roles["officer"]["employee"] if expected_state == "validate" else False), approvers
    staff.goto(BASE + "/odoo/time-off", wait_until="domcontentloaded")
    card = staff.locator(".o_timeoff_card").filter(has_text="ACS QA Annual Leave")
    card.locator(".o_timeoff_details").click(timeout=90000)
    pop = staff.locator(".o_popover, .popover").filter(has_text="Allocated").last
    pop.wait_for()
    labels = {"Allocated": 5, "Approved": approved, "Planned": planned, "Available": 5-approved-planned}
    for name, amount in labels.items():
        line = pop.locator("li").filter(has_text=name).inner_text()
        assert re.search(r":\s*" + str(amount) + r"(?:\.0+)?\s*$", line), line
    staff.screenshot(path=OUT / f"{tag}-balance.png", animations="disabled")
    rows.append({"stage": tag, "state": expected_state, "values": values, "approvers": approvers, "request_id": rec.get("id")})
    (OUT / "results.json").write_text(json.dumps({"date": fixture["request_date"], "stages": rows}, indent=2))
    print(tag, expected_state, values, flush=True)

def advance(page, expected):
    button = page.locator("button[name='action_approve']:visible").first
    button.click()
    for _ in range(40):
        if record()["state"] == expected:
            return
        page.wait_for_timeout(250)
    raise AssertionError("Approval did not change state: " + page.locator("body").inner_text()[:800])

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ["CHROME_BIN"], args=["--no-sandbox"])
    pages = {}
    for role in roles:
        ctx = browser.new_context(viewport={"width": 1280, "height": 780}, device_scale_factor=1)
        page = ctx.new_page()
        session = rpc(page, "/web/session/authenticate", {"db": DB, "login": "qa." + role, "password": os.environ["QA_PASSWORD"]})
        assert session["uid"] == roles[role]["user"]
        pages[role] = page
    staff, manager, officer = (pages[key] for key in ["employee", "manager", "officer"])
    try:
        balance("01-opening", None, 0, 0)
        leave_id = model(staff, "hr.leave", "create", [{
            "name": "ACS QA one-day request", "employee_id": roles["employee"]["employee"],
            "holiday_status_id": fixture["leave_type"], "request_date_from": fixture["request_date"],
            "request_date_to": fixture["request_date"],
        }])
        if isinstance(leave_id, list):
            leave_id, = leave_id
        assert record()["number_of_days"] == 1
        balance("02-submitted", "confirm", 0, 1)
        form(manager, "time-off-approval", "02-submitted")
        advance(manager, "validate1")
        balance("03-first-approval", "validate1", 0, 1)
        form(officer, "time-off-approval", "03-first-approval")
        advance(officer, "validate")
        balance("04-final-approval", "validate", 1, 0)
        form(staff, "my-time-off", "04-final-approval")
    except Exception:
        for role, page in pages.items():
            if page.url != "about:blank":
                print(role, page.url, page.locator("body").inner_text()[:1800], flush=True)
                page.screenshot(path=OUT / f"debug-{role}.png")
        raise
    finally:
        browser.close()
