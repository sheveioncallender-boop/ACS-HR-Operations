{
    "name": "ACS HR & Operations",
    "version": "19.0.1.0.0",
    "summary": "Open role-specific work queues in their original Odoo applications",
    "author": "Spxcorp Limited",
    "license": "Other proprietary",
    "category": "Human Resources",
    "depends": ["web"],
    "data": [
        "security/work_queue_security.xml",
        "security/ir.model.access.csv",
        "views/work_queue_views.xml",
    ],
    "application": True,
    "installable": True,
}
