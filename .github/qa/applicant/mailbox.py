import json
import os
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8025"
OUT = Path("evidence")
rows = json.loads((OUT/"applications.json").read_text())
title = {
    "en_US": ("Application received for QA Operations Officer", "Recruitment has received your application and documents."),
    "fr_FR": ("Candidature reçue pour le poste de Chargé des opérations (test)", "Le service du recrutement a reçu votre candidature et vos documents."),
    "es_ES": ("Postulación recibida para Oficial de operaciones (prueba)", "El equipo de selección ha recibido su postulación y sus documentos."),
}
def api(url):
    with urlopen(BASE + url, timeout=20) as response:
        return json.load(response)

messages = api("/api/v1/messages")["messages"]
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ["CHROME_BIN"], args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 1200, "height": 640})
    for row in rows:
        lang = row["language"]
        matches = [m for m in messages if [x["Address"] for x in m["To"]] == [row["email"]]]
        assert len(matches) == 1, [(m["Subject"], m["To"]) for m in messages]
        message = api("/api/v1/message/" + matches[0]["ID"])
        subject, body = title[lang]
        assert message["Subject"] == subject and body in message["HTML"], (lang, message["Subject"], message["HTML"])
        assert not message.get("Attachments")
        row["email_subject"] = subject
        page.goto(BASE+"/view/"+matches[0]["ID"]+".html")
        assert body in page.locator("body").inner_text(), page.url
        page.locator("body").screenshot(path=OUT/f"email-{lang}.png")
    browser.close()
(OUT/"applications.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False))
print("Three local SMTP deliveries verified, one per application.")
