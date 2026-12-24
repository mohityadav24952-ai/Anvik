import httpx
import pytest
from conftest import FastSandbox
from pydantic import SecretStr

from nidanix.api.app import create_app


@pytest.fixture
async def api(settings):
    settings.operator_token = SecretStr("operator-secret")
    app = create_app(settings, sandbox=FastSandbox())
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            client.worker = app.state.services.worker
            yield client


async def start(api, **body):
    response = await api.post("/api/incidents", json={"scenario_id": "cfg-timeout", **body})
    assert response.status_code == 201, response.text
    data = response.json()
    return data["incident"]["id"], {"X-Incident-Token": data["token"]}


async def plan(api, incident, headers):
    events = (await api.get(f"/api/incidents/{incident}/events", headers=headers)).json()["events"]
    return next(e["payload"]["plan_hash"] for e in events if e["kind"] == "approval_requested")


async def test_full_run_over_http(api):
    incident, headers = await start(api)
    await api.worker.run_once()
    body = {"plan_hash": await plan(api, incident, headers), "decision": "approved"}
    assert (await api.post(f"/api/incidents/{incident}/decision", json=body, headers=headers)).status_code == 200
    assert (await api.post(f"/api/incidents/{incident}/decision", json=body, headers=headers)).status_code == 409
    await api.worker.run_once()
    detail = (await api.get(f"/api/incidents/{incident}")).json()
    assert detail["outcome"] == "resolved" and detail["result"]["score"]["cause_correct"] and not detail["can_approve"]
    replay = (await api.get(f"/api/incidents/{incident}/replay")).json()
    assert replay["events"][-1]["kind"] == "finished"
    assert len((await api.get("/api/incidents")).json()) == 1
    assert (await api.get(f"/api/incidents/{incident}/evidence/E1")).json()["tool"] == "get_overview"
    assert (await api.get(f"/api/incidents/{incident}/evidence/E99")).status_code == 404


async def test_a14_other_visitors_cannot_see_or_decide(api):
    incident, headers = await start(api)
    await api.worker.run_once()
    body = {"plan_hash": await plan(api, incident, headers), "decision": "approved"}
    for wrong in ({}, {"X-Incident-Token": "guess"}):
        assert (await api.get(f"/api/incidents/{incident}", headers=wrong)).status_code == 404
        assert (await api.get(f"/api/incidents/{incident}/events", headers=wrong)).status_code == 404
        assert (await api.get(f"/api/incidents/{incident}/evidence/E1", headers=wrong)).status_code == 404
        assert (await api.post(f"/api/incidents/{incident}/decision", json=body, headers=wrong)).status_code == 404
    assert (await api.get(f"/api/incidents/{incident}/replay", headers=headers)).status_code == 404
    assert (await api.get("/api/incidents")).json() == []
    operator = {"X-Incident-Token": "operator-secret"}
    assert (await api.post(f"/api/incidents/{incident}/decision", json=body, headers=operator)).status_code == 200


async def test_one_active_run_per_visitor(api):
    await start(api)
    assert (await api.post("/api/incidents", json={"scenario_id": "cfg-timeout"})).status_code == 429


async def test_bad_requests(api):
    assert (await api.post("/api/incidents", json={"scenario_id": "nope"})).status_code == 404
    assert (await api.post("/api/incidents", json={"scenario_id": "cfg-timeout", "engine": "llm"})).status_code == 409
    assert (await api.post("/api/incidents", json={"scenario_id": "cfg-timeout", "extra": 1})).status_code == 422
    assert (await api.post("/api/incidents", content=b"x" * 20_000)).status_code == 413
    assert (await api.get("/api/incidents/unknown")).status_code == 404


async def test_public_information_does_not_reveal_answers(api):
    scenarios = (await api.get("/api/scenarios")).json()
    assert len(scenarios) == 26 and set(scenarios[0]) == {"id", "title", "difficulty"}
    meta = await api.get("/api/meta")
    assert meta.json()["llm_available"] is False and "secret" not in meta.text
    assert (await api.get("/healthz")).status_code == 200 and (await api.get("/readyz")).status_code == 200


async def test_llm_limits(api, monkeypatch):
    services = api._transport.app.state.services
    monkeypatch.setattr(type(services.router), "available", True)
    services.settings.visitor_daily_limit = 0
    response = await api.post("/api/incidents", json={"scenario_id": "cfg-timeout", "engine": "llm"})
    assert response.status_code == 429 and "live AI runs" in response.json()["detail"]
