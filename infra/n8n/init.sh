#!/bin/sh
# First start only: import the Gemini credential and the incident workflow, then start n8n.
set -e
MARKER=/home/node/.n8n/.finance-imported
if [ ! -f "$MARKER" ]; then
  n8n import:credentials --input=/n8n-init/credentials/gemini.json
  n8n import:workflow --input=/n8n-init/workflows/incident-to-github.json
  n8n publish:workflow --id=incidentToGithub01
  touch "$MARKER"
fi
exec n8n start
