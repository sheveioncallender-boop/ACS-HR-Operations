from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged("post_install", "-at_install")
class TestPanelInterview(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        officer = "hr_recruitment.group_hr_recruitment_user"
        cls.hr = new_test_user(cls.env, login="panel_organiser", groups=officer)
        cls.approver = new_test_user(cls.env, login="panel_approver", groups=officer)
        cls.a = new_test_user(cls.env, login="panel_one", groups="hr_recruitment.group_hr_recruitment_interviewer")
        cls.b = new_test_user(cls.env, login="panel_two", groups=officer)
        cls.other = new_test_user(cls.env, login="panel_unassigned", groups="hr_recruitment.group_hr_recruitment_interviewer")
        cls.env.company.acs_vacancy_approver_id = cls.approver
        cls.job = cls.env["hr.job"].with_user(cls.hr).create({"name":"QA stores", "company_id":cls.env.company.id,
            "acs_reason":"QA staffing", "acs_eligibility":"Operations experience", "acs_selection":"Count planning\nVariance investigation"})
        cls.job.action_acs_submit()
        cls.job.with_user(cls.approver).action_acs_approve()
        cls.app = cls.env["hr.applicant"].with_user(cls.hr).create({"partner_name":"QA Candidate", "job_id":cls.job.id,
            "acs_application_lang_id":cls.env.ref("base.lang_en").id})
        cls.app.action_acs_manual()
        cls.app.acs_review_note = "QA evidence verified."
        cls.app.action_acs_confirm_shortlist()

    def schedule(self):
        wizard = self.env["acs.interview.schedule"].with_user(self.hr).create({"applicant_id":self.app.id,
            "panel_ids":[Command.set([self.a.id,self.b.id])], "max_points":5, "location":"QA Room"})
        action = wizard.action_schedule()
        event = self.env["calendar.event"].browse(action["res_id"])
        cards = self.env["acs.interview.scorecard"].sudo().search([("event_id","=",event.id)],order="user_id")
        return wizard, event, cards

    def test_scheduling_calendar_and_retry(self):
        self.env["ir.attachment"].create({"name":"QA-private-CV.pdf","raw":b"%PDF-1.4 sample QA bytes",
                                          "res_model":"hr.applicant","res_id":self.app.id})
        wizard,event,cards=self.schedule()
        self.assertEqual(event.applicant_id, self.app)
        self.assertEqual(len(cards),2)
        self.assertEqual(event.privacy,"private")
        self.assertEqual(set(event.partner_ids.ids),set((self.a.partner_id|self.b.partner_id|self.hr.partner_id|self.app.partner_id).ids))
        self.assertFalse(self.env["ir.attachment"].search_count([("res_model","=","calendar.event"),("res_id","=",event.id),
                                                               ("name","=","QA-private-CV.pdf")]))
        self.assertEqual(wizard.action_schedule()["res_id"],event.id)
        self.assertEqual(cards[0].mark_ids.mapped("criterion"),["Count planning","Variance investigation"])
        self.assertEqual(cards.mapped("max_points"),[5,5])
        new_time=event.start+timedelta(days=1)
        event.with_user(self.hr).write({"start":new_time,"stop":new_time+timedelta(hours=1)})
        self.assertEqual(cards.mapped("start"),[new_time,new_time])

    def test_current_shortlist_required(self):
        self.app.action_acs_reopen_shortlist()
        self.app.action_acs_hold()
        with self.assertRaises(UserError):
            self.schedule()
        with self.assertRaises(UserError):
            self.app.action_acs_plan_panel()

    def test_ownership_and_hr_visibility(self):
        _,event,cards=self.schedule()
        first,second=cards
        model=self.env["acs.interview.scorecard"]
        self.assertEqual(model.with_user(self.a).search([("event_id","=",event.id)]).ids,[first.id])
        for user in [self.a,self.b,self.other]:
            peer = second if user==self.a else first
            with self.assertRaises(AccessError):
                peer.with_user(user).read(["state"])
            with self.assertRaises(AccessError):
                peer.mark_ids[0].with_user(user).write({"comment":"Not my assessment"})
        self.assertFalse(model.with_user(self.hr).search([("event_id","=",event.id)]))
        first.with_user(self.a).mark_ids.write({"points":"0","comment":"Skill not demonstrated in the example."})
        first.with_user(self.a).action_submit()
        self.assertEqual(model.with_user(self.hr).search([("event_id","=",event.id)]).ids,[first.id])
        self.assertFalse(model.with_user(self.b).search([("id","=",first.id)]))
        with self.assertRaises(AccessError):
            first.mark_ids.with_user(self.hr).write({"points":"5"})
        self.assertIn("1 of 2",event.acs_panel_progress)

    def test_submission_validation_and_lock(self):
        _,_,cards=self.schedule()
        card=cards[0].with_user(self.a)
        with self.assertRaises(UserError):
            card.action_submit()
        line=card.mark_ids[0]
        for invalid in ["-1","6","nan","invalid"]:
            with self.assertRaises(ValidationError):
                line.write({"points":invalid})
        card.mark_ids.write({"points":"3,5","comment":"Evidence given."})
        self.assertEqual(line.points,"3.5")
        card.action_submit()
        self.assertTrue(card.submitted_at)
        with self.assertRaises(UserError):
            line.write({"points":"2"})
        with self.assertRaises(AccessError):
            card.write({"state":"draft"})

    def test_cancel_preserves_drafts(self):
        _,event,cards=self.schedule()
        card=cards[0].with_user(self.a)
        card.mark_ids[0].write({"points":"1","comment":"Initial notes."})
        event.with_user(self.hr).action_acs_cancel_panel()
        with self.assertRaises(UserError):
            card.action_submit()
        self.assertEqual(card.mark_ids[0].points,"1")
        with self.assertRaises(UserError):
            event.unlink()

    def test_unrelated_calendar_event(self):
        moment=fields.Datetime.now()
        event=self.env["calendar.event"].with_user(self.hr).create({"name":"Ordinary meeting", "start":moment,
                                                                   "stop":moment+timedelta(hours=1)})
        event.name="Updated meeting"
        self.assertFalse(event.acs_panel_ids)
        event.unlink()

    def test_panel_selection_and_empty_comment(self):
        model = self.env["acs.interview.schedule"].with_user(self.hr)
        with self.assertRaises(UserError), self.env.cr.savepoint():
            model.create({"applicant_id":self.app.id, "max_points":5}).action_schedule()
        wizard = model.create({"applicant_id":self.app.id, "panel_ids":[Command.set(self.a.ids)], "max_points":0})
        with self.assertRaises(UserError):
            wizard.action_schedule()
        _,_,cards=self.schedule()
        card=cards[0].with_user(self.a)
        card.mark_ids.write({"points":"0","comment":"  "})
        with self.assertRaises(UserError):
            card.action_submit()

    def test_outside_company_member_excluded(self):
        other_company=self.env["res.company"].create({"name":"QA Panel Other Company"})
        outside = new_test_user(self.env,login="qa_panel_outside",groups="base.group_user",
                                company_id=other_company.id,company_ids=[Command.set(other_company.ids)])
        wizard=self.env["acs.interview.schedule"].with_user(self.hr).create({
            "applicant_id":self.app.id,"panel_ids":[Command.set(outside.ids)],"max_points":5})
        with self.assertRaises(UserError):
            wizard.action_schedule()

    def test_my_work_opens_each_roles_records(self):
        _, _, cards = self.schedule()
        queue = self.env.ref("acs_recruitment_approval.queue_my_panel")
        shortlist = self.env.ref("acs_recruitment_approval.queue_confirmed_shortlist")
        for user in (self.a, self.b, self.other):
            own = queue.with_user(user)
            action = own.action_open_records()
            records = self.env[action["res_model"]].with_user(user).search(action["domain"])
            self.assertEqual(own.record_count, len(records))
            self.assertEqual(records, cards.filtered(lambda card: card.user_id == user))
        with self.assertRaises(AccessError):
            shortlist.with_user(self.a).action_open_records()
        action = shortlist.with_user(self.hr).action_open_records()
        self.assertIn(self.app, self.env[action["res_model"]].with_user(self.hr).search(action["domain"]))
