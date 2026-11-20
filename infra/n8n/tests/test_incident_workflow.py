"""The n8n incident workflow file is valid and wired as expected."""
import json
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parents[1] / "workflows" / "incident-to-github.json"


def load():
    return json.loads(WORKFLOW.read_text(encoding="utf-8"))


def test_nodes_present():
    names = {node["name"] for node in load()["nodes"]}
    assert {"Alertmanager webhook", "AI analysis (Gemini)", "Create issue", "Close issue"} <= names


def test_webhook_matches_alertmanager():
    webhook = next(n for n in load()["nodes"] if n["type"] == "n8n-nodes-base.webhook")
    assert webhook["parameters"]["path"] == "alertmanager"
    assert webhook["parameters"]["httpMethod"] == "POST"


def test_connections_reference_existing_nodes():
    wf = load()
    names = {node["name"] for node in wf["nodes"]}
    for source, outputs in wf["connections"].items():
        assert source in names
        for branch in outputs["main"]:
            assert all(link["node"] in names for link in branch)


def test_llm_failure_falls_back_to_template():
    gemini = next(n for n in load()["nodes"] if n["name"] == "AI analysis (Gemini)")
    assert gemini["onError"] == "continueRegularOutput"


def test_no_secrets_in_file():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "$env.GITHUB_TOKEN" in text and "$env.LLM_API_KEY" in text
    assert "ghp_" not in text and "github_pat_" not in text and "AIza" not in text
