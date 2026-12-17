{
    "name": "ACS HR QA Acceptance",
    "summary": "Check the employee, approver and officer leave routes in a rollback-only staging transaction",
    "version": "19.0.1.1.0",
    "license": "Other proprietary",
    "author": "Spxcorp Limited",
    "depends": ["acs_employee_admin", "acs_time_off"],
    "post_init_hook": "check_leave",
    "installable": True,
}
