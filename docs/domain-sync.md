# Reports and tenant domains from any module

ns8-kumomta was the first module to hand reports and domains to this
module, but nothing in the two entry points is specific to it. Any NS8
module that receives mail can use them. These raise `dmarc-domains-changed`
today:

| Module | Domains | Tenant label | Where the administrator opts in |
|---|---|---|---|
| [ns8-kumomta](https://github.com/geniusdynamics/ns8-kumomta) | sending and inbound domains | the tenant of the domain | Settings, DMARC reports module |
| [ns8-mailcow](https://github.com/geniusdynamics/ns8-mailcow) | active domains and alias domains | `dmarc_tenant` | Mail domains page |
| [ns8-carbonio](https://github.com/geniusdynamics/ns8-carbonio) | domains of the directory | `dmarc_tenant` | Mail domains page |
| [ns8-postal](https://github.com/geniusdynamics/ns8-postal) | domains of every organization | `dmarc_tenant`, or the Postal organization | Mail domains page |

The mail modules also read `report_addresses` from `get-configuration` (see
below) for the DMARC and TLS-RPT records they create, and can write those
records at the DNS host through
[ns8-dnshelper](https://github.com/danb35/ns8-dnshelper).

## import-reports

| | |
|---|---|
| Role | `reportimporter`. The caller declares `parsedmarc@any:reportimporter` in the `org.nethserver.authorizations` label of its image |
| Input | `{"messages": ["<base64 raw message>", ...]}`, 1 to 20 messages |
| Output | `{"imported": <number of messages>}` |
| Errors | `invalid_message_count`, `invalid_base64` (validation-failed); exit code 1 when parsedmarc fails: retry later |

Each message is an email carrying a DMARC aggregate, DMARC failure or SMTP
TLS report, or a bare report file (XML, gzip, zip). The caller should keep
the message until the action succeeds, and retry with back-off.

```python
import base64, agent
result = agent.tasks.run(agent_id="module/parsedmarc1", action="import-reports",
                         data={"messages": [base64.b64encode(raw).decode()]})
ok = result["exit_code"] == 0
```

## dmarc-domains-changed

Raise it whenever the domains a module serves, or their tenant labels,
change. Publish on the module's own event channel:

```python
import json, os, agent
rdb = agent.redis_connect(privileged=True)
rdb.publish(os.environ["AGENT_ID"] + "/event/dmarc-domains-changed", json.dumps({
    "module_id": os.environ["MODULE_ID"],
    "parsedmarc_module": "parsedmarc1",
    "domains": [{"domain": "customer.example", "tenant": "Customer-Acme"}],
}))
```

| Field | Meaning |
|---|---|
| `module_id` | the source module; the sync keeps what it added per source |
| `parsedmarc_module` | the instance that should act; others ignore the event. The administrator of the source module chooses it, which is the opt-in |
| `domains[].domain` | a domain the source serves |
| `domains[].tenant` | its tenant label; empty: not synced |

Always send the full list: a domain missing from the next event of the same
source is removed again, if the sync added it. Rules: see
[kumomta.md](kumomta.md#tenant-domains) (existing tenants only, domains
listed by hand or by another source are never moved).

## report_addresses

`configure-module` takes `report_addresses`: `{"dmarc": "...", "tls": "..."}`,
comma separated addresses (or an `https://` URL for TLS). They are not
secrets: `get-configuration` returns them to every reader, and the mail
modules above put them in the `rua` of the DMARC and TLS-RPT records they
create, when this instance is their *DMARC reports module*. Route these
addresses to a mailbox this module reads (IMAP, Microsoft Graph, Gmail) or
to ns8-kumomta inbound rules that call `import-reports`.

## Report authorization records (dnshelper)

A domain may send its DMARC reports to an address of another domain only if
that other domain agrees (RFC 7489, section 7.1): `acme.example` with
`rua=mailto:dmarc@reports.example.net` needs

    acme.example._report._dmarc.reports.example.net.  TXT  "v=DMARC1"

With `dns_publish` on, `bin/publish-report-authorization` (the last step of
`configure-module`, so after every domain sync too) writes that record for
every tenant domain, in the zone of the domain of each DMARC report address,
through ns8-dnshelper:

- the image asks for `dnshelper@cluster:dnswriter`; in dnshelper, add an
  access rule for `module/parsedmarcN`, zone of the report domain, *Read and
  change*, names `*._report._dmarc`, type `TXT`;
- a tenant domain in the same domain as the report address (or a parent or
  child of it) needs no record;
- records it wrote for domains no longer in a tenant are removed; records
  written by others are never touched;
- `get-configuration` returns `report_authorization`: for each report domain
  the dnshelper `zone`, `status` (`published`, `in_sync`, `unmanaged`,
  `not_permitted`, `error`), `detail` and the number of `records`.

Without dnshelper, publish one wildcard record by hand instead, which
authorizes every domain: `*._report._dmarc.reports.example.net TXT "v=DMARC1"`.

## Without such modules

Neither entry point is needed for the module to work. With no caller,
`import-reports` is never run, the handlers never act, and the module reads
reports from its mailboxes (IMAP, Microsoft Graph, Gmail API) or from
`parsedmarc-import` exactly as before.

## ns8-mail and other mailbox servers

A module with mailboxes needs neither entry point for the reports: route the
report address to a mailbox and configure it as the input (the Settings page
lists the IMAP servers of the cluster). For the tenant domains, such a module
can raise `dmarc-domains-changed` with its mail domains.

## ns8-postal

ns8-postal raises `dmarc-domains-changed` from its domain list (above). For
the reports themselves, route the report addresses to a mailbox (ns8-mail,
mailcow, Carbonio) read by this module over IMAP, or to an ns8-kumomta
inbound rule.
