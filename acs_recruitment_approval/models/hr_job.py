from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


OFFICERS = "hr_recruitment.group_hr_recruitment_user"
VACANCY_TEXT_FIELDS = ("name", "acs_eligibility", "acs_selection")
REQUIRED_LANGUAGES = {"en": "English", "fr": "French", "es": "Spanish"}
REVIEW_ACTIVITY = "acs_recruitment_approval.activity_review_vacancy"
AUDIT_DEFAULTS = {
    "acs_request_state": "draft", "acs_requested_by": False,
    "acs_reviewer_id": False, "acs_decided_by": False, "acs_decided_at": False,
}


class HrJob(models.Model):
    _inherit = "hr.job"

    # Online Jobs otherwise seeds each new vacancy with sample sales requirements.
    # A recruitment officer can still supply a real rich-text description.
    website_description = fields.Html(default=False)
    acs_eligibility = fields.Text("Eligibility criteria", translate=True, copy=False)
    acs_selection = fields.Text("Selection criteria", translate=True, copy=False)
    acs_support_required = fields.Boolean("Require a supporting document", copy=False)
    acs_reason = fields.Text("Reason to recruit", copy=False, groups=OFFICERS)
    acs_request_state = fields.Selection(
        [("draft", "Draft"), ("pending", "Awaiting approval"),
         ("returned", "Returned"), ("approved", "Approved")],
        string="Vacancy request", required=True, default="draft", copy=False,
        readonly=True, tracking=True, groups=OFFICERS,
    )
    acs_requested_by = fields.Many2one("res.users", string="Requested by", readonly=True, copy=False, groups=OFFICERS)
    acs_reviewer_id = fields.Many2one("res.users", string="Assigned approver", readonly=True, copy=False, groups=OFFICERS)
    acs_decided_by = fields.Many2one("res.users", string="Decision by", readonly=True, copy=False, groups=OFFICERS)
    acs_decided_at = fields.Datetime("Decision on", readonly=True, copy=False, groups=OFFICERS)

    @api.model_create_multi
    def create(self, vals_list):
        protected = set(AUDIT_DEFAULTS) | {"is_published", "website_published"}
        ctx = {key: value for key, value in self.env.context.items()
               if not (key.startswith("default_") and key[8:] in protected)}
        clean = []
        for vals in vals_list:
            if any(vals.get(key) not in (None, default) for key, default in AUDIT_DEFAULTS.items()):
                raise AccessError(_("Use the vacancy approval actions to record a decision."))
            if vals.get("is_published") or vals.get("website_published"):
                raise UserError(_("Approve the vacancy request before publishing the job."))
            clean.append({key: value for key, value in vals.items() if key not in protected})
        records = super(HrJob, self.with_context(ctx)).create(clean).with_env(self.env)
        if any(records.sudo().mapped("is_published")):
            raise UserError(_("Approve the vacancy request before publishing the job."))
        return records

    def _acs_lock_request(self):
        self.check_access("write")
        if self:
            self.env.cr.execute("SELECT id FROM hr_job WHERE id IN %s ORDER BY id FOR UPDATE", (tuple(self.ids),))
            self.invalidate_recordset(list(AUDIT_DEFAULTS) + ["acs_reason", "company_id", "is_published"])

    def write(self, vals):
        if AUDIT_DEFAULTS.keys() & vals.keys():
            raise AccessError(_("Use the vacancy approval actions to record a decision."))
        publishing = vals.get("is_published") or vals.get("website_published")
        scope_fields = {"acs_reason", "company_id", "department_id", "website_id", "acs_support_required", *VACANCY_TEXT_FIELDS}
        if publishing or scope_fields.intersection(vals):
            self._acs_lock_request()
            for job in self.sudo():
                if publishing and job.acs_request_state != "approved":
                    raise UserError(_("Approve the vacancy request before publishing the job."))
                if publishing:
                    job._acs_check_public_text()
                if job.acs_request_state in ("pending", "approved") or job.is_published:
                    for key in scope_fields.intersection(vals):
                        old = job[key].id if key in ("company_id", "department_id", "website_id") else job[key]
                        if old != vals[key]:
                            raise UserError(_("Reopen the vacancy request before changing its position, website, justification or public criteria."))
        if vals.get("active") is False:
            self._acs_lock_request()
            reviewed = self.sudo().filtered(lambda job: job.acs_request_state != "draft")
            if reviewed:
                reviewed.activity_unlink([REVIEW_ACTIVITY])
                super(HrJob, reviewed).write(dict(AUDIT_DEFAULTS))
            vals = dict(vals, is_published=False)
        return super().write(vals)

    def _acs_check_public_text(self):
        self.ensure_one()
        # An unrestricted job is served on each website by Online Jobs.
        job = self.sudo()
        sites = job.website_id or self.env["website"].sudo().search([])
        if not sites:
            raise UserError(_("Configure a recruitment website before publishing the vacancy."))
        locales = {}
        for site in sites:
            languages = {lang.code.split("_")[0] for lang in site.language_ids}
            missing = [label for code, label in REQUIRED_LANGUAGES.items() if code not in languages]
            if missing:
                raise UserError(_("Enable %(languages)s on %(site)s in Website settings.",
                                  languages=", ".join(missing), site=site.display_name))
            locales.update({lang.code: lang.name for lang in site.language_ids
                            if lang.code.split("_")[0] in REQUIRED_LANGUAGES})
        missing_text = []
        for key in VACANCY_TEXT_FIELDS:
            field = self._fields[key]
            stored = field._get_stored_translations(job) or {}
            for code, label in locales.items():
                if not (stored.get(code) or "").strip():
                    missing_text.append(_("%(field)s — %(language)s", field=field.string, language=label))
        if missing_text:
            raise UserError(_("Enter the following vacancy translations before publishing:\n%(items)s",
                              items="\n".join(missing_text)))

    def action_acs_check_public_text(self):
        self.ensure_one()
        self.check_access("read")
        if not self.env.user.has_group(OFFICERS):
            raise AccessError(_("A recruitment officer must check the vacancy text."))
        self._acs_check_public_text()
        return {"type": "ir.actions.client", "tag": "display_notification",
                "params": {"type": "success", "message": _("All three language versions have a title and both sets of criteria.")}}

    def _update_field_translations(self, field_name, translations, digest=None, source_lang=""):
        if field_name in VACANCY_TEXT_FIELDS:
            self._acs_lock_request()
            if any(job.is_published or job.acs_request_state in ("pending", "approved") for job in self.sudo()):
                raise UserError(_("Reopen the vacancy request before editing its translations."))
        return super()._update_field_translations(field_name, translations, digest=digest, source_lang=source_lang)

    def _acs_check_officer(self):
        self.ensure_one()
        if not self.env.user.has_group(OFFICERS):
            raise AccessError(_("A recruitment officer must handle this vacancy request."))
        self._acs_lock_request()

    def action_acs_submit(self):
        self._acs_check_officer()
        if self.acs_request_state not in ("draft", "returned") or not self.active:
            raise UserError(_("Submit an active draft or returned vacancy request."))
        if not (self.acs_reason or "").strip() or not self.company_id:
            raise UserError(_("Enter the reason to recruit and select a company before submitting."))
        reviewer = self.company_id.sudo().acs_vacancy_approver_id
        if not reviewer or not reviewer.active or self.company_id not in reviewer.company_ids or not reviewer.has_group(OFFICERS):
            raise UserError(_("Ask an administrator to set an active vacancy approver with Recruitment access for this company."))
        if reviewer.id == self.env.uid:
            raise UserError(_("A different recruitment officer must submit this request for your decision."))
        super().write({"acs_request_state": "pending", "acs_requested_by": self.env.uid,
                       "acs_reviewer_id": reviewer.id, "acs_decided_by": False, "acs_decided_at": False})
        self.activity_schedule(REVIEW_ACTIVITY, user_id=reviewer.id)
        return True

    def _acs_decide(self, state):
        self._acs_check_officer()
        if self.acs_request_state != "pending":
            raise UserError(_("This request is no longer awaiting approval."))
        if self.acs_reviewer_id != self.env.user or self.acs_requested_by == self.env.user:
            raise AccessError(_("Only the assigned vacancy approver can make this decision."))
        super().write({"acs_request_state": state, "acs_decided_by": self.env.uid,
                       "acs_decided_at": fields.Datetime.now()})
        feedback = _("Vacancy request approved.") if state == "approved" else _("Vacancy request returned for revision.")
        self.activity_feedback([REVIEW_ACTIVITY], user_id=self.env.uid, feedback=feedback)
        return True

    def action_acs_approve(self):
        return self._acs_decide("approved")

    def action_acs_return(self):
        return self._acs_decide("returned")

    def action_acs_reopen(self):
        self._acs_check_officer()
        if self.acs_request_state not in ("approved", "pending"):
            raise UserError(_("Only approved or pending requests can be reopened."))
        if self.is_published:
            raise UserError(_("Unpublish the job before reopening its request."))
        if self.env.user not in (self.acs_requested_by, self.acs_reviewer_id) and not self.env.user.has_group("hr_recruitment.group_hr_recruitment_manager"):
            raise AccessError(_("Only the requester, assigned approver or Recruitment administrator can reopen this request."))
        self.activity_unlink([REVIEW_ACTIVITY])
        super().write(dict(AUDIT_DEFAULTS))
        return True
