{
    "name": "ACS Vacancy Approval",
    "version": "19.0.1.5.0",
    "summary": "Authorise a recruitment request before publishing its job position",
    "author": "Spxcorp Limited",
    "license": "Other proprietary",
    "depends": ["acs_recruitment", "website_hr_recruitment"],
    "data": ["data/activity.xml", "views/settings.xml", "views/hr_job.xml", "views/website_job.xml",
             "views/application.xml", "views/hr_applicant.xml", "views/shortlist.xml", "security/ir.model.access.csv",
             "security/panel_rules.xml", "views/interview.xml", "security/report_rules.xml", "views/interview_report.xml"],
    "auto_install": True,
    "installable": True,
}
