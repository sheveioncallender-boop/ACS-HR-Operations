"""Retrieve reviewable source passages. Similarity describes wording, never eligibility."""
import io
import math
import re
import zipfile
from urllib.parse import urlsplit

import requests
from lxml import etree

from odoo import _
from odoo.exceptions import UserError
from odoo.tools.pdf import PdfReader


NEGATION = re.compile(r"\b(no|not|never|without|lack|lacks|pas|jamais|sans|aucun|aucune|nunca|sin|carezco)\b", re.I)


def criteria(job):
    return [(kind, line.strip().lstrip("•- ").strip()) for kind, value in
            (("Eligibility", job.acs_eligibility), ("Selection", job.acs_selection))
            for line in (value or "").splitlines() if line.strip().lstrip("•- ").strip()]


def cv_text(attachment):
    if not attachment:
        return "", _("No submitted CV. Review the application manually.")
    try:
        stream = io.BytesIO(attachment.raw)
        if attachment.name.lower().endswith(".pdf"):
            pages = PdfReader(stream).pages
            text = "\n".join((p.extract_text() or "") for p in (pages[i] for i in range(min(len(pages), 30))))
            partial = len(pages) > 30
        elif attachment.name.lower().endswith(".docx"):
            with zipfile.ZipFile(stream) as archive:
                if archive.getinfo("word/document.xml").file_size > 8_000_000:
                    return "", _("The text is too large to extract. Open the original CV.")
                root = etree.fromstring(archive.read("word/document.xml"), etree.XMLParser(resolve_entities=False, no_network=True))
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            text = "\n".join("".join(p.xpath(".//w:t/text()", namespaces=ns)) for p in root.xpath("//w:p", namespaces=ns))
            partial = False
        else:
            return "", _("Open the original CV. This format could not be read.")
        if not text.strip():
            return "", _("No readable CV text. Open the original file and check it manually.")
        return text, _("Only the first 30 pages were read. Check the rest of the CV.") if partial else ""
    except Exception:
        # Password-protected, malformed or unsupported applicant documents still need a human review.
        return "", _("CV text could not be extracted. Open the original file and check it manually.")


def passages(text):
    result = []
    for line in re.split(r"\n+|(?<=[.!?])\s+", text or ""):
        words = line.split()
        for i in range(0, len(words), 60):
            result.append(" ".join(words[i:i + 60]))
            if len(result) > 96:
                return result[:96], True
    return result, False


def embeddings(company, texts):
    company = company.sudo()
    if not company.acs_semantic_enabled:
        raise UserError(_("AI review is disabled for this company. Start a manual review or ask an administrator."))
    endpoint = (company.acs_semantic_url or "").strip()
    model = (company.acs_semantic_model or "").strip()
    url = urlsplit(endpoint)
    local = url.scheme == "http" and url.hostname in ("127.0.0.1", "::1", "localhost")
    if not model or not url.hostname or url.username or url.password or url.fragment or (url.scheme != "https" and not local):
        raise UserError(_("Set the approved embeddings model and HTTPS endpoint in Recruitment settings."))
    headers = {"Authorization": "Bearer " + company.acs_semantic_token} if company.acs_semantic_token else {}
    output = []
    try:
        for i in range(0, len(texts), 32):
            batch = texts[i:i + 32]
            res = requests.post(endpoint, json={"model": model, "input": batch}, headers=headers,
                                timeout=(4, 30), allow_redirects=False)
            if res.status_code != 200:
                raise ValueError("service status")
            rows = sorted(res.json()["data"], key=lambda row: row["index"])
            if [row["index"] for row in rows] != list(range(len(batch))):
                raise ValueError("incomplete response")
            for row in rows:
                vector = row["embedding"]
                if not isinstance(vector, list) or not vector or (output and len(vector) != len(output[0])):
                    raise ValueError("invalid dimensions")
                norm = math.sqrt(sum(v*v for v in vector))
                if not norm or not math.isfinite(norm):
                    raise ValueError("invalid vector")
                output.append([v/norm for v in vector])
    except (requests.RequestException, ValueError, KeyError, TypeError, OverflowError):
        raise UserError(_("The evidence service could not complete this review. Retry or start a manual review.")) from None
    return output


def evidence_report(app, rules):
    if not rules or len(rules) > 30:
        raise UserError(_("Review the approved criteria manually. AI evidence review supports 1 to 30 criterion lines."))
    cv, warning = cv_text(app.acs_cv_id)
    notes = [f"Submitted CV: {app.acs_cv_id.name}"] if app.acs_cv_id else []
    if warning:
        notes.append(warning)
    snippets = []
    for name, value in (("Eligibility response", app.acs_eligibility_answer),
                        ("Selection response", app.acs_selection_answer), ("CV", cv)):
        pieces, limited = passages(value)
        if limited:
            notes.append(_("%s was shortened for retrieval. Check the full source.", name))
        if not pieces and name != "CV":
            notes.append(_("Missing source: %s.", name))
        snippets.extend((name, item) for item in pieces)
    prompts = [line for _, line in rules] + [s for _, s in snippets]
    vectors = embeddings(app.job_id.company_id, prompts)
    sections = []
    for (kind, criterion), query in zip(rules, vectors):
        sections.append(f"{kind} — {criterion}")
        for sources in ({"Eligibility response", "Selection response"}, {"CV"}):
            candidates = [(sum(a*b for a,b in zip(query, vec)), label, passage)
                          for (label, passage), vec in zip(snippets, vectors[len(rules):]) if label in sources]
            source = "CV" if "CV" in sources else "Application responses"
            if not candidates:
                sections.append(f"{source} — no readable evidence available.")
                continue
            similarity, label, quote = max(candidates, key=lambda item: item[0])
            if similarity < 0.35:
                sections.append(f"{source} — no close passage surfaced. Check the original.")
            else:
                flag = "Possible supporting passage" if similarity >= 0.60 else "Uncertain match"
                if NEGATION.search(quote):
                    flag = "Uncertain wording — verify the statement"
                sections.append(f"{label} · {flag}\n“{quote}”")
        sections.append("")
    return "\n".join(notes + ([""] if notes else []) + sections).strip()
