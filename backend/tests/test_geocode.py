"""Place lookups for the maps (routers/geocode.py)."""
import httpx
import pytest

from app.routers import geocode


@pytest.mark.asyncio
async def test_a_refused_lookup_is_tried_again(client, monkeypatch):
    """Nominatim answers 429 when asked too often. Until 2026-12-26 that was
    saved as "nothing found", so the place stayed off every map until the
    server restarted."""
    found = [{"lat": "43.79", "lon": "-70.40", "display_name": "Windham, Maine"}]
    answers = [httpx.Response(429), httpx.Response(200, json=found)]

    async def answer(path, params):
        return answers.pop(0)

    monkeypatch.setattr(geocode, "_nominatim_get", answer)
    monkeypatch.setattr(geocode, "_geocode_cache", {})
    first = await client.get("/api/geocode", params={"q": "Windham, ME"})
    assert first.status_code == 200 and first.json() is None
    assert (await client.get("/api/geocode", params={"q": "Windham, ME"})).json()["lat"] == 43.79
    # Found, so it is kept: no third lookup
    assert (await client.get("/api/geocode", params={"q": "windham, me "})).json()["lat"] == 43.79
