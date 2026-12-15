{
    "name": "ACS HR QA Acceptance",
    "summary": "Run rollback-only Enterprise HR acceptance checks on an explicit QA database",
    "version": "19.0.1.0.0",
    "license": "Other proprietary",
    "author": "Spxcorp Limited",
    "depends": ["acs_employee_appraisal", "documents_hr", "acs_time_off"],
    "post_init_hook": "check_hr_workflow",
    "installable": True,
}
