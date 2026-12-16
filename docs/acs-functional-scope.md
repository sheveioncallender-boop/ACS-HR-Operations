# ACS custom Odoo module – functional scope and acceptance

This is the development checklist for the ACS HR & Operations module. Each row identifies a function the team must deliver, a scenario that demonstrates it, and the evidence available for Odoo 19. Use the row IDs in implementation changes, test results and the illustrated manuals. HR and the relevant operational owner can use the same scenarios for acceptance on Odoo.sh staging.

**Reading the status.** **QA verified** means the scenario passed with sample data on an isolated database. **Partial** identifies the tested portion and the outstanding work. **Open** means the complete scenario still needs implementation or configuration and verification. All rows still require acceptance against the client's approved rules. When recording a pass, link the test or walkthrough, Git revision, Odoo build and result. Keep personnel documents and candidate data in the client's approved storage.

## ACS home and navigation

Start each staff acceptance scenario in **ACS HR & Operations** as the intended user. **My work** opens assignments and approvals. The area menus provide access to permitted records, completed work, reports and settings. Check that someone with unrelated duties sees no confidential records or actions. Use the same underlying Odoo record throughout each handoff and verify the updated status when returning to ACS. Each row below describes the intended coverage. The numbered acceptance checks record what has passed.

| Area on the ACS main list | Work accessible to the appropriate staff roles | Acceptance checks |
| --- | --- | --- |
| HR and employee administration | Personnel records and protected documents, self-service updates, leave requests and balances, approvals, contract and probation reminders, surveys and appraisals | HR-01–HR-06 |
| Recruitment | Vacancy approval and publication, applications and CVs, shortlist evidence, interviews, scoring and ranking, sign-off, offers, contracts, Legal review and acceptance | REC-01–REC-07 |
| Operations Helpdesk | Submit a request, work assigned tickets, handle confidential cases and report on open, overdue and resolved work. Start with HR and support additional teams. | HD-01–HD-02 |
| Onboarding | Confirm an appointment, open the employee’s checklist, complete assigned tasks, follow up overdue items and review retained documents and acknowledgements | ONB-01–ONB-03 |
| Travel and per diem | Request travel with supporting documents, act on each approval, review allowances, maintain effective-dated DSA rates and process amendments | TRV-01–TRV-02, DSA-01–DSA-03 |
| Inventory | Receive and issue supplies, adjust stock, authorise controlled items, review quantities and movement history, and follow up low stock | INV-01–INV-03 |

## Employee administration and staff self-service

| ID | Custom function and acceptance check | Current evidence |
| --- | --- | --- |
| HR-01 | Configure ACS employee fields and their visibility. HR can record the approved fields, restrict personnel documents and downloads to authorised roles, and confirm that an unrelated employee cannot open them. | Partial. Sample properties and file access denials passed Enterprise QA. The final field list and role matrix remain open. [HR evidence](#evidence) |
| HR-02 | Staff can update permitted personal details. Route changes requiring supporting proof to HR for verification. Test an immediate update and one requiring review, including the effect of approval or return on the employee record. | Partial. A personal contact update reached the linked employee in QA. The proof and review route remains open. |
| HR-03 | Remind HR of contract expirations and probation reviews. Test the agreed notice dates, recipient, due dates and handling of a changed end date or owner. Check that rerunning the reminder does not create duplicates. | Partial. Contract alerts, probation reminders and dashboard cards were tested. Confirm ACS notice periods and responsible officers. [HR evidence](#evidence) |
| HR-04 | Configure leave types, entitlements, opening balances, accruals and approval routes. Reconcile a sample employee's opening, earned, requested, approved and remaining days against ACS policy. | Partial. A five-day allocation and two approval steps passed. Policy-specific accruals, balances and routes remain open. |
| HR-05 | An employee applies for one day. From five allocated days, the request shows one planned and four available after submission and first approval. Final approval shows one approved, zero planned and four available. Withdrawing an eligible request returns availability to five. Check status and both approvers at each step. | QA verified for the sample leave type. Cancellation was exercised both before and after final approval. [Leave walkthrough](#evidence) |
| HR-06 | Send an employee survey, collect responses and report completion. Schedule probationary and periodic appraisals with the approved templates. A supervisor submits feedback, the employee acknowledges the completed review, and HR can report outstanding and completed reviews and who acknowledged each. | Partial. A survey submission, review completion and employee-only receipt passed. Verify both schedules, HR reports and templates against ACS policy. [HR evidence](#evidence) |

## Recruitment

| ID | Custom function and acceptance check | Current evidence |
| --- | --- | --- |
| REC-01 | Route a request for approval to recruit. An approved vacancy can be published in English, French and Spanish with the corresponding eligibility and selection criteria. Check all three public versions and confirm an unapproved vacancy cannot be published through this route. | Verified on the isolated Odoo 19 database. A recruiter entered all three versions and the designated approver approved the vacancy. Signed-out visitors opened each version with its corresponding criteria. Unpublishing removed the vacancy from all three listings. ACS wording and staging sign-off remain pending. [Vacancy language walkthrough](#evidence) |
| REC-02 | A customised applicant portal collects structured answers, a CV and the required supporting files. Apply to a specific vacancy in each language, submit and receive an automatic acknowledgement in that language. Check the correct vacancy, answers, CV and submission on the HR record. | Verified on isolated Odoo 19. Three signed-out applicants submitted structured answers, a CV and supporting evidence. A recruiter opened each record and both files. The local test inbox received one acknowledgement per applicant in the submission language. Staging mail delivery and ACS acceptance remain pending. [Applicant walkthrough](#evidence) |
| REC-03 | On ACS authorisation, AI assists HR by comparing answers and CVs with the approved shortlisting criteria. Each suggested match identifies the criterion and source evidence. Missing or uncertain evidence is flagged. HR can confirm or revise the recommendation and record its decision before the shortlist advances. | Verified with synthetic applications and a local multilingual model on isolated Odoo 19. Related or uncertain passages cite the source. HR confirmed or held each application with a rationale. The confirmed filter and designated stage used the HR decision. ACS service authorisation, production criteria and staging acceptance remain open. [Shortlist walkthrough](#evidence) |
| REC-04 | Schedule interviews and assign panellists. Each panellist records individual scores and comments in a private interview form. Check panel access and verify that one panellist cannot change another person's assessment. | QA verified on isolated Odoo 19. HR scheduled from the ACS shortlist, and two panellists submitted private scores and comments from ACS My work. The candidate’s invitation was checked in the isolated mailbox. ACS scoring policy and Odoo.sh acceptance remain open. [Interview walkthrough](#evidence) |
| REC-05 | Apply the approved scoring, weighting and ranking rules. Reconcile a consolidated report showing each candidate's criterion scores, overall result and ranking against a worked example, including a tie and a missing score under the agreed rules. | Open. |
| REC-06 | Route the report for panel sign-off followed by designated-authority approval. An early attempt to issue an offer is blocked. Record the signatories and decisions and show HR any outstanding sign-off. | Open. |
| REC-07 | After approval, generate the offer letter and employment contract from approved templates. Route to Legal and for electronic signatures where required. Record acceptance or decline. HR can confirm an accepted appointment using the approved details and start ONB-01. | Open. Test a signed acceptance, a decline and a case requiring Legal review. |

## Operations Helpdesk

| ID | Custom function and acceptance check | Current evidence |
| --- | --- | --- |
| HD-01 | Launch HR requests and issues first. Submit one request by form and another by email, assign the appropriate officer by team and category, then track each ticket to resolution. Demonstrate how Administration, Finance, IT or another team can be added using the same service. | Open. The initial live scope is HR. |
| HD-02 | Restrict confidential tickets and attachments. Check visibility for the requester, assigned HR officer and an unrelated officer, including notifications and reports. Report open, overdue and resolved tickets and reconcile the counts against sample cases. | Open. |

## Appointment and onboarding

| ID | Custom function and acceptance check | Current evidence |
| --- | --- | --- |
| ONB-01 | HR confirms an accepted appointment. Use the approved recruitment details to create the employee and launch one checklist selected by role, contract and start date. Test different roles and contracts, a declined offer and a repeated confirmation. | Open. Sample onboarding tests began with an existing employee. |
| ONB-02 | Assign named owners across HR, IT, Administration and the supervisor. Include document collection and verification, insurance arrangements, policy acknowledgements, orientation, email, system access, equipment and workspace. Verify each owner sees and can complete their assignments. | Partial. HR, IT, supervisor and new-hire tasks were exercised. Administration, the complete task catalogue and role-specific plans remain open. [Onboarding walkthrough](#evidence) |
| ONB-03 | Set task due dates before, on and after the start date. Remind the correct owner when tasks are approaching or overdue. HR can see what is outstanding and completed. Retain the completed checklist and acknowledgements on the employee record for later review. | Partial. Relative dates and activity completion were verified on a sample plan. Test automated reminders, HR reporting and retention of the full checklist and signed acknowledgements. |

## Travel authorisation and daily subsistence allowance

| ID | Custom function and acceptance check | Current evidence |
| --- | --- | --- |
| TRV-01 | Record traveller, dates, destination, mandatory ACS fields and supporting documents. Incomplete requests remain in draft. Submit a complete request through initial approval, Finance verification, COO budget approval and final approval by the designated authority, in that order. | Open. |
| TRV-02 | Notify the next officer and the requester of the outcome. Record the decision, officer, date and comments. Test a returned or refused request and confirm an unauthorised user cannot advance or bypass a stage. | Open. |
| DSA-01 | Authorised ACS staff maintain or import approved DSA rates by destination, traveller category, currency and effective dates. Test a rate change across an effective-date boundary, an overlapping or missing rate and an unauthorised edit. Retain earlier rate versions and flag exceptions for Finance. | Open. ACS supplies the schedule and identifies its rate maintainers. |
| DSA-02 | Calculate each travelling official's allowance using eligible days, the applicable rate and approved rules for partial days, meals and currency conversion. Compare the amount and calculation breakdown with a Finance-approved worked example. | Open. Applicable cases and exceptions depend on ACS policy. |
| DSA-03 | Changing draft dates or destinations recalculates the estimate. For approved travel, record an amendment with the reason, original allowance, revised allowance and difference. Reapprove the amendment and verify that the original amount and decision history remain available. | Open. Test both a date change and a destination change. |

## Inventory and controlled stock

| ID | Custom function and acceptance check | Current evidence |
| --- | --- | --- |
| INV-01 | Track consumables including toner and stationery, and controlled items such as alcohol. Record receipts, issues and reasoned adjustments. Reconcile on-hand quantity by item and location to the movement history. | Open. The current stores card opens assigned ready transfers. |
| INV-02 | Restrict who may issue or adjust controlled stock. A permitted user records the item, quantity, recipient, issuing officer and applicable authorising officer. Verify that an unauthorised issue or adjustment cannot change stock and that the approved movement retains those details. | Open. |
| INV-03 | Set low-stock thresholds by item and location. A receipt above threshold, an issue down to threshold, and replenishment followed by another issue should notify the responsible stores officer on each new shortage without repeatedly notifying for the same shortage. | Open. |

## Shared module, deployment and handover

| ID | Deliverable and acceptance check | Current evidence |
| --- | --- | --- |
| MOD-01 | Give each role a native My Work dashboard. Compare leave, recruitment and stores counts and the records each card opens with the same user's access rights and company selection in Odoo. | QA verified for the foundation cards. [Module tests](#evidence) |
| MOD-02 | Start every staff workflow on the original checklist from ACS HR & Operations. Include HR administration and self-service, recruitment, HR Helpdesk, onboarding, travel and DSA, and inventory. From the main ACS menu or My work, each authorised role must be able to start, continue, approve, configure or report on its part of the workflow and return to ACS. Verify the destination record, company, permissions and resulting status with that role. Keep public applicant and external signature links accessible to their intended recipients. | Partial. Existing cards open leave, applications, ready transfers and HR follow-up. The interview walkthrough starts HR and both panellists from ACS My work. The remaining routes must be demonstrated as each workflow is delivered. |
| REL-01 | Install Odoo 19 Enterprise on Odoo.sh and deploy the custom add-ons from one Git repository. On staging, run the complete workflows with the approved roles and data, including access denials and alerts. Record the tested revision and workstream owners' sign-off before production rollout. | Open. Existing isolated checks cover part of the release. |
| REL-02 | Agree the migration records and opening balances with the client. Reconcile sample and final loads against approved source totals. Rehearse restoring the database and filestore and check records, linked files, balances and approval history. | Partial. Employee add-on removal, reinstall and reminder recovery were rehearsed. Full migration and restore on staging remain open. |
| REL-03 | Train staff and provide illustrated staff and administrator manuals. Capture the approved staging screens for each role and have users carry out representative tasks from the instructions. | Partial. HR, leave and a sample onboarding walkthrough have illustrated instructions. Pages 18–20 illustrate vacancy approval, publication, company settings and reopening. Pages 21–24 show multilingual authoring and the three public versions. Pages 25–28 cover applications, review and acknowledgements. Pages 29–32 cover shortlist evidence and HR decisions. Pages 33–35 show interview scheduling from ACS, private scoring and HR review. Remaining workstreams and training are open. |
| REL-04 | Port the accepted suite to Odoo 20 Enterprise. Verify a fresh install and an upgrade in staging, then check workflow outcomes, permissions, records, approvals and attachments against the accepted Odoo 19 scenarios. | Open. Run after acceptance of the Odoo 19 suite. |

## Client inputs

The client will coordinate with ACS and provide the approved employee fields, document roles, leave policies and balances, review schedules and templates, vacancy translations, eligibility and scoring rules, approval authorities, document and signature templates, onboarding responsibilities, travel and DSA rules, controlled-stock lists and thresholds, migration records, Odoo.sh and Git access, and staff for testing and sign-off. Use labelled sample data until the responsible owner confirms the applicable values.

## Evidence

- [Panel interviews from ACS My work in Chrome](https://github.com/sheveioncallender-boop/ACS-HR-Operations/actions/runs/49789374750). The organiser and both panellists started in ACS. The walkthrough also opens vacancy requests, applications, the confirmed shortlist, individual scorecard history and submitted panel assessments using the ACS Recruitment menu. HR saw submission progress and the two completed forms. An unrelated interviewer saw no assessments. The test inbox received the native Calendar invitation without the candidate’s private CV or assessment comments. [Odoo 19 module tests](https://github.com/sheveioncallender-boop/ACS-HR-Operations/actions/runs/49789374863).

- [Shortlist review and human decisions in Chrome](https://github.com/sheveioncallender-boop/ACS-HR-Operations/actions/runs/49698626785). Four synthetic applications covered English, French and Spanish. A real multilingual encoder ran on the disposable QA server. HR checked the quoted sources, held applicants with incomplete or contradictory evidence, confirmed two applications and opened the confirmed shortlist. [Module tests](https://github.com/sheveioncallender-boop/ACS-HR-Operations/actions/runs/49698626808).

- [Three-language applicant portal and SMTP receipt walkthrough](https://github.com/sheveioncallender-boop/ACS-HR-Operations/actions/runs/49645707901). Synthetic applicants submitted each version. The recruiter verified answers, vacancy links, document names and the downloaded files. The isolated SMTP inbox confirmed each acknowledgement. The walkthrough also checked invalid documents, submission retries and a closed vacancy. [Odoo 19 module tests](https://github.com/sheveioncallender-boop/ACS-HR-Operations/actions/runs/49645707875).

- [English, French and Spanish vacancy walkthrough](https://github.com/sheveioncallender-boop/ACS-HR-Operations/actions/runs/49628322582). The recruiter corrected missing Spanish selection criteria. Separate signed-out browser sessions opened the same vacancy in each language, verified both sets of criteria, and checked that the vacancy disappeared from all three listings after unpublishing. [Odoo 19 module tests](https://github.com/sheveioncallender-boop/ACS-HR-Operations/actions/runs/49628322425) cover incomplete translations, website language configuration and publication approval.

- [Odoo 19 module tests and employee add-on recovery](https://github.com/sheveioncallender-boop/ACS-HR-Operations/actions/runs/49594750591). The Enterprise access, survey, reminder and appraisal walkthrough is recorded on page 9 of the ACS My Work Staff and Admin Guide.
- [Isolated leave approval and cancellation walkthrough](https://github.com/sheveioncallender-boop/ACS-HR-Operations/actions/runs/49602101572). The test uses separate employee, approver and Time Off officer sessions.
- [Isolated onboarding walkthrough](https://github.com/sheveioncallender-boop/ACS-HR-Operations/actions/runs/49604529430). This run covers four participants using a sample native activity plan.

- [Isolated vacancy approval and public listing walkthrough](https://github.com/sheveioncallender-boop/ACS-HR-Operations/actions/runs/49614951439). A requester and a different approver exercised a return, resubmission and approval. Public access was verified separately before and after publication. [Odoo 19 tests for this revision](https://github.com/sheveioncallender-boop/ACS-HR-Operations/actions/runs/49614951492).

- [Vacancy setup, publication and reopening in Chrome](https://github.com/sheveioncallender-boop/ACS-HR-Operations/actions/runs/49616298570). An administrator saved the company’s approver in Settings. A recruiter created the position, submitted it, revised it after a return, published it after approval, then unpublished, reopened and resubmitted it. The assigned approver and an anonymous visitor checked the request and public listing in separate sessions. [Module tests for this revision](https://github.com/sheveioncallender-boop/ACS-HR-Operations/actions/runs/49616298792).
