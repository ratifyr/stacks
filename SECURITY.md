# Security

Report a vulnerability through GitHub's private vulnerability reporting:
<https://github.com/ratifyr/stacks/security/advisories/new>. Please do not open a public issue. We
acknowledge a report within 7 days and aim to ship a fix within 90 days of the report.
Only the newest `v*` tag receives fixes; a fix ships as a new tag, and ratifyr picks it up by moving the pinned revision in its `agent/templates.lock.json`.

What is in scope: anything in these templates that would make a generated repository insecure by
default (a weak setting, a vulnerable pinned version, a workflow with excess permissions). Packages a
template names are restored by the generated repository's own build under their own licenses and
advisories; report those upstream.
