# Security

Report a vulnerability through GitHub's private vulnerability reporting on this repository (Security →
Report a vulnerability). Only the newest `v*` tag receives fixes; a fix ships as a new tag, and ratifyr
picks it up by moving the pinned revision in its `agent/templates.lock.json`.

What is in scope: anything in these templates that would make a generated repository insecure by
default (a weak setting, a vulnerable pinned version, a workflow with excess permissions). Packages a
template names are restored by the generated repository's own build under their own licenses and
advisories; report those upstream.
