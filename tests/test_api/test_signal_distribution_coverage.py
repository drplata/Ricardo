"""Coverage tests for src/api/routes/signal_distribution.py — schemas + route handlers."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from src.api.rate_limit import limiter
from src.api.routes.signal_distribution import (
    AddMemberRequest,
    CreateListRequest,
    SendSignalRequest,
    UpdateListRequest,
)

# Disable rate limiter for all route-handler tests
_orig_enabled = limiter.enabled


@pytest.fixture(autouse=True)
def _disable_limiter():
    limiter.enabled = False
    yield
    limiter.enabled = _orig_enabled


# ── Schemas ──────────────────────────────────────────────────────


class TestCreateListRequest:
    def test_valid(self):
        r = CreateListRequest(name="My List")
        assert r.name == "My List"
        assert r.description is None

    def test_with_description(self):
        r = CreateListRequest(name="L", description="desc")
        assert r.description == "desc"

    def test_name_too_long(self):
        with pytest.raises(ValidationError):
            CreateListRequest(name="X" * 101)

    def test_empty_name(self):
        with pytest.raises(ValidationError):
            CreateListRequest(name="")


class TestUpdateListRequest:
    def test_all_none(self):
        r = UpdateListRequest()
        assert r.name is None
        assert r.description is None

    def test_partial(self):
        r = UpdateListRequest(name="New Name")
        assert r.name == "New Name"


class TestAddMemberRequest:
    def test_valid(self):
        r = AddMemberRequest(name="Alice", whatsapp_number="+14155552671")
        assert r.name == "Alice"
        assert r.email is None

    def test_invalid_phone(self):
        with pytest.raises(ValidationError):
            AddMemberRequest(name="Bob", whatsapp_number="1234")

    def test_with_email(self):
        r = AddMemberRequest(name="C", whatsapp_number="+1234567890", email="c@x.com")
        assert r.email == "c@x.com"


class TestSendSignalRequest:
    def test_valid(self):
        r = SendSignalRequest(signal_id=42, list_ids=["abc"])
        assert r.signal_id == 42

    def test_empty_list_ids(self):
        with pytest.raises(ValidationError):
            SendSignalRequest(signal_id=1, list_ids=[])


# ── Route handler tests ─────────────────────────────────────────


class TestCreateDistributionList:
    def test_success(self):
        from src.api.routes.signal_distribution import create_distribution_list

        body = CreateListRequest(name="Test List", description="desc")
        mock_svc = MagicMock()
        mock_svc.create_list.return_value = {"id": "123", "name": "Test List"}
        with patch(
            "src.services.signal_distribution_service.SignalDistributionService",
            return_value=mock_svc,
        ):
            result = create_distribution_list(
                request=MagicMock(), body=body, current_user=MagicMock(id=1), db=MagicMock()
            )
        assert result["id"] == "123"


class TestGetDistributionLists:
    def test_success(self):
        from src.api.routes.signal_distribution import get_distribution_lists

        mock_svc = MagicMock()
        mock_svc.get_user_lists.return_value = [{"id": "1"}]
        with patch(
            "src.services.signal_distribution_service.SignalDistributionService",
            return_value=mock_svc,
        ):
            result = get_distribution_lists(
                request=MagicMock(), current_user=MagicMock(id=1), db=MagicMock()
            )
        assert len(result["lists"]) == 1


class TestGetDistributionList:
    def test_found(self):
        from src.api.routes.signal_distribution import get_distribution_list

        mock_svc = MagicMock()
        mock_svc.get_list_with_members.return_value = {"id": "1", "members": []}
        with patch(
            "src.services.signal_distribution_service.SignalDistributionService",
            return_value=mock_svc,
        ):
            result = get_distribution_list(
                request=MagicMock(), list_id="1", current_user=MagicMock(id=1), db=MagicMock()
            )
        assert result["id"] == "1"

    def test_not_found(self):
        from src.api.routes.signal_distribution import get_distribution_list

        mock_svc = MagicMock()
        mock_svc.get_list_with_members.return_value = None
        with patch(
            "src.services.signal_distribution_service.SignalDistributionService",
            return_value=mock_svc,
        ):
            with pytest.raises(HTTPException) as exc:
                get_distribution_list(
                    request=MagicMock(), list_id="X", current_user=MagicMock(id=1), db=MagicMock()
                )
            assert exc.value.status_code == 404


class TestUpdateDistributionList:
    def test_success(self):
        from src.api.routes.signal_distribution import update_distribution_list

        body = UpdateListRequest(name="Updated")
        mock_svc = MagicMock()
        mock_svc.update_list.return_value = {"id": "1", "name": "Updated"}
        with patch(
            "src.services.signal_distribution_service.SignalDistributionService",
            return_value=mock_svc,
        ):
            result = update_distribution_list(
                request=MagicMock(),
                list_id="1",
                body=body,
                current_user=MagicMock(id=1),
                db=MagicMock(),
            )
        assert result["name"] == "Updated"

    def test_not_found(self):
        from src.api.routes.signal_distribution import update_distribution_list

        body = UpdateListRequest(name="X")
        mock_svc = MagicMock()
        mock_svc.update_list.return_value = None
        with patch(
            "src.services.signal_distribution_service.SignalDistributionService",
            return_value=mock_svc,
        ):
            with pytest.raises(HTTPException) as exc:
                update_distribution_list(
                    request=MagicMock(),
                    list_id="X",
                    body=body,
                    current_user=MagicMock(id=1),
                    db=MagicMock(),
                )
            assert exc.value.status_code == 404


class TestDeleteDistributionList:
    def test_success(self):
        from src.api.routes.signal_distribution import delete_distribution_list

        mock_svc = MagicMock()
        mock_svc.delete_list.return_value = True
        with patch(
            "src.services.signal_distribution_service.SignalDistributionService",
            return_value=mock_svc,
        ):
            result = delete_distribution_list(
                request=MagicMock(), list_id="1", current_user=MagicMock(id=1), db=MagicMock()
            )
        assert "deleted" in result["message"].lower()

    def test_not_found(self):
        from src.api.routes.signal_distribution import delete_distribution_list

        mock_svc = MagicMock()
        mock_svc.delete_list.return_value = False
        with patch(
            "src.services.signal_distribution_service.SignalDistributionService",
            return_value=mock_svc,
        ):
            with pytest.raises(HTTPException) as exc:
                delete_distribution_list(
                    request=MagicMock(), list_id="X", current_user=MagicMock(id=1), db=MagicMock()
                )
            assert exc.value.status_code == 404


class TestAddMember:
    def test_success(self):
        from src.api.routes.signal_distribution import add_member

        body = AddMemberRequest(name="Alice", whatsapp_number="+14155552671")
        mock_svc = MagicMock()
        mock_svc.add_member.return_value = {"id": "m1", "name": "Alice"}
        with patch(
            "src.services.signal_distribution_service.SignalDistributionService",
            return_value=mock_svc,
        ):
            result = add_member(
                request=MagicMock(),
                list_id="1",
                body=body,
                current_user=MagicMock(id=1),
                db=MagicMock(),
            )
        assert result["name"] == "Alice"

    def test_value_error(self):
        from src.api.routes.signal_distribution import add_member

        body = AddMemberRequest(name="X", whatsapp_number="+14155552671")
        mock_svc = MagicMock()
        mock_svc.add_member.side_effect = ValueError("duplicate")
        with patch(
            "src.services.signal_distribution_service.SignalDistributionService",
            return_value=mock_svc,
        ):
            with pytest.raises(HTTPException) as exc:
                add_member(
                    request=MagicMock(),
                    list_id="1",
                    body=body,
                    current_user=MagicMock(id=1),
                    db=MagicMock(),
                )
            assert exc.value.status_code == 400

    def test_not_found(self):
        from src.api.routes.signal_distribution import add_member

        body = AddMemberRequest(name="X", whatsapp_number="+14155552671")
        mock_svc = MagicMock()
        mock_svc.add_member.return_value = None
        with patch(
            "src.services.signal_distribution_service.SignalDistributionService",
            return_value=mock_svc,
        ):
            with pytest.raises(HTTPException) as exc:
                add_member(
                    request=MagicMock(),
                    list_id="X",
                    body=body,
                    current_user=MagicMock(id=1),
                    db=MagicMock(),
                )
            assert exc.value.status_code == 404


class TestRemoveMember:
    def test_success(self):
        from src.api.routes.signal_distribution import remove_member

        mock_svc = MagicMock()
        mock_svc.remove_member.return_value = True
        with patch(
            "src.services.signal_distribution_service.SignalDistributionService",
            return_value=mock_svc,
        ):
            result = remove_member(
                request=MagicMock(),
                list_id="1",
                member_id="m1",
                current_user=MagicMock(id=1),
                db=MagicMock(),
            )
        assert "deleted" in result["message"].lower()

    def test_not_found(self):
        from src.api.routes.signal_distribution import remove_member

        mock_svc = MagicMock()
        mock_svc.remove_member.return_value = False
        with patch(
            "src.services.signal_distribution_service.SignalDistributionService",
            return_value=mock_svc,
        ):
            with pytest.raises(HTTPException) as exc:
                remove_member(
                    request=MagicMock(),
                    list_id="1",
                    member_id="bad",
                    current_user=MagicMock(id=1),
                    db=MagicMock(),
                )
            assert exc.value.status_code == 404


class TestSendSignal:
    def test_success(self):
        from src.api.routes.signal_distribution import send_signal

        body = SendSignalRequest(signal_id=42, list_ids=["L1"])
        mock_svc = MagicMock()
        mock_svc.send_signal_to_list = AsyncMock(return_value={"sent": 3, "failed": 0})
        with patch(
            "src.services.signal_distribution_service.SignalDistributionService",
            return_value=mock_svc,
        ):
            result = send_signal(
                request=MagicMock(), body=body, current_user=MagicMock(id=1), db=MagicMock()
            )
        assert result["total_sent"] == 3

    def test_value_error_per_list(self):
        from src.api.routes.signal_distribution import send_signal

        body = SendSignalRequest(signal_id=1, list_ids=["L1"])
        mock_svc = MagicMock()
        mock_svc.send_signal_to_list = AsyncMock(side_effect=ValueError("bad list"))
        with patch(
            "src.services.signal_distribution_service.SignalDistributionService",
            return_value=mock_svc,
        ):
            result = send_signal(
                request=MagicMock(), body=body, current_user=MagicMock(id=1), db=MagicMock()
            )
        assert result["results"][0]["error"] == "bad list"


class TestGetDeliveryStatus:
    def test_success(self):
        from src.api.routes.signal_distribution import get_delivery_status

        mock_svc = MagicMock()
        mock_svc.get_delivery_status.return_value = {"signal_id": 42, "deliveries": []}
        with patch(
            "src.services.signal_distribution_service.SignalDistributionService",
            return_value=mock_svc,
        ):
            result = get_delivery_status(
                request=MagicMock(), signal_id=42, current_user=MagicMock(id=1), db=MagicMock()
            )
        assert result["signal_id"] == 42


class TestWhatsAppWebhookVerify:
    def test_valid_challenge(self):
        from src.api.routes.signal_distribution import whatsapp_webhook_verify

        req = MagicMock()
        req.query_params = {
            "hub.mode": "subscribe",
            "hub.verify_token": "tok",
            "hub.challenge": "12345",
        }
        mock_wa = MagicMock()
        mock_wa.verify_challenge.return_value = "12345"
        with patch("src.services.whatsapp_service.WhatsAppService", return_value=mock_wa):
            result = whatsapp_webhook_verify(request=req)
        assert result == 12345

    def test_non_digit_challenge(self):
        from src.api.routes.signal_distribution import whatsapp_webhook_verify

        req = MagicMock()
        req.query_params = {
            "hub.mode": "subscribe",
            "hub.verify_token": "tok",
            "hub.challenge": "abc",
        }
        mock_wa = MagicMock()
        mock_wa.verify_challenge.return_value = "abc"
        with patch("src.services.whatsapp_service.WhatsAppService", return_value=mock_wa):
            result = whatsapp_webhook_verify(request=req)
        assert result == "abc"

    def test_verification_failed(self):
        from src.api.routes.signal_distribution import whatsapp_webhook_verify

        req = MagicMock()
        req.query_params = {"hub.mode": "", "hub.verify_token": "", "hub.challenge": ""}
        mock_wa = MagicMock()
        mock_wa.verify_challenge.return_value = None
        with patch("src.services.whatsapp_service.WhatsAppService", return_value=mock_wa):
            with pytest.raises(HTTPException) as exc:
                whatsapp_webhook_verify(request=req)
            assert exc.value.status_code == 403


class TestWhatsAppWebhookIncoming:
    @pytest.mark.asyncio
    async def test_valid_message(self):
        import json

        from src.api.routes.signal_distribution import whatsapp_webhook_incoming

        payload = {
            "entry": [
                {
                    "changes": [
                        {"value": {"messages": [{"from": "+1234", "text": {"body": "CONFIRM"}}]}}
                    ]
                }
            ]
        }
        req = MagicMock()
        req.headers = {"x-hub-signature-256": "sha256=abc"}
        req.body = AsyncMock(return_value=json.dumps(payload).encode())

        mock_wa = MagicMock()
        mock_wa.webhook_secret = "secret"
        mock_wa.verify_webhook_signature.return_value = True

        mock_svc = MagicMock()
        mock_svc.process_whatsapp_reply = AsyncMock(return_value={"processed": True})

        with (
            patch("src.services.whatsapp_service.WhatsAppService", return_value=mock_wa),
            patch(
                "src.services.signal_distribution_service.SignalDistributionService",
                return_value=mock_svc,
            ),
        ):
            result = await whatsapp_webhook_incoming(request=req, db=MagicMock())
        assert result["status"] == "ok"

    @pytest.mark.asyncio
    async def test_invalid_signature(self):
        from src.api.routes.signal_distribution import whatsapp_webhook_incoming

        req = MagicMock()
        req.headers = {"x-hub-signature-256": "bad"}
        req.body = AsyncMock(return_value=b"{}")
        mock_wa = MagicMock()
        mock_wa.webhook_secret = "secret"
        mock_wa.verify_webhook_signature.return_value = False
        with patch("src.services.whatsapp_service.WhatsAppService", return_value=mock_wa):
            with pytest.raises(HTTPException) as exc:
                await whatsapp_webhook_incoming(request=req, db=MagicMock())
            assert exc.value.status_code == 403

    @pytest.mark.asyncio
    async def test_no_messages(self):
        import json

        from src.api.routes.signal_distribution import whatsapp_webhook_incoming

        payload = {"entry": [{"changes": [{"value": {"messages": []}}]}]}
        req = MagicMock()
        req.headers = {}
        req.body = AsyncMock(return_value=json.dumps(payload).encode())
        mock_wa = MagicMock()
        mock_wa.webhook_secret = None
        with patch("src.services.whatsapp_service.WhatsAppService", return_value=mock_wa):
            result = await whatsapp_webhook_incoming(request=req, db=MagicMock())
        assert result["status"] == "ok"

    @pytest.mark.asyncio
    async def test_empty_from_number(self):
        import json

        from src.api.routes.signal_distribution import whatsapp_webhook_incoming

        payload = {
            "entry": [
                {"changes": [{"value": {"messages": [{"from": "", "text": {"body": "hi"}}]}}]}
            ]
        }
        req = MagicMock()
        req.headers = {}
        req.body = AsyncMock(return_value=json.dumps(payload).encode())
        mock_wa = MagicMock()
        mock_wa.webhook_secret = None
        with patch("src.services.whatsapp_service.WhatsAppService", return_value=mock_wa):
            result = await whatsapp_webhook_incoming(request=req, db=MagicMock())
        assert result["status"] == "ok"

    @pytest.mark.asyncio
    async def test_invalid_json(self):
        from src.api.routes.signal_distribution import whatsapp_webhook_incoming

        req = MagicMock()
        req.headers = {}
        req.body = AsyncMock(return_value=b"not json")
        mock_wa = MagicMock()
        mock_wa.webhook_secret = None
        with patch("src.services.whatsapp_service.WhatsAppService", return_value=mock_wa):
            with pytest.raises(HTTPException) as exc:
                await whatsapp_webhook_incoming(request=req, db=MagicMock())
            assert exc.value.status_code == 400
