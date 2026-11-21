"""The n8n incident workflow file is valid and wired as expected."""
import json
from pathlib import Path

N8N = Path(__file__).resolve().parents[1]
WORKFLOW = N8N / "workflows" / "incident-to-github.json"
CREDENTIALS = N8N / "credentials" / "gemini.json"


def load():
    return json.loads(WORKFLOW.read_text(encoding="utf-8"))


def test_nodes_present():
    names = {node["name"] for node in load()["nodes"]}
    assert {"Alertmanager webhook", "AI Agent", "Google Gemini Chat Model", "Create issue", "Close issue"} <= names


def test_webhook_matches_alertmanager():
    webhook = next(n for n in load()["nodes"] if n["type"] == "n8n-nodes-base.webhook")
    assert webhook["parameters"]["path"] == "alertmanager"
    assert webhook["parameters"]["httpMethod"] == "POST"


def test_connections_reference_existing_nodes():
    wf = load()
    names = {node["name"] for node in wf["nodes"]}
    for source, outputs in wf["connections"].items():
        assert source in names
        for branches in outputs.values():
            for branch in branches:
                assert all(link["node"] in names for link in branch)


def test_agent_uses_gemini_model():
    wf = load()
    links = wf["connections"]["Google Gemini Chat Model"]["ai_languageModel"][0]
    assert links == [{"node": "AI Agent", "type": "ai_languageModel", "index": 0}]
    model = next(n for n in wf["nodes"] if n["name"] == "Google Gemini Chat Model")
    credential_ids = {c["id"] for c in json.loads(CREDENTIALS.read_text(encoding="utf-8"))}
    assert model["credentials"]["googlePalmApi"]["id"] in credential_ids


def test_llm_failure_falls_back_to_template():
    agent = next(n for n in load()["nodes"] if n["name"] == "AI Agent")
    assert agent["onError"] == "continueRegularOutput"


def test_no_secrets_in_file():
    text = WORKFLOW.read_text(encoding="utf-8") + CREDENTIALS.read_text(encoding="utf-8")
    assert "$env.GITHUB_TOKEN" in text
    assert "apiKey" not in text  # injected by CREDENTIALS_OVERWRITE_DATA
    assert "ghp_" not in text and "github_pat_" not in text and "AIza" not in text
