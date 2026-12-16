from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged("post_install", "-at_install")
class TestInterviewReport(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        officer = "hr_recruitment.group_hr_recruitment_user"
        cls.hr = new_test_user(cls.env, login="ranking_hr", groups=officer)
        cls.panel = new_test_user(cls.env, login="ranking_panel", groups=officer)
        cls.other = new_test_user(cls.env, login="ranking_other", groups=officer)
        cls.env.company.acs_vacancy_approver_id = cls.other
        cls.job = cls.env["hr.job"].with_user(cls.hr).create({
            "name":"QA Analyst", "company_id":cls.env.company.id, "acs_reason":"QA",
            "acs_eligibility":"Experience", "acs_selection":"Planning\nControls"})
        cls.job.action_acs_submit()
        cls.job.with_user(cls.other).action_acs_approve()

    def applicant(self, name):
        app = self.env["hr.applicant"].with_user(self.hr).create({
            "partner_name":name, "job_id":self.job.id, "acs_application_lang_id":self.env.ref("base.lang_en").id})
        app.action_acs_manual()
        app.acs_review_note = "Synthetic evidence checked."
        app.action_acs_confirm_shortlist()
        return app

    def meeting(self, app, scores=None, maximum=5):
        plan = self.env["acs.interview.schedule"].with_user(self.hr).create({
            "applicant_id":app.id, "max_points":maximum, "panel_ids":[Command.set(self.panel.ids)]})
        event_id = plan.action_schedule()["res_id"]
        card = self.env["acs.interview.scorecard"].with_user(self.panel).search([("event_id","=",event_id)])
        if scores is not None:
            for mark, score in zip(card.mark_ids, scores):
                mark.write({"points":str(score), "comment":"QA interview evidence"})
            card.action_submit()
        return self.env["calendar.event"].browse(event_id)

    def report(self, user=None, tie="competition", missing="exclude"):
        report = self.env["acs.interview.report"].with_user(user or self.hr).create({
            "name":"QA report", "job_id":self.job.id,"policy_ref":"QA example", "tie_rule":tie,"missing_rule":missing})
        report.action_load()
        for weight, value in zip(report.weight_ids, [60,40]):
            weight.weight = value
        return report

    def test_normalised_scores_ties_missing_and_snapshots(self):
        a,b,c,d = [self.applicant(name) for name in ["A","B","C","D"]]
        self.meeting(a,[4,4]); self.meeting(b,[8,8],maximum=10); self.meeting(c,[5,0])
        report = self.report()
        report.action_generate()
        rows = report.snapshot["rows"]
        self.assertEqual(sum(bool(row["event_id"]) for row in rows), 3,
                         [(card.id, card.event_id.id, card.event_id.applicant_id.id, card.event_id.active, card.state)
                          for card in self.env["acs.interview.scorecard"].sudo().search([])])
        self.assertEqual([(r["total"],r["rank"]) for r in rows],[("80.00",1),("80.00",1),("60.00",3),(None,None)], rows)
        self.assertEqual(rows[-1]["status"],"Interview pending")
        self.assertEqual(rows[1]["details"][0]["maximum"],10)
        with self.assertRaises(UserError):
            report.weight_ids[0].weight = 90
        held = self.report(missing="hold")
        held.action_generate()
        self.assertTrue(all(r["rank"] is None for r in held.snapshot["rows"]))
        self.meeting(d,[5,5])
        dense = self.report(tie="dense")
        dense.action_generate()
        self.assertEqual([r["rank"] for r in dense.snapshot["rows"]],[1,2,2,3])
        self.assertEqual(report.snapshot["status"],"Provisional")
        with self.assertRaises(UserError):
            report.unlink()
        draft = self.report()
        draft.unlink()
        self.assertFalse(draft.exists())

    def test_policy_and_shortlist_validation(self):
        self.applicant("A")
        report = self.report()
        report.policy_ref = False
        with self.assertRaises(UserError):
            report.action_generate()
        report.policy_ref = "QA"
        report.weight_ids[0].weight = 55
        with self.assertRaises(ValidationError):
            report.action_generate()
        report.weight_ids[0].weight = 60
        self.applicant("B")
        with self.assertRaises(UserError):
            report.action_generate()
        report.action_load()
        self.assertEqual(len(report.candidate_ids),2)
        self.assertEqual(report.weight_ids.mapped("weight"),[60,40])

    def test_round_selection_and_cancelled_interview(self):
        a,b = self.applicant("A"),self.applicant("B")
        first,second = self.meeting(a,[5,5]),self.meeting(a,[2,2])
        wrong = self.meeting(b,[1,1])
        report = self.report()
        row = report.candidate_ids.filtered(lambda r:r.applicant_id==a)
        with self.assertRaises(UserError):
            report.action_generate()
        with self.assertRaises(ValidationError):
            row.event_id = wrong
        row.event_id = second
        second.with_user(self.hr).action_acs_cancel_panel()
        with self.assertRaises(UserError):
            report.action_generate()
        report.action_load()
        self.assertEqual(row.event_id,first)
        report.action_generate()
        self.assertEqual(report.snapshot["rows"][0]["total"],"100.00")

    def test_owner_company_and_conflicted_officer(self):
        self.meeting(self.applicant("A"),[4,4])
        report = self.report()
        report.action_generate()
        with self.assertRaises(AccessError):
            report.with_user(self.other).read(["snapshot"])
        with self.assertRaises(AccessError):
            self.report(user=self.panel).action_generate()
        with self.assertRaises(AccessError):
            report.with_user(self.other).weight_ids.read(["weight"])
        second_company = self.env["res.company"].create({"name":"QA Reporting Company"})
        self.hr.company_ids = [Command.link(second_company.id)]
        other_context = report.with_context(allowed_company_ids=second_company.ids)
        with self.assertRaises(AccessError):
            other_context.read(["snapshot"])
