import hashlib
import json

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from .hr_job import OFFICERS
from .shortlist_evidence import criteria, evidence_report


AUDIT = {"acs_review_status", "acs_review_hash", "acs_review_evidence", "acs_review_method",
         "acs_review_by", "acs_review_at", "acs_review_current"}


class RecruitmentStage(models.Model):
    _inherit = "hr.recruitment.stage"

    acs_require_shortlist = fields.Boolean("Require confirmed ACS shortlist",
        help="ACS portal applicants need a current HR shortlist decision before entering this stage.")


class Applicant(models.Model):
    _inherit = "hr.applicant"

    acs_review_status = fields.Selection([("open", "Awaiting review"), ("draft", "Under HR review"),
        ("held", "Held for review"), ("shortlisted", "Shortlist confirmed")], string="Shortlist decision",
        default="open", required=True, readonly=True, copy=False, groups=OFFICERS)
    acs_review_note = fields.Text("HR rationale", copy=False, groups=OFFICERS)
    acs_review_method = fields.Char("Evidence method", readonly=True, copy=False, groups=OFFICERS)
    acs_review_evidence = fields.Text("Evidence by criterion", readonly=True, copy=False, groups=OFFICERS)
    acs_review_hash = fields.Char(readonly=True, copy=False, groups=OFFICERS)
    acs_review_by = fields.Many2one("res.users", string="Decided by", readonly=True, copy=False, groups=OFFICERS)
    acs_review_at = fields.Datetime("Decision date", readonly=True, copy=False, groups=OFFICERS)
    acs_review_current = fields.Boolean("Current review", compute="_compute_review_current", store=True, groups=OFFICERS)

    def _review_job(self):
        return self.job_id.with_context(lang=self.acs_application_lang_id.code or "en_US")

    def _input_hash(self):
        job = self._review_job()
        values = [job.id, job.acs_request_state, str(job.acs_decided_at), job.acs_decided_by.id,
                  criteria(job), self.acs_eligibility_answer, self.acs_selection_answer,
                  self.acs_application_lang_id.id, self.acs_cv_id.id, self.acs_cv_id.checksum]
        return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()

    @api.depends("acs_review_hash", "job_id", "job_id.acs_request_state", "job_id.acs_decided_at",
                 "job_id.acs_decided_by", "job_id.acs_eligibility", "job_id.acs_selection",
                 "acs_cv_id", "acs_cv_id.checksum", "acs_application_lang_id", "acs_eligibility_answer", "acs_selection_answer")
    def _compute_review_current(self):
        for app in self:
            app.acs_review_current = bool(app.acs_review_hash and app.acs_review_hash == app._input_hash())

    @api.model_create_multi
    def create(self, vals_list):
        if any(AUDIT.intersection(vals) for vals in vals_list):
            raise AccessError(_("Use the shortlist review actions to record a decision."))
        ctx = {k:v for k,v in self.env.context.items() if not (k.startswith("default_") and k[8:] in AUDIT)}
        return super(Applicant, self.with_context(ctx)).create(vals_list).with_env(self.env)

    def _lock_review(self):
        self.check_access("write")
        if self:
            self.env.cr.execute("SELECT id FROM hr_applicant WHERE id IN %s ORDER BY id FOR UPDATE", (tuple(self.ids),))
            self.invalidate_recordset()

    def write(self, vals):
        if AUDIT.intersection(vals):
            raise AccessError(_("Use the shortlist review actions to record a decision."))
        if "acs_review_note" in vals:
            self._lock_review()
            if any(a.acs_review_status != "draft" for a in self):
                raise UserError(_("Open the review before editing the HR rationale."))
        return super().write(vals)

    @api.constrains("stage_id", "acs_application_lang_id")
    def _check_shortlist_stage(self):
        for app in self.sudo():
            if app.acs_application_lang_id and app.stage_id.acs_require_shortlist:
                if app.acs_review_status != "shortlisted" or app.acs_review_hash != app._input_hash():
                    raise UserError(_("HR must confirm a current shortlist decision before this applicant can enter the stage."))

    def _check_review(self):
        self.ensure_one()
        if not self.env.user.has_group(OFFICERS):
            raise AccessError(_("Only Recruitment officers can review the shortlist."))
        self._lock_review()
        if not self.active or not self.acs_application_lang_id or self.job_id.acs_request_state != "approved":
            raise UserError(_("Review an active portal application linked to an approved vacancy."))
        if self.acs_cv_id and (self.acs_cv_id.res_model != self._name or self.acs_cv_id.res_id != self.id):
            raise UserError(_("The submitted CV must belong to this applicant."))

    def _start_review(self, use_ai):
        self._check_review()
        if self.acs_review_status in ("shortlisted", "held") and self.acs_review_current:
            raise UserError(_("Reopen the recorded decision before starting another review."))
        rules = criteria(self._review_job())
        if not rules:
            raise UserError(_("Approve the vacancy criteria before starting the review."))
        if use_ai:
            method = self.job_id.company_id.sudo().acs_semantic_model
            evidence = evidence_report(self, rules)
        else:
            method = _("Manual review")
            evidence = "\n\n".join(f"{kind} — {line}" for kind, line in rules)
        current_hash = self._input_hash()
        note = self.acs_review_note if self.acs_review_hash == current_hash else False
        super().write({"acs_review_status": "draft", "acs_review_evidence": evidence, "acs_review_method": method,
                       "acs_review_hash": current_hash, "acs_review_by": False, "acs_review_at": False,
                       "acs_review_note": note})
        return True

    def action_acs_suggest(self):
        return self._start_review(True)

    def action_acs_manual(self):
        return self._start_review(False)

    def _decide_review(self, decision):
        self._check_review()
        if self.acs_review_status != "draft" or self.acs_review_hash != self._input_hash():
            raise UserError(_("Refresh the evidence before confirming a decision."))
        note = (self.acs_review_note or "").strip()
        if not note:
            raise UserError(_("Record the HR rationale for this decision."))
        when = fields.Datetime.now()
        super().write({"acs_review_status": decision, "acs_review_by": self.env.uid, "acs_review_at": when})
        label = _("Shortlist confirmed") if decision == "shortlisted" else _("Held for review")
        self._message_log(body=_("%(decision)s by %(officer)s. HR rationale: %(reason)s",
                                 decision=label, officer=self.env.user.name, reason=note))
        return True

    def action_acs_confirm_shortlist(self):
        return self._decide_review("shortlisted")

    def action_acs_hold(self):
        return self._decide_review("held")

    def action_acs_reopen_shortlist(self):
        self._check_review()
        if self.acs_review_status not in ("shortlisted", "held"):
            raise UserError(_("Only a recorded shortlist decision can be reopened."))
        self._message_log(body=_("Shortlist decision reopened by %s.", self.env.user.name))
        super().write({"acs_review_status": "draft", "acs_review_at": False, "acs_review_by": False})
        return True
