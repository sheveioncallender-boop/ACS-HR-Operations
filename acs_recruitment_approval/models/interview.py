from datetime import timedelta
from decimal import Decimal, InvalidOperation
import math

from odoo import _, api, Command, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .hr_job import OFFICERS
from .shortlist_evidence import criteria


class Applicant(models.Model):
    _inherit = "hr.applicant"

    def _check_panel_candidate(self):
        self._check_review()
        if self.acs_review_status != "shortlisted" or self.acs_review_hash != self._input_hash():
            raise UserError(_("Confirm a current HR shortlist decision before scheduling a panel interview."))

    def action_acs_plan_panel(self):
        self.ensure_one()
        self._check_panel_candidate()
        return {"name": _("Schedule panel interview"), "type": "ir.actions.act_window",
                "res_model": "acs.interview.schedule", "view_mode": "form", "target": "new",
                "context": {"default_applicant_id": self.id}}


class Schedule(models.TransientModel):
    _name = "acs.interview.schedule"
    _description = "Schedule a recruitment panel interview"

    applicant_id = fields.Many2one("hr.applicant", required=True, readonly=True)
    start = fields.Datetime("Starts at", required=True, default=lambda self: (fields.Datetime.now() + timedelta(days=1)).replace(minute=0, second=0))
    duration = fields.Float("Duration (hours)", required=True, default=1.0)
    location = fields.Char("Location or meeting link")
    panel_ids = fields.Many2many("res.users", string="Panellists", required=True, domain=[("share","=",False)])
    max_points = fields.Integer("Maximum points per criterion", required=True)
    event_id = fields.Many2one("calendar.event", readonly=True, copy=False)

    def action_schedule(self):
        self.ensure_one()
        self.check_access("write")
        if not self.env.user.has_group(OFFICERS):
            raise AccessError(_("A recruitment officer must schedule the interview."))
        self.env.cr.execute("SELECT id FROM acs_interview_schedule WHERE id=%s FOR UPDATE", (self.id,))
        self.invalidate_recordset()
        if self.event_id:
            return self.event_id.get_formview_action()
        app = self.applicant_id
        app._check_panel_candidate()
        members = self.panel_ids
        company = app.job_id.company_id
        if not members or any(user.share or not user.active or company not in user.company_ids for user in members):
            raise UserError(_("Choose active internal panellists with access to the vacancy company."))
        if self.max_points < 1 or not math.isfinite(self.duration) or self.duration <= 0:
            raise UserError(_("Enter a positive duration and a positive maximum score."))
        questions = [text for kind, text in criteria(app._review_job()) if kind == "Selection"]
        if not questions:
            raise UserError(_("Approve the vacancy’s selection criteria before scheduling."))
        # Native recruitment resolves the candidate contact. Only the selected panel,
        # candidate and organiser belong on this invitation.
        app.action_create_meeting()
        app.write({"interviewer_ids": [Command.link(user.id) for user in members - app.interviewer_ids]})
        context = {k:v for k,v in self.env.context.items() if k in ("lang", "tz", "allowed_company_ids")}
        event = self.env["calendar.event"].with_context(context).create({
            "name": _("Panel interview — %s", app.partner_name or app.display_name),
            "applicant_id": app.id, "res_model_id": self.env["ir.model"]._get_id("hr.applicant"), "res_id": app.id,
            "user_id": self.env.uid, "start": self.start, "stop": self.start + timedelta(hours=self.duration),
            "location": self.location, "privacy": "private",
            "partner_ids": [Command.set((members.partner_id | self.env.user.partner_id | app.partner_id).ids)],
        })
        self.env["acs.interview.scorecard"].sudo().with_context(context).create([{
            "event_id": event.id, "user_id": user.id, "max_points": self.max_points,
            "mark_ids": [Command.create({"sequence": n, "criterion": text}) for n,text in enumerate(questions, 1)],
        } for user in members])
        self.event_id = event
        return event.get_formview_action()


class PanelEvent(models.Model):
    _inherit = "calendar.event"

    acs_card_ids = fields.One2many("acs.interview.scorecard", "event_id", groups=OFFICERS, copy=False)
    acs_panel_ids = fields.Many2many("res.users", compute="_compute_panel", store=True, compute_sudo=True, copy=False)
    acs_panel_progress = fields.Char("Panel submissions", compute="_compute_panel", store=True, compute_sudo=True, groups=OFFICERS)

    @api.depends("acs_card_ids.user_id", "acs_card_ids.state")
    def _compute_panel(self):
        for event in self:
            cards = event.acs_card_ids
            event.acs_panel_ids = cards.user_id
            event.acs_panel_progress = _("%(done)s of %(total)s submitted", done=len(cards.filtered(lambda c: c.state == "submitted")), total=len(cards)) if cards else False

    def action_acs_panel_submissions(self):
        self.ensure_one()
        self.check_access("read")
        if not self.env.user.has_group(OFFICERS):
            raise AccessError(_("Only recruitment officers can open the panel submission list."))
        action = self.env["ir.actions.act_window"]._for_xml_id("acs_recruitment_approval.panel_cards_action")
        action.update(name=_("Submitted scorecards"), display_name=_("Submitted scorecards"), domain=[("event_id","=",self.id),("state","=","submitted")])
        return action

    def write(self, vals):
        if {"acs_card_ids","acs_panel_ids","acs_panel_progress"} & vals.keys():
            raise AccessError(_("The panel is set when the interview is scheduled."))
        panel = self.filtered(lambda e: e.sudo().acs_panel_ids)
        if panel:
            if {"applicant_id","res_model_id","res_id","recurrency","recurrence_id"} & vals.keys():
                for event in panel:
                    for field in {"applicant_id","res_model_id","res_id","recurrency","recurrence_id"} & vals.keys():
                        old = event[field].id if self._fields[field].type == "many2one" else event[field]
                        if vals[field] != old:
                            raise UserError(_("Keep this interview linked to its original application and round."))
            if {"active","start","stop","duration","partner_ids","user_id","privacy"} & vals.keys() and not self.env.user.has_group(OFFICERS):
                raise AccessError(_("A recruitment officer must change the panel schedule or attendees."))
        result = super().write(vals)
        if panel and {"partner_ids","privacy"} & vals.keys():
            for event in panel.sudo():
                if event.privacy != "private" or event.acs_panel_ids.partner_id - event.partner_ids:
                    raise UserError(_("Keep the meeting private and retain the assigned panel as attendees."))
        return result

    @api.ondelete(at_uninstall=False)
    def _keep_panel_assessments(self):
        if any(self.sudo().mapped("acs_panel_ids")):
            raise UserError(_("Archive the panel meeting to retain its assessments."))

    def action_acs_cancel_panel(self):
        self.ensure_one()
        self.check_access("write")
        if not self.acs_panel_ids or not self.env.user.has_group(OFFICERS):
            raise AccessError(_("A recruitment officer must cancel the panel interview."))
        self.active = False
        return {"type": "ir.actions.act_window_close"}


class Scorecard(models.Model):
    _name = "acs.interview.scorecard"
    _description = "Private interview scorecard"
    _order = "start desc, id"
    _rec_name = "applicant_id"

    event_id = fields.Many2one("calendar.event", string="Interview", required=True, readonly=True, ondelete="cascade", index=True)
    applicant_id = fields.Many2one(related="event_id.applicant_id", string="Applicant", store=True, index=True)
    company_id = fields.Many2one(related="applicant_id.job_id.company_id", store=True, index=True)
    start = fields.Datetime(related="event_id.start", string="Interview time", store=True)
    meeting_active = fields.Boolean(related="event_id.active")
    user_id = fields.Many2one("res.users", string="Panellist", required=True, readonly=True, index=True)
    max_points = fields.Integer("Maximum points per criterion", required=True, readonly=True)
    state = fields.Selection([("draft","Draft"),("submitted","Submitted")], default="draft", required=True, readonly=True)
    submitted_at = fields.Datetime("Submitted at", readonly=True)
    mark_ids = fields.One2many("acs.interview.mark", "card_id", string="Interview criteria", copy=False)
    _one_card = models.Constraint("UNIQUE(event_id,user_id)", "Each panellist has one scorecard per interview.")

    def _lock_drafts(self):
        self.check_access("write")
        if not self:
            return
        self.env.cr.execute("SELECT id FROM calendar_event WHERE id IN %s ORDER BY id FOR SHARE", (tuple(self.event_id.ids),))
        self.env.cr.execute("SELECT id FROM acs_interview_scorecard WHERE id IN %s ORDER BY id FOR UPDATE", (tuple(self.ids),))
        self.event_id.invalidate_recordset(["active"])
        self.invalidate_recordset()
        if any(c.user_id != self.env.user for c in self):
            raise AccessError(_("You can edit only your own scorecard."))
        if any(c.state != "draft" or not c.event_id.active for c in self):
            raise UserError(_("Only a draft scorecard for an active interview can be changed."))

    def write(self, vals):
        if vals.keys() - {"mark_ids"} or any(cmd[0] != Command.UPDATE for cmd in vals.get("mark_ids", [])):
            raise AccessError(_("Only the existing criterion scores and comments can be edited."))
        self._lock_drafts()
        updated = {cmd[1] for cmd in vals.get("mark_ids", [])}
        if any(updated - set(card.mark_ids.ids) for card in self):
            raise AccessError(_("Each criterion must belong to the scorecard being edited."))
        return super().write(vals)

    def action_submit(self):
        self.ensure_one()
        self._lock_drafts()
        if not self.mark_ids or any(not m.points or not (m.comment or "").strip() for m in self.mark_ids):
            raise UserError(_("Enter a score and a comment for every criterion before submitting."))
        super().write({"state":"submitted", "submitted_at":fields.Datetime.now()})
        return True


class InterviewMark(models.Model):
    _name = "acs.interview.mark"
    _description = "Private interview criterion assessment"
    _order = "sequence, id"
    _rec_name = "criterion"

    card_id = fields.Many2one("acs.interview.scorecard", required=True, readonly=True, ondelete="cascade", index=True)
    sequence = fields.Integer(readonly=True)
    criterion = fields.Text(required=True, readonly=True)
    points = fields.Char("Score")
    comment = fields.Text("Comments")

    def write(self, vals):
        self.check_access("write")
        if vals.keys() - {"points","comment"}:
            raise AccessError(_("The criterion and its owner are fixed for this interview."))
        self.card_id._lock_drafts()
        if vals.get("points"):
            try:
                score = Decimal(str(vals["points"]).strip().replace(",", "."))
            except InvalidOperation:
                raise ValidationError(_("Enter a number for the score.")) from None
            if not score.is_finite() or any(not 0 <= score <= m.card_id.max_points for m in self):
                raise ValidationError(_("Enter a score between zero and the interview maximum."))
            vals = dict(vals, points=str(score))
        return super().write(vals)
