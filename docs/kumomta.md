# Reports from ns8-kumomta

[ns8-kumomta](https://github.com/geniusdynamics/ns8-kumomta) can hand the
DMARC and SMTP TLS reports it receives straight to this module, and keep
the domains of its customers in the matching parsedmarc tenants. No reports
mailbox and no IMAP password are needed.

## How reports arrive

1. On ns8-kumomta, `dmarc_reports_address` (for example
   `dmarc@reports.example.net`) and `tls_reports_address` go into the DNS
   records it suggests for each sending domain:
   - `_dmarc.<domain> TXT "v=DMARC1; p=none; rua=mailto:dmarc@reports.example.net"`
   - `_smtp._tls.<domain> TXT "v=TLSRPTv1; rua=mailto:tls@reports.example.net"`
   - on the reports domain, once: `*._report._dmarc.reports.example.net TXT "v=DMARC1"`.
     Receivers check this record before they send the reports of one domain
     to an address of another domain.
2. The MX of `reports.example.net` points to ns8-kumomta, and an address
   rule with the `parsedmarc` action is added for each report address.
3. Mail providers send their reports there. ns8-kumomta stores each
   message and calls the `import-reports` action of the instance chosen in
   its `parsedmarc_module` setting.
4. `import-reports` writes the messages to a temporary directory and parses
   them with the parsedmarc CLI (`parsedmarc-import`), into the configured
   outputs. The tenant domain map applies, as for a mailbox.

If the action fails, for example while this module restarts, ns8-kumomta
retries with back-off for about two days and shows the delivery as pending
or failed. A failed delivery can be replayed from ns8-kumomta.

### import-reports

| | |
|---|---|
| Role | `reportimporter`, requested by ns8-kumomta with `parsedmarc@any:reportimporter` |
| Input | `{"messages": ["<base64 raw message>", ...]}`, 1 to 20 messages |
| Output | `{"imported": <number of messages>}` |
| Errors | `invalid_message_count`, `invalid_base64` (validation-failed); exit code 1 when parsedmarc fails |

A message can be an email with the report attached (the usual case) or a
bare report file (XML, gzip, zip): parsedmarc detects the format.

## Tenant domains

ns8-kumomta raises the `kumomta-domains-changed` event when its sending or
inbound domains, or their tenant labels, change. The event lists every
domain with its tenant label and the `parsedmarc_module` setting.

When `parsedmarc_module` names this instance:

- a domain whose tenant label matches an existing tenant here, compared in
  lowercase letters and digits only (`Customer-Acme` matches the tenant
  `customeracme`), is added to that tenant's domains;
- tenants are never created by the sync: create the tenant (with its
  Dashboards password) first, on the Tenants page;
- a domain that a tenant lists already, added by hand, is left where it is;
- a domain added by the sync is removed again when it disappears from
  ns8-kumomta or moves to another tenant label. Domains added by hand are
  never removed. `state/domain-sync.json` records what the sync added, per
  source module.

The same handler serves the generic `dmarc-domains-changed` event, which
any other module can raise: see [domain-sync.md](domain-sync.md).

The handler applies the change with `configure-module` (tenant passwords not
sent are kept), so the domain map and the services follow at once.

## Privacy

DMARC failure reports can contain headers and samples of messages. For
alias domains that only forward mail, prefer not to request them (`ruf`),
or keep `save_failure` off or `strip_attachment_payloads` on here.
