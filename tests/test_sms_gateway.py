"""The sign-in code's way out (G:/Repos/_rules/bale-gateway.md): Bale Safir
from geekware's bot first, Kavenegar as the fallback. actpact has no bot, so
the gateway message carries the code itself with «کپی کد» and no link.
"""

import json

import httpx
import pytest

from app import sms
from app.config import settings


@pytest.fixture
def wire(monkeypatch):
    """Route every httpx call of `app.sms` to a fake; `answers[host]` is the
    JSON each host replies with. Returns the list of seen requests."""
    seen: list[httpx.Request] = []
    answers: dict[str, dict] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=answers[request.url.host])

    real = httpx.AsyncClient
    monkeypatch.setattr(
        sms.httpx,
        "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(handler), **kw),
    )
    monkeypatch.setattr(settings, "bale_safir_api_key", "K")
    monkeypatch.setattr(settings, "bale_safir_bot_id", "42")
    monkeypatch.setattr(settings, "kavenegar_api_key", "S")
    monkeypatch.setattr(settings, "kavenegar_otp_template", "actpact")
    wire.answers = answers
    return seen, answers


async def test_safir_first_carries_the_code_and_one_copy_button(wire):
    seen, answers = wire
    answers["safir.bale.ai"] = {"message_id": "x"}
    await sms.send_otp("+989121234567", "123456")

    assert [r.url.host for r in seen] == ["safir.bale.ai"]
    assert seen[0].headers["api-access-key"] == "K"
    body = json.loads(seen[0].content)
    assert (body["bot_id"], body["phone_number"]) == (42, "989121234567")
    message = body["message_data"]["message"]
    lines = message["text"].split("\n")
    assert lines[0] == "\u200fورود به actpact"
    assert "123456" in lines[1]
    assert message["reply_markup"]["inline_keyboard"] == [
        [{"text": "کپی کد", "copy_text": {"text": "123456"}}]
    ]
    assert "url" not in json.dumps(message), "no bot, so no link"


@pytest.mark.parametrize("code", [17, 20])
async def test_no_bale_account_or_no_credit_falls_back_to_sms(wire, code):
    seen, answers = wire
    answers["safir.bale.ai"] = {"error_data": [{"code": code, "description": "x"}]}
    answers["api.kavenegar.com"] = {"return": {"status": 200, "message": "ok"}}
    await sms.send_otp("+989121234567", "123456")

    assert [r.url.host for r in seen] == ["safir.bale.ai", "api.kavenegar.com"]


async def test_without_safir_keys_only_sms_is_used(wire, monkeypatch):
    seen, answers = wire
    monkeypatch.setattr(settings, "bale_safir_api_key", "")
    answers["api.kavenegar.com"] = {"return": {"status": 200, "message": "ok"}}
    await sms.send_otp("+989121234567", "123456")

    assert [r.url.host for r in seen] == ["api.kavenegar.com"]
