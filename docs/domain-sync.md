# Reports and tenant domains from any module

ns8-kumomta is the first module that hands reports and domains to this
module, but nothing in the two entry points is specific to it. Any NS8
module that receives mail (an ns8-postal instance, a custom inbound
service) can use them.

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

Postal keeps its domains in its own database, and can deliver a route to an
HTTP endpoint. Two ways to feed this module:

- route the report addresses to an SMTP endpoint that is a mailbox (ns8-mail)
  read by this module over IMAP: works today without code;
- or let ns8-postal receive the route on a small local HTTP endpoint and call
  `import-reports` (it then needs `parsedmarc@any:reportimporter`), and raise
  `dmarc-domains-changed` from its domain list.
