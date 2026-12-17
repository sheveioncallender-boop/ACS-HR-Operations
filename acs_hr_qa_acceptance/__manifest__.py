{
    "name": "ACS HR QA Acceptance",
    "summary": "Verify native employee folder setup, file access and named viewer rights with rollback-only fixtures",
    "version": "19.0.1.2.0",
    "license": "Other proprietary",
    "author": "Spxcorp Limited",
    "depends": ["acs_personnel_documents"],
    "post_init_hook": "check_documents",
    "installable": True,
}
