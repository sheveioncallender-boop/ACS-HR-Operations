assert env.cr.dbname == "acs_panel_qa"
servers=env["ir.mail_server"].search([])
assert servers and all(s.smtp_host=="mailbox" for s in servers)
outgoing=env["mail.mail"].search([("state","=","outgoing")])
outgoing.send(raise_exception=True)
env.cr.commit()
