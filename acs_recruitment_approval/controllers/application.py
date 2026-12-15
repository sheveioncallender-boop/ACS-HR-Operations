import io
import json
import re
import zipfile
from pathlib import PurePath
from uuid import UUID, uuid4

from psycopg2.errors import UniqueViolation

from odoo import Command, http
from odoo.addons.website_hr_recruitment.controllers.main import WebsiteHrRecruitment
from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools import email_normalize


MAX_FILE_BYTES = 10_000_000
MAX_SUPPORTING_FILES = 5


def valid_document(raw, suffix, supporting):
    if suffix == ".pdf":
        return raw.startswith(b"%PDF-")
    if suffix == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                return {"[Content_Types].xml", "word/document.xml"}.issubset(archive.namelist())
        except zipfile.BadZipFile:
            return False
    if supporting and suffix in {".jpg", ".jpeg"}:
        return raw.startswith(b"\xff\xd8\xff")
    return supporting and suffix == ".png" and raw.startswith(b"\x89PNG\r\n\x1a\n")


class ACSApplication(WebsiteHrRecruitment):

    @http.route()
    def jobs_apply(self, job, **kwargs):
        if not job.can_access_from_current_website():
            return request.not_found()
        if job.sudo().acs_request_state != "approved":
            return super().jobs_apply(job, **kwargs)
        if not job.active or not job.is_published:
            return request.not_found()
        return request.render("acs_recruitment_approval.application_form", {
            "job": job, "submission_key": uuid4().hex, "form_lang": request.env.lang,
        })

    def _handle_website_form(self, model_name, **kwargs):
        if model_name != "hr.applicant" or not (kwargs.get("job_id") or kwargs.get("acs_submission_key")):
            return super()._handle_website_form(model_name, **kwargs)
        job_id = str(kwargs.get("job_id", ""))
        job = request.env["hr.job"].sudo().browse(int(job_id)).exists() if re.fullmatch(r"[0-9]{1,10}", job_id) else False
        if job:
            # A concurrent closure must finish before this submission can be accepted.
            job.env.cr.execute("SELECT id FROM hr_job WHERE id = %s FOR SHARE", (job.id,))
            job.invalidate_recordset(["active", "is_published", "website_id", "acs_request_state", "acs_support_required"])
        if not job or not job.active or not job.is_published or not job.can_access_from_current_website():
            raise UserError(request.env._("This vacancy is no longer accepting applications."))
        if job.acs_request_state != "approved":
            if kwargs.get("acs_submission_key"):
                raise UserError(request.env._("This vacancy is no longer accepting applications."))
            return super()._handle_website_form(model_name, **kwargs)
        language = request.website.language_ids.filtered(lambda item: item.code == kwargs.get("acs_lang"))
        if not language:
            raise UserError(request.env._("Reopen the vacancy and submit its application form."))
        job = job.with_context(lang=language.code)
        key = kwargs.get("acs_submission_key") or ""
        try:
            token = UUID(key)
            if token.version != 4 or token.hex != key:
                raise ValueError
        except (AttributeError, TypeError, ValueError):
            raise UserError(job.env._("Reopen the vacancy and submit its application form.")) from None
        applicants = job.env["hr.applicant"].with_context(mail_create_nosubscribe=True)
        if applicants.search_count([("acs_submission_key", "=", key)]):
            return json.dumps({"id": True})
        data = {}
        for field, limit in (("partner_name", 200), ("email_from", 254),
                             ("acs_eligibility_answer", 8000), ("acs_selection_answer", 8000)):
            value = (kwargs.get(field) or "").strip()
            if not value or len(value) > limit:
                raise UserError(job.env._("Enter your name, email address and both responses."))
            data[field] = value
        email = email_normalize(data["email_from"])
        if not email or any(char in data["email_from"] for char in "\r\n,;<>"):
            raise UserError(job.env._("Enter one valid email address."))
        files = self._acs_files(job, kwargs)
        data.update(job_id=job.id, email_from=email, acs_application_lang_id=language.id, acs_submission_key=key)
        try:
            with job.env.cr.savepoint():
                applicant = applicants.create(data)
        except UniqueViolation as exc:
            if exc.diag.constraint_name != "hr_applicant_unique_portal_submission":
                raise
            return json.dumps({"id": True})
        attachments = job.env["ir.attachment"].create([
            {"name": name, "raw": raw, "res_model": "hr.applicant", "res_id": applicant.id, "public": False}
            for name, raw in files
        ])
        cv = attachments[0]
        applicant.write({"acs_cv_id": cv.id, "message_main_attachment_id": cv.id,
                         "acs_support_ids": [Command.set(attachments[1:].ids)]})
        applicant._acs_queue_receipt()
        return json.dumps({"id": True})

    def _acs_files(self, job, values):
        uploads = {"acs_cv": [], "acs_support": []}
        for key, item in values.items():
            kind = key.split("[", 1)[0]
            if kind in uploads and getattr(item, "filename", ""):
                uploads[kind].append(item)
        if len(uploads["acs_cv"]) != 1:
            raise UserError(job.env._("Attach one CV in PDF or DOCX format."))
        if job.acs_support_required and not uploads["acs_support"]:
            raise UserError(job.env._("Attach the supporting document required for this vacancy."))
        if len(uploads["acs_support"]) > MAX_SUPPORTING_FILES:
            raise UserError(job.env._("Attach up to five supporting files."))
        files = []
        for kind, items in uploads.items():
            for item in items:
                name = PurePath(item.filename.replace("\\", "/")).name[:240]
                raw = item.read(MAX_FILE_BYTES + 1)
                if len(raw) > MAX_FILE_BYTES:
                    raise UserError(job.env._("Each file must be 10 MB or smaller."))
                if not valid_document(raw, PurePath(name).suffix.lower(), kind == "acs_support"):
                    raise UserError(job.env._("Check the file format and attach the document again."))
                files.append((name, raw))
        return files
