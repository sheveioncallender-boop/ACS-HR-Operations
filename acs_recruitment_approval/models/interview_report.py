from decimal import Decimal, ROUND_HALF_UP

from odoo import _, api, Command, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .shortlist_evidence import criteria


def selection_lines(job):
    return [label for kind, label in criteria(job) if kind == "Selection"]


class InterviewReport(models.Model):
    _name = "acs.interview.report"
    _description = "Consolidated interview report"
    _order = "id desc"
    _rec_name = "name"

    name = fields.Char("Report title", required=True)
    job_id = fields.Many2one("hr.job", string="Vacancy", required=True, ondelete="restrict", index=True)
    company_id = fields.Many2one(related="job_id.company_id", store=True, index=True)
    policy_ref = fields.Char("Scoring policy reference")
    tie_rule = fields.Selection([("competition", "Shared rank, skip the next place (1, 1, 3)"),
                                 ("dense", "Shared rank, consecutive places (1, 1, 2)")], string="Tied totals")
    missing_rule = fields.Selection([("exclude", "Rank completed candidates provisionally"),
                                     ("hold", "Hold all ranks until every candidate is complete")], string="Incomplete scores")
    state = fields.Selection([("draft", "Draft"), ("generated", "Generated")], default="draft", readonly=True, required=True)
    weight_ids = fields.One2many("acs.interview.weight", "report_id", string="Criterion weights", copy=False)
    candidate_ids = fields.One2many("acs.interview.entry", "report_id", string="Shortlisted candidates", copy=False)
    generated_at = fields.Datetime(readonly=True, copy=False)
    snapshot = fields.Json(readonly=True, copy=False)
    summary_html = fields.Html("Results", compute="_compute_summary", compute_sudo=False)

    @api.depends("snapshot")
    def _compute_summary(self):
        for report in self:
            report.summary_html = self.env["ir.qweb"]._render(
                "acs_recruitment_approval.interview_result_tables", {"data": report.snapshot}
            ) if report.snapshot else False

    @api.model_create_multi
    def create(self, vals_list):
        allowed = {"name", "job_id", "policy_ref", "tie_rule", "missing_rule"}
        # The standard form sends empty one-to-many fields when first saved.
        # Set all system-owned values on the server, including context defaults.
        records = super().create([
            dict({key: value for key, value in vals.items() if key in allowed},
                 state="draft", generated_at=False, snapshot=False, weight_ids=[], candidate_ids=[])
            for vals in vals_list
        ])
        for record in records:
            record._check_vacancy()
        return records

    def _check_vacancy(self):
        self.ensure_one()
        self.job_id.check_access("read")
        if self.job_id.company_id != self.env.company or self.job_id.acs_request_state != "approved":
            raise UserError(_("Select an approved vacancy in the current company."))

    def _lock_draft(self):
        self.ensure_one()
        self.check_access("write")
        self.env.cr.execute("SELECT id FROM acs_interview_report WHERE id=%s FOR UPDATE", (self.id,))
        self.invalidate_recordset()
        if self.state != "draft":
            raise UserError(_("This snapshot is locked. Create a new report to record later submissions."))

    def write(self, vals):
        allowed = {"name", "job_id", "policy_ref", "tie_rule", "missing_rule", "weight_ids", "candidate_ids"}
        if vals.keys() - allowed:
            raise AccessError(_("Report results are generated from submitted scorecards."))
        for report in self:
            report._lock_draft()
            if "job_id" in vals and vals["job_id"] != report.job_id.id and report.weight_ids:
                raise UserError(_("Create another report to change the vacancy after loading criteria."))
            for field in ("weight_ids", "candidate_ids"):
                own_ids = set(report[field].ids)
                if any(cmd[0] != Command.UPDATE or cmd[1] not in own_ids for cmd in vals.get(field, [])):
                    raise AccessError(_("Edit an existing row belonging to this report."))
        result = super().write(vals)
        if "job_id" in vals:
            for report in self:
                report._check_vacancy()
        return result

    @api.ondelete(at_uninstall=False)
    def _keep_generated_reports(self):
        for report in self:
            report._lock_draft()

    def _shortlist(self):
        return self.env["hr.applicant"].search([("job_id", "=", self.job_id.id),
            ("acs_review_status", "=", "shortlisted"), ("acs_review_current", "=", True)], order="id")

    def _meetings(self, applicant):
        # Only meeting identifiers and assignments are needed to detect missing or private cards.
        # Marks and comments are always read with the reporting officer's normal permissions.
        cards = self.env["acs.interview.scorecard"].sudo().search([
            ("event_id.applicant_id", "=", applicant.id), ("event_id.active", "=", True)
        ])
        return cards.event_id.sorted(lambda event: (event.start, event.id))

    def action_load(self):
        self._lock_draft()
        self._check_vacancy()
        labels = selection_lines(self.job_id.with_context(lang="en_US"))
        if not labels or len(set(labels)) != len(labels):
            raise UserError(_("Each approved selection criterion needs its own distinct line."))
        if self.weight_ids and self.weight_ids.mapped("criterion") != labels:
            raise UserError(_("The vacancy criteria changed. Start a new report for the revised criteria."))
        if not self.weight_ids:
            self.env["acs.interview.weight"].sudo().create([
                {"report_id": self.id, "sequence": n, "criterion": label} for n, label in enumerate(labels, 1)])
        applicants = self._shortlist()
        if not applicants:
            raise UserError(_("The vacancy has no current confirmed shortlist."))
        self.candidate_ids.filtered(lambda row: row.applicant_id not in applicants).sudo().unlink()
        existing = {row.applicant_id.id: row for row in self.candidate_ids}
        for app in applicants:
            meetings = self._meetings(app)
            row = existing.get(app.id)
            if not row:
                self.env["acs.interview.entry"].sudo().create({
                    "report_id": self.id, "applicant_id": app.id, "event_id": meetings.id if len(meetings) == 1 else False})
            elif row.event_id not in meetings:
                row.sudo().write({"event_id": meetings.id if len(meetings) == 1 else False})
        return True

    def _candidate_result(self, row, weights):
        app = row.applicant_id
        meetings = self._meetings(app)
        event = row.event_id
        result = {"applicant_id": app.id, "candidate": app.partner_name or app.display_name, "event_id": event.id or False,
                  "expected": 0, "submitted": 0, "status": "", "total": None, "rank": None, "details": []}
        if not event:
            if meetings:
                raise UserError(_("Select the interview to compare for %s.", result["candidate"]))
            result["status"] = _("Interview pending")
            return result
        if event not in meetings:
            raise UserError(_("Reload the shortlist and select an active interview for %s.", result["candidate"]))
        panel = self.env["acs.interview.scorecard"].sudo().search([("event_id", "=", event.id)]).user_id
        if self.env.user in panel:
            raise AccessError(_("An officer outside the selected panels must generate this report."))
        cards = self.env["acs.interview.scorecard"].search([("event_id", "=", event.id), ("state", "=", "submitted")],
                                                         order="user_id, id")
        result.update(expected=len(panel), submitted=len(cards))
        labels = selection_lines(app._review_job())
        if len(labels) != len(weights):
            raise UserError(_("The approved translated criteria for %s do not match the report criteria.", result["candidate"]))
        values = [[] for _ in weights]
        for card in cards:
            marks = card.mark_ids.sorted(lambda mark: (mark.sequence, mark.id))
            if marks.mapped("criterion") != labels or not card.max_points:
                raise UserError(_("The scorecard criteria for %s differ from the approved vacancy.", result["candidate"]))
            for i, mark in enumerate(marks):
                points = Decimal(mark.points)
                values[i].append(points / Decimal(card.max_points))
                result["details"].append({"panellist": card.user_id.display_name, "criterion": mark.criterion,
                    "weight": str(weights[i]), "score": mark.points, "maximum": card.max_points, "scorecard_id": card.id})
        if len(cards) != len(panel):
            result["status"] = _("Awaiting scorecards")
            return result
        total = sum(weight * sum(ratios) / len(cards) for weight, ratios in zip(weights, values))
        result["total"] = str(total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        result["status"] = _("Complete")
        return result

    def action_generate(self):
        self._lock_draft()
        self._check_vacancy()
        if not (self.policy_ref or "").strip() or not self.tie_rule or not self.missing_rule:
            raise UserError(_("Enter the policy reference and select the rules for ties and incomplete scores."))
        if not self.weight_ids or self.weight_ids.mapped("criterion") != selection_lines(self.job_id.with_context(lang="en_US")):
            raise UserError(_("Load the current vacancy criteria first."))
        weights = [Decimal(str(line.weight)) for line in self.weight_ids]
        if any(not w.is_finite() or w <= 0 for w in weights) or sum(weights) != 100:
            raise ValidationError(_("Enter a positive weight for every criterion. The weights must total 100%."))
        if not self.candidate_ids or set(self.candidate_ids.applicant_id.ids) != set(self._shortlist().ids):
            raise UserError(_("The shortlist has changed. Load it again before generating the report."))
        rows = [self._candidate_result(row, weights) for row in self.candidate_ids]
        completed = sorted((row for row in rows if row["total"] is not None), key=lambda row: -Decimal(row["total"]))
        pending = [row for row in rows if row["total"] is None]
        if not pending or self.missing_rule == "exclude":
            prior, rank = None, 0
            for place, row in enumerate(completed, 1):
                if row["total"] != prior:
                    rank = place if self.tie_rule == "competition" else rank + 1
                row["rank"], prior = rank, row["total"]
        data = {"rows": completed + pending, "complete": len(completed), "count": len(rows),
                "status": _("Complete") if not pending else (_("Provisional") if self.missing_rule == "exclude" else _("Ranks held")),
                "criteria": [{"label": line.criterion, "weight": str(weight)} for line, weight in zip(self.weight_ids, weights)]}
        super().write({"snapshot": data, "generated_at": fields.Datetime.now(), "state": "generated"})
        return True


class ReportWeight(models.Model):
    _name = "acs.interview.weight"
    _description = "Interview criterion weight"
    _order = "sequence, id"
    report_id = fields.Many2one("acs.interview.report", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(readonly=True)
    criterion = fields.Char(required=True, readonly=True)
    weight = fields.Float("Weight (%)", digits=(7, 2))
    _unique_position = models.Constraint("unique(report_id, sequence)", "Each report criterion has one weight.")

    def write(self, vals):
        if vals.keys() - {"weight"}:
            raise AccessError(_("Only the criterion weight can be edited."))
        for report in self.report_id:
            report._lock_draft()
        return super().write(vals)


class ReportEntry(models.Model):
    _name = "acs.interview.entry"
    _description = "Candidate interview selected for comparison"
    _order = "id"
    report_id = fields.Many2one("acs.interview.report", required=True, ondelete="cascade", index=True)
    applicant_id = fields.Many2one("hr.applicant", string="Candidate", required=True, readonly=True, ondelete="restrict")
    event_id = fields.Many2one("calendar.event", string="Interview", ondelete="restrict")
    _unique_app = models.Constraint("unique(report_id, applicant_id)", "Each candidate appears once per report.")

    def write(self, vals):
        if vals.keys() - {"event_id"}:
            raise AccessError(_("Only the selected interview can be edited."))
        for row in self:
            row.report_id._lock_draft()
            if vals.get("event_id") and vals["event_id"] not in row.report_id._meetings(row.applicant_id).ids:
                raise ValidationError(_("Select an active panel interview for this candidate."))
        return super().write(vals)
