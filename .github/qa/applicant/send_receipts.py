import json
from pathlib import Path

assert env.cr.dbname == "acs_vacancy_qa"
job_id = json.loads(Path("/tmp/fixture.json").read_text())["job"]
apps = env["hr.applicant"].search([("job_id", "=", job_id), ("acs_submission_key", "!=", False)])
assert len(apps) == 3
receipts = env["mail.mail"].search([("model", "=", "hr.applicant"), ("res_id", "in", apps.ids), ("state", "=", "outgoing")])
assert len(receipts) == 3, [(m.subject, m.email_to) for m in receipts]
assert all(m.email_to.endswith("@example.test") for m in receipts)
assert env["ir.mail_server"].search([], order="sequence", limit=1).smtp_host == "mailbox"
receipts.send(raise_exception=True)
env.cr.commit()
