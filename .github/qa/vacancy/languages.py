import json
from urllib.parse import urlparse

from playwright.sync_api import expect

COPY = {
    "en_US": {
        "name": "QA Operations Officer",
        "acs_eligibility": "At least two years of experience in operations are required.",
        "acs_selection": "Applications are assessed on process documentation and coordination skills.",
        "headings": ("Eligibility criteria", "Selection criteria"),
    },
    "fr_FR": {
        "name": "Chargé des opérations (test)",
        "acs_eligibility": "Au moins deux ans d’expérience dans le domaine des opérations sont requis.",
        "acs_selection": "Les candidatures sont évaluées selon la capacité à documenter les processus et à coordonner les activités.",
        "headings": ("Critères d’admissibilité", "Critères de sélection"),
    },
    "es_ES": {
        "name": "Oficial de operaciones (prueba)",
        "acs_eligibility": "Se requieren al menos dos años de experiencia en operaciones.",
        "acs_selection": "Se evalúa la capacidad para documentar procesos y coordinar actividades.",
        "headings": ("Criterios de elegibilidad", "Criterios de selección"),
    },
}


def fill_translations(page, field, languages, fixture, screenshot=None):
    # Text and Char both expose Odoo's native translation button next to the input.
    widget = page.locator(f".o_field_widget[name='{field}']").filter(visible=True).first
    source = widget.locator("textarea,input").filter(visible=True).first
    source.click()
    widget.hover()
    button = widget.locator("button.o_field_translate")
    try:
        button.click(timeout=10000)
    except Exception:
        print("Translation field", field, widget.evaluate("(element) => element.outerHTML.slice(0, 3500)"), flush=True)
        raise
    dialog = page.get_by_role("dialog")
    for code in languages:
        lang_name = fixture["languages"][code]["label"]
        row = dialog.locator(".o_translation_dialog .row").filter(has=page.get_by_text(lang_name, exact=True))
        box = row.locator(".translation textarea,.translation input")
        box.fill(COPY[code][field])
        box.press("Tab")
    if screenshot:
        dialog.screenshot(path=screenshot, animations="disabled")
    dialog.get_by_role("button", name="Save", exact=True).click()
    expect(dialog).to_have_count(0)


def prepare_public_text(page, fixture, out):
    page.get_by_role("tab", name="Vacancy Text", exact=True).click()
    for field in ("acs_eligibility", "acs_selection"):
        page.locator(f"textarea[id^='{field}']").fill(COPY["en_US"][field])
    page.locator("button.o_form_button_save").click()
    fill_translations(page, "name", ["fr_FR", "es_ES"], fixture)
    fill_translations(page, "acs_eligibility", ["fr_FR", "es_ES"], fixture)
    fill_translations(page, "acs_selection", ["fr_FR"], fixture)
    check = page.get_by_role("button", name="Check Language Versions", exact=True)
    check.click()
    warning = page.get_by_role("dialog")
    expect(warning).to_contain_text("Selection criteria")
    expect(warning).to_contain_text(fixture["languages"]["es_ES"]["label"])
    warning.screenshot(path=out / "10-missing-spanish.png")
    warning.get_by_role("button").filter(has_text="Close").first.click()
    fill_translations(page, "acs_selection", ["es_ES"], fixture, out / "11-translations.png")
    check.click()
    expect(page.get_by_text("All three language versions have a title and both sets of criteria.", exact=True)).to_be_visible()
    page.screenshot(path=out / "12-ready.png", animations="disabled")
    page.get_by_role("tab", name="Vacancy Request", exact=True).click()


def check_public_languages(browser, base, fixture, out, published):
    verified = {}
    for code, copy in COPY.items():
        context = browser.new_context(locale=code.replace("_", "-"), viewport={"width": 1320, "height": 960})
        try:
            page = context.new_page()
            prefix = "" if code == "en_US" else "/" + fixture["languages"][code]["url"]
            response = page.goto(base + prefix + "/jobs", wait_until="domcontentloaded")
            assert response and response.ok, (code, page.url)
            expect(page.locator("html")).to_have_attribute("lang", code.replace("_", "-"))
            title = page.get_by_role("heading", name=copy["name"], exact=True)
            if not published:
                expect(title).to_have_count(0)
                continue
            expect(title).to_be_visible()
            title.click()
            expect(page.get_by_role("heading", name=copy["name"], exact=True, level=1)).to_be_visible()
            expect(page.locator("html")).to_have_attribute("lang", code.replace("_", "-"))
            path = urlparse(page.url).path
            assert path.startswith(prefix + "/jobs/") and path.rsplit("-", 1)[-1] == str(fixture["job"]), (code, path)
            expect(page.locator(".js_hr_recruitment")).not_to_contain_text("Lead the entire sales cycle")
            expect(page.locator(".js_hr_recruitment")).not_to_contain_text("As an employee of our company")
            criteria = page.locator("#acs_vacancy_criteria")
            for heading in copy["headings"]:
                expect(criteria.get_by_role("heading", name=heading, exact=True)).to_be_visible()
            for field in ("acs_eligibility", "acs_selection"):
                expect(criteria.get_by_text(copy[field], exact=True)).to_be_visible()
            for other_code, other in COPY.items():
                if other_code != code:
                    expect(criteria.get_by_text(other["acs_selection"], exact=True)).to_have_count(0)
            page.screenshot(path=out / f"public-{code}.png", animations="disabled")
            criteria.screenshot(path=out / f"criteria-{code}.png", animations="disabled")
            verified[code] = {"job": fixture["job"], "path": path, "title": title_text(page),
                              "headings": criteria.get_by_role("heading").all_text_contents(),
                              "eligibility": criteria.get_by_text(copy["acs_eligibility"], exact=True).inner_text(),
                              "selection": criteria.get_by_text(copy["acs_selection"], exact=True).inner_text()}
        finally:
            context.close()
    if published:
        (out / "public-languages.json").write_text(json.dumps(verified, indent=2, ensure_ascii=False))


def title_text(page):
    return page.locator("h1").first.inner_text()
