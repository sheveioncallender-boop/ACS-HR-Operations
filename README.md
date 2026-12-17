# ACS HR & Operations

Spxcorp Limited's Odoo 19 Enterprise add-ons for ACS. The first build adds a native **Overview** kanban with shortcuts into Time Off, Recruitment and Inventory. Each card counts the current user's accessible records in the current company (including shared recruitment applications) and opens the same selection in the original Odoo app.

The [ACS functional scope and acceptance checklist](docs/acs-functional-scope.md) covers the six workstreams, their current test evidence and the remaining Odoo.sh acceptance checks.

## First build

| Card | Shows |
| --- | --- |
| My pending time off | My requests awaiting first or second approval |
| My open applications | Active applications assigned to me in the recruitment pipeline with no hire date |
| My ready transfers | Ready transfers assigned to me as the responsible user |

Install **ACS HR & Operations** from Apps with all add-on directories from this repository on the server's add-ons path. Each integration installs automatically when its corresponding Odoo app and the ACS base are installed. The base can also be installed on its own. The initial build introduces no changes to Odoo's approval, hiring or stock validation methods.

## Release route

Deploy the 19.0 branch through Git to Odoo.sh staging. Record the tested commit and Odoo build. Verify the release with the target module set and approved configuration before promoting it to production. Git carries code. Configure instance-specific mail, permissions and organisation settings in each environment. A later Odoo 20 Enterprise port will use a separate branch.

## Foundation walkthrough

1. Install or update the ACS add-ons applicable to the database and open **ACS HR & Operations → Overview**.
2. As an employee, compare the pending leave count with My Time Off filtered to the current company and the two pending states. Approve one request as its authorised approver, then reopen Overview as that employee.
3. As a recruiter, open My open applications, open an applicant, then return through the breadcrumbs. Verify that a hire drops from the refreshed list.
4. As a stores officer, compare My ready transfers with the native Transfers list. Validate one approved test transfer in Inventory and reopen the card.
5. Repeat with a different employee, a user without recruitment or warehouse access, and another active company. Check counts against the records visible in each session.

The remaining workstreams in the ACS implementation plan will be added in separate increments. Staff instructions and screenshots will be prepared against the tested configuration.

## Removal and recovery

The foundation stores the add-on-defined work cards. Employee, time-off, applicant and transfer records stay in their native Odoo models. Counts are computed when the dashboard opens. Reinstalling the foundation and its integrations recreates the shipped cards.

On a test copy, record the installed module versions, the Git revision and reference IDs for the records used in testing. Use **Apps → ACS HR & Operations → Uninstall**, review the dependent ACS modules in Odoo’s preview, and verify that only the intended add-ons are selected. Uninstall in Odoo before removing the Git source from a host. After removal check that the ACS menus and cards are gone and that the original records still open in their apps. Reinstall and reconcile the counts.

For future modules holding original ACS business data, the release checklist includes an owner-only export and a tested restore path for records, linked files and decision history. Retain a protected copy of the removal record outside the module, including the operator, date, revision, affected modules and recovery reference. Keep backups in approved private storage. The first build contains no original ACS business records to export.

## Employee administration

Install **ACS Employee Administration** alongside Employees. HR administrators see two additional Overview cards. Contracts use the current company's native contract notice period. Probation shows active employees whose trial ends today or in the next 30 days. These are calendar views, including employees whose review has already been completed.

On an employee's Payroll tab, set End of Trial Period and optionally Probation reminder on. The daily ACS job creates one native To-Do for the eligible HR Responsible on the current employee version. It clears the one-shot reminder date and keeps an open assignment aligned with changes to the owner or trial end. Completion is recorded by Odoo in the employee chatter. Native contract reminders continue through Employees.

Before uninstall, export pending reminder dates with their employee version identifiers and record open activity references. Take a private database and filestore backup. Employee versions, trial dates, open native activities and their completion messages belong to Odoo. The ACS reminder dates and monitoring links are removed with this add-on. After reinstall, restore only unscheduled dates on the matching versions. For inherited open activities, use Odoo's activity editor until completion to avoid creating a second reminder.

With Enterprise Appraisals installed, **ACS Employee Appraisal Acknowledgement** integrates automatically. The employee acknowledges receipt after the manager shares the feedback and completes the native review. Overview opens pending personal acknowledgements or the HR completion list. Reopening or changing the published assessment clears the current acknowledgement. The employee-authored receipt stays in the native appraisal chatter. Before removing the bridge, export the acknowledgement columns and keep a private database backup for exact restoration. The Enterprise integration tests use an isolated licensed test database and the tag /acs_employee_appraisal.

### HR & Employees navigation

On an existing database upgrade ACS HR & Operations first, followed by ACS Employee Administration and ACS Time Off. The optional integrations add their own entries under **HR & Employees**. Employees can open **My profile**, **Staff directory**, **Time Off → My balance and time off**, **My requests** and **My allocations**. HR officers see **Employee records**. Assigned leave approvers and Time Off officers use **Time Off Management → Review requests**. Time Off administrators have access to types, accrual plans and balance reporting.

Open **HR & Employees → Time Off → My balance and time off** for Odoo's personal balance and calendar. Select **New** to start a request. Use **Overview** for the dashboard cards. The numbered pending card continues to show the employee's own requests awaiting a decision. Approvals, balances and changes of status use the standard Time Off actions. These navigation changes add no business records or export requirements.

### Restricted personnel folders

With ACS Employee Administration and Odoo's employee Documents integration installed, install **ACS Personnel Documents** (technical name `acs_personnel_documents`). Under **HR & Employees → Employee records**, open one employee in the active company. An HR administrator with the necessary Documents rights can select **Actions → Set up restricted personnel folder**. In the native employee folder, open **Restricted Personnel** before uploading a file. Its owner is the user who created it. Internal access and link access start at None. Use native Share to add named ACS-authorised viewers or editors and check individual file permissions.

Running setup again uses the recorded folder, including after a rename. Changed sharing, an archived folder, or a move outside the employee's folder requires review. The action leaves existing access grants untouched. On removal, Odoo retains the native folders, files and sharing settings. Export the employee and folder external IDs before uninstalling and back up the filestore and database. On reinstall, setup can reconnect an accessible, restricted folder under its original name. For renamed folders, restore the employee-to-folder reference before rerunning setup.

## Vacancy approval

With ACS Recruitment and Online Jobs installed, ACS Vacancy Approval adds a **Vacancy Request** tab to the standard job position. In Recruitment settings, a Settings administrator selects an active recruitment officer for each company. A different officer submits a reason to recruit. The designated officer receives a review activity and approves the request or returns it for revision. Approval records the decision and leaves publication to a user with website publishing rights.

A position that was already public when the add-on was installed keeps its existing visibility. It needs a recorded approval before it can be published again. Unpublish and reopen a request before changing its position or justification. Archiving clears the approval for a future recruitment cycle. Before removing the add-on, export the request and decision fields and back up the database and filestore. The approval requirement applies while the add-on is installed.

## Multilingual vacancy publication

After pulling this version, upgrade **ACS Vacancy Approval** (`acs_recruitment_approval`) in Apps. Activate English, French and Spanish and enable all three languages on each website where the vacancy will appear. On the job position, open **Vacancy Text** and use the native translation controls to enter the job title, eligibility criteria and selection criteria in each language. Choose **Check Language Versions** before submitting the request. Publishing requires all nine entries and approval from the designated officer.

New positions start with a blank optional website description. When reusing a position, review its existing website description in each language before publishing. Before removing the add-on, include the eligibility and selection criteria for each language in the export, keyed by the job’s stable identifier.

## Applicant portal

Upgrade **ACS Vacancy Approval** in Apps. On a draft position, **Vacancy Text → Require a supporting document** makes supporting evidence mandatory. Describe the requested documents in the published criteria for each language. Applicants open the published vacancy, answer both criteria prompts, attach one PDF or DOCX CV, and add any required supporting files. Recruitment officers open **Application Responses** on the native applicant record to review the original answers, language and attachments.

Set the company sender address and configure outgoing mail. The website queues one acknowledgement in the submission language after saving the application and its files. Verify actual receipt on staging. Before uninstalling the add-on, export application language, responses, job identifiers and document references, and take a private database and filestore backup.

## Shortlist review

Upgrade **ACS Vacancy Approval** in Apps. Recruitment officers open **Shortlist Review** on a portal application linked to an approved vacancy. Enter each separately assessed criterion on its own line in the translated vacancy text before approval. The manual review path is available without an AI service. An administrator can enable AI evidence retrieval for a company after ACS authorises the provider, model and handling of applicant data. In Recruitment settings, enter its HTTPS OpenAI-compatible embeddings endpoint, model identifier, and service token if required. Loopback HTTP is supported for a service on the same host.

The service receives criterion lines, application responses and extracted CV passages. The reviewer sees the original quoted text and its source. The initial similarity bands (cosine 0.35 and 0.60) route passages for review only. Verify their usefulness for the agreed model, ACS criteria and languages on staging. Extraction covers text PDFs and DOCX. A scan, unreadable file or shortened source is flagged for manual inspection. The model does not determine an applicant’s eligibility or change the recruitment stage.

HR records its rationale and selects **Confirm shortlist** or **Hold for review**. Use **Confirmed shortlist** in the Applications filters. Set **Require confirmed ACS shortlist** on the stages where ACS requires this decision before entry. Changes to the source material invalidate the current review. The reviewer can reopen a decision and the original rationale remains in the internal applicant history. Before removing the add-on, export the decision fields, rationale and evidence linked to the applicant and vacancy identifiers, then back up the database and filestore.

## Working from ACS HR & Operations

ACS is the staff entry point for the six agreed areas. The build checklist requires a usable route from ACS for each staff task, including review, decisions, reporting and authorised setup. Open the underlying record with the user's normal Odoo access rights. Applicants continue to use the public portal, and external signatories receive their invitations.

### Panel interviews

Upgrade ACS Vacancy Approval, then start in **ACS HR & Operations → Overview**. Recruitment officers open **Confirmed shortlist**, select the applicant and choose **Shortlist Review → Schedule panel interview**. Enter the date, duration, location, panel and ACS-approved maximum points per criterion. Odoo creates a private Calendar meeting and a separate scorecard for each panellist. Use the native meeting to reschedule or cancel the interview.

Panellists open **My pending scorecards** from Overview. Each approved selection criterion requires a score and a comment. Zero and decimal scores are supported. Submitted scorecards retain the author, marks, comments and submission time. Recruitment officers outside the panel can read completed assessments. An officer who is also a panellist has access only to their own scorecard for that meeting.

The **Recruitment** menu inside ACS also opens vacancy requests, applications, the confirmed shortlist, personal scorecard history and submitted assessments, according to the user's role. Use **Submitted scorecards** on a meeting for its specific submissions.

Before removing the add-on, export company, applicant, meeting and assessor identifiers, criterion snapshots, scores, limits, comments, submission times and states to access-controlled storage. Take a private database and filestore backup to preserve links and documents.

### Consolidated interview report

In **ACS HR & Operations → Recruitment → Interview reports**, an officer outside the selected panels creates a report for an approved vacancy. Load the current confirmed shortlist and selection criteria. Enter the policy reference, a positive percentage for every criterion totalling 100%, a tied-rank rule and an incomplete-score rule. Check that each translated vacancy lists the same criteria in the same order. When an applicant has multiple active panel interviews, choose the meeting for the round being compared.

For each criterion the report divides each submitted mark by its scorecard maximum, averages the fractions across the panel, then applies the criterion weight. Rank candidates by the resulting percentage rounded half-up to two decimal places. Ties use either competition or dense ranking. An incomplete candidate has no overall percentage or rank. HR may hold all ranks or publish provisional ranks for complete candidates, according to the selected policy.

Generate a dated snapshot and use **Print report** for the PDF. Both display the individual marks, weights, results and ranks. Reports are private to the reporting officer within authorised companies. Later submissions are reflected in a new report. Before removing the add-on, retain approved copies of the reports in restricted storage and back up the database and filestore, including policy references, chosen interviews and result snapshots.
