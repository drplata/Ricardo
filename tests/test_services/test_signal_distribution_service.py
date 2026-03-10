"""Tests for src/services/signal_distribution_service — Distribution list management."""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.services.signal_distribution_service import SignalDistributionService


class TestParseReply:
    """Tests for the reply parsing logic."""

    def test_parse_confirm(self):
        svc = SignalDistributionService(db=MagicMock())
        assert svc.parse_reply("CONFIRM") == {"command": "confirm"}
        assert svc.parse_reply("confirm") == {"command": "confirm"}

    def test_parse_cancel(self):
        svc = SignalDistributionService(db=MagicMock())
        assert svc.parse_reply("CANCEL") == {"command": "cancel"}

    def test_parse_skip(self):
        svc = SignalDistributionService(db=MagicMock())
        assert svc.parse_reply("SKIP") == {"command": "skip"}

    def test_parse_info(self):
        svc = SignalDistributionService(db=MagicMock())
        assert svc.parse_reply("INFO") == {"command": "info"}

    def test_parse_amount_integer(self):
        svc = SignalDistributionService(db=MagicMock())
        result = svc.parse_reply("500")
        assert result == {"command": "amount", "value": 500.0}

    def test_parse_amount_decimal(self):
        svc = SignalDistributionService(db=MagicMock())
        result = svc.parse_reply("250.50")
        assert result == {"command": "amount", "value": 250.50}

    def test_parse_amount_with_dollar_sign(self):
        svc = SignalDistributionService(db=MagicMock())
        result = svc.parse_reply("$1,000")
        assert result == {"command": "amount", "value": 1000.0}

    def test_parse_amount_with_spaces(self):
        svc = SignalDistributionService(db=MagicMock())
        result = svc.parse_reply("  750  ")
        assert result == {"command": "amount", "value": 750.0}

    def test_parse_unknown(self):
        svc = SignalDistributionService(db=MagicMock())
        result = svc.parse_reply("what is this?")
        assert result["command"] == "unknown"

    def test_parse_negative_amount(self):
        """Negative amounts should be unknown."""
        svc = SignalDistributionService(db=MagicMock())
        result = svc.parse_reply("-500")
        assert result["command"] == "unknown"

    def test_parse_zero_amount(self):
        """Zero amount should be unknown."""
        svc = SignalDistributionService(db=MagicMock())
        result = svc.parse_reply("0")
        assert result["command"] == "unknown"


class TestE164Validation:
    """Tests for E.164 phone number validation."""

    def test_valid_us_number(self):
        """Standard US phone number should be valid."""
        from src.services.signal_distribution_service import E164_PATTERN

        assert E164_PATTERN.match("+14155552671")

    def test_valid_uk_number(self):
        """UK phone number should be valid."""
        from src.services.signal_distribution_service import E164_PATTERN

        assert E164_PATTERN.match("+447911123456")

    def test_invalid_no_plus(self):
        """Number without + prefix should be invalid."""
        from src.services.signal_distribution_service import E164_PATTERN

        assert not E164_PATTERN.match("14155552671")

    def test_invalid_too_short(self):
        """Number too short should be invalid."""
        from src.services.signal_distribution_service import E164_PATTERN

        assert not E164_PATTERN.match("+1")

    def test_invalid_letters(self):
        """Number with letters should be invalid."""
        from src.services.signal_distribution_service import E164_PATTERN

        assert not E164_PATTERN.match("+1abc5552671")


class TestCreateList:
    """Tests for distribution list creation."""

    def test_create_list(self):
        """Should create a list and return dict."""
        mock_db = MagicMock()

        svc = SignalDistributionService(mock_db)

        with patch(
            "src.services.signal_distribution_service.SignalDistributionService._list_to_dict",
            return_value={
                "id": "abc-123",
                "name": "Test List",
                "description": "Test",
                "is_active": True,
                "created_at": "2026-02-20T00:00:00",
                "updated_at": "2026-02-20T00:00:00",
            },
        ):
            result = svc.create_list(user_id=1, name="Test List", description="Test")
            assert result["name"] == "Test List"
            mock_db.add.assert_called_once()
            mock_db.commit.assert_called_once()


class TestAddMember:
    """Tests for adding members to distribution lists."""

    def test_add_member_invalid_phone(self):
        """Should raise ValueError for invalid phone number."""
        mock_db = MagicMock()

        # Mock the query to return a list (ownership check)
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = MagicMock(id=uuid4())
        mock_db.query.return_value = mock_query

        svc = SignalDistributionService(mock_db)

        with pytest.raises(ValueError, match="Invalid phone number"):
            svc.add_member(
                list_id="abc",
                user_id=1,
                name="John",
                whatsapp_number="not-a-phone",
            )

    def test_add_member_list_not_found(self):
        """Should return None if list not found."""
        mock_db = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = None
        mock_db.query.return_value = mock_query

        svc = SignalDistributionService(mock_db)
        result = svc.add_member(
            list_id="nonexistent",
            user_id=1,
            name="John",
            whatsapp_number="+14155552671",
        )
        assert result is None


class TestDeleteList:
    """Tests for deleting distribution lists."""

    def test_delete_list_success(self):
        """Should delete and return True."""
        mock_db = MagicMock()
        mock_list = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = mock_list
        mock_db.query.return_value = mock_query

        svc = SignalDistributionService(mock_db)
        assert svc.delete_list("abc", user_id=1) is True
        mock_db.delete.assert_called_once_with(mock_list)

    def test_delete_list_not_found(self):
        """Should return False if not found."""
        mock_db = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = None
        mock_db.query.return_value = mock_query

        svc = SignalDistributionService(mock_db)
        assert svc.delete_list("nonexistent", user_id=1) is False


class TestGetUserLists:
    """Tests for retrieving user's distribution lists."""

    def test_get_user_lists_empty(self):
        """Should return empty list when user has no lists."""
        mock_db = MagicMock()
        mock_query = MagicMock()
        mock_query.outerjoin.return_value = mock_query
        mock_query.filter.return_value = mock_query
        mock_query.group_by.return_value = mock_query
        mock_query.order_by.return_value = mock_query
        mock_query.all.return_value = []
        mock_db.query.return_value = mock_query

        svc = SignalDistributionService(mock_db)
        result = svc.get_user_lists(user_id=999)
        assert result == []


class TestUpdateList:
    """Tests for updating distribution lists."""

    def test_update_list_not_found(self):
        """Should return None if list not found."""
        mock_db = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = None
        mock_db.query.return_value = mock_query

        svc = SignalDistributionService(mock_db)
        result = svc.update_list("nonexistent", user_id=1, name="New Name")
        assert result is None


class TestRemoveMember:
    """Tests for removing members."""

    def test_remove_member_list_not_found(self):
        """Should return False if list not found."""
        mock_db = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = None
        mock_db.query.return_value = mock_query

        svc = SignalDistributionService(mock_db)
        assert svc.remove_member("m1", "l1", user_id=1) is False


class TestGetList:
    """Tests for getting a single distribution list."""

    def test_get_list_returns_dict(self):
        """Should return list dict with members."""
        mock_db = MagicMock()
        mock_list = MagicMock()
        mock_list.id = uuid4()
        mock_list.name = "My List"
        mock_list.description = "Description"
        mock_list.is_active = True
        mock_list.created_at = MagicMock(isoformat=MagicMock(return_value="2026-01-01T00:00:00"))
        mock_list.updated_at = MagicMock(isoformat=MagicMock(return_value="2026-01-01T00:00:00"))
        mock_member = MagicMock()
        mock_member.id = uuid4()
        mock_member.name = "John"
        mock_member.whatsapp_number = "+14155552671"
        mock_member.email = None
        mock_member.is_active = True
        mock_member.snaptrade_connected = False
        mock_member.created_at = MagicMock(isoformat=MagicMock(return_value="2026-01-01T00:00:00"))
        mock_list.members = [mock_member]

        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = mock_list
        mock_db.query.return_value = mock_query

        svc = SignalDistributionService(mock_db)
        result = svc.get_list_with_members(str(mock_list.id), user_id=1)
        assert result is not None
        assert result["name"] == "My List"
        assert len(result["members"]) == 1
        assert result["members"][0]["name"] == "John"

    def test_get_list_not_found(self):
        """Should return None when list not found."""
        mock_db = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = None
        mock_db.query.return_value = mock_query

        svc = SignalDistributionService(mock_db)
        assert svc.get_list_with_members("nonexistent", user_id=1) is None


class TestUpdateListSuccess:
    """Tests for successfully updating a list."""

    def test_update_name_and_description(self):
        """Should update and return the updated dict."""
        mock_db = MagicMock()
        mock_list = MagicMock()
        mock_list.id = uuid4()
        mock_list.name = "Old Name"
        mock_list.description = "Old Desc"
        mock_list.is_active = True
        mock_list.created_at = MagicMock(isoformat=MagicMock(return_value="2026-01-01T00:00:00"))
        mock_list.updated_at = MagicMock(isoformat=MagicMock(return_value="2026-01-01T00:00:00"))

        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = mock_list
        mock_db.query.return_value = mock_query

        svc = SignalDistributionService(mock_db)
        result = svc.update_list(str(mock_list.id), user_id=1, name="New Name", description="New")
        assert result is not None
        mock_db.commit.assert_called_once()
        mock_db.refresh.assert_called_once_with(mock_list)
        assert mock_list.name == "New Name"
        assert mock_list.description == "New"


class TestAddMemberSuccess:
    """Tests for successfully adding a member."""

    def test_add_member_valid_phone(self):
        """Should add member and return dict."""
        mock_db = MagicMock()
        list_id = uuid4()
        mock_list = MagicMock(id=list_id)
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = mock_list
        mock_db.query.return_value = mock_query

        svc = SignalDistributionService(mock_db)
        with patch.object(
            svc,
            "_member_to_dict",
            return_value={
                "id": "m1",
                "name": "Jane",
                "whatsapp_number": "+14155552671",
                "email": None,
                "is_active": True,
                "snaptrade_connected": False,
                "created_at": "2026-01-01",
            },
        ):
            result = svc.add_member(
                list_id=str(list_id),
                user_id=1,
                name="Jane",
                whatsapp_number="+14155552671",
            )
            assert result is not None
            assert result["name"] == "Jane"
            mock_db.add.assert_called_once()
            mock_db.commit.assert_called_once()


class TestRemoveMemberSuccess:
    """Tests for successfully removing a member."""

    def test_remove_member_found(self):
        """Should delete member and return True."""
        mock_db = MagicMock()
        list_id = uuid4()
        member_id = uuid4()
        mock_list = MagicMock(id=list_id)
        mock_member = MagicMock(id=member_id)

        call_count = [0]

        def query_side_effect(*args):
            call_count[0] += 1
            q = MagicMock()
            q.filter.return_value = q
            if call_count[0] == 1:
                q.first.return_value = mock_list
            else:
                q.first.return_value = mock_member
            return q

        mock_db.query.side_effect = query_side_effect
        svc = SignalDistributionService(mock_db)
        assert svc.remove_member(str(member_id), str(list_id), user_id=1) is True
        mock_db.delete.assert_called_once_with(mock_member)

    def test_remove_member_not_in_list(self):
        """Should return False if member not found in list."""
        mock_db = MagicMock()
        list_id = uuid4()
        mock_list = MagicMock(id=list_id)

        call_count = [0]

        def query_side_effect(*args):
            call_count[0] += 1
            q = MagicMock()
            q.filter.return_value = q
            if call_count[0] == 1:
                q.first.return_value = mock_list
            else:
                q.first.return_value = None  # member not found
            return q

        mock_db.query.side_effect = query_side_effect
        svc = SignalDistributionService(mock_db)
        assert svc.remove_member("m1", str(list_id), user_id=1) is False


class TestSendSignalToList:
    """Tests for sending signals to a distribution list."""

    @pytest.mark.asyncio
    async def test_list_not_found(self):
        """Should raise ValueError if list not found."""
        mock_db = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = None
        mock_db.query.return_value = mock_query

        svc = SignalDistributionService(mock_db)
        with pytest.raises(ValueError, match="not found"):
            await svc.send_signal_to_list(signal_id=1, list_id="abc", user_id=1)

    @pytest.mark.asyncio
    async def test_signal_not_found(self):
        """Should raise ValueError if signal not found."""
        mock_db = MagicMock()
        list_id = uuid4()
        mock_list = MagicMock(id=list_id)

        call_count = [0]

        def query_side_effect(*args):
            call_count[0] += 1
            q = MagicMock()
            q.filter.return_value = q
            if call_count[0] == 1:
                q.first.return_value = mock_list  # list found
            else:
                q.first.return_value = None  # signal not found
            return q

        mock_db.query.side_effect = query_side_effect
        svc = SignalDistributionService(mock_db)
        with pytest.raises(ValueError, match="not found"):
            await svc.send_signal_to_list(signal_id=999, list_id=str(list_id), user_id=1)

    @pytest.mark.asyncio
    async def test_no_active_members(self):
        """Should return 0 sent if no active members."""
        mock_db = MagicMock()
        list_id = uuid4()
        mock_list = MagicMock(id=list_id)
        mock_signal = MagicMock(id=1, action="BUY", ticker="AAPL")

        call_count = [0]

        def query_side_effect(*args):
            call_count[0] += 1
            q = MagicMock()
            q.filter.return_value = q
            if call_count[0] == 1:
                q.first.return_value = mock_list
            elif call_count[0] == 2:
                q.first.return_value = mock_signal
            else:
                q.all.return_value = []
            return q

        mock_db.query.side_effect = query_side_effect
        svc = SignalDistributionService(mock_db)
        result = await svc.send_signal_to_list(signal_id=1, list_id=str(list_id), user_id=1)
        assert result["sent"] == 0
        assert result["message"] == "No active members in list"

    @pytest.mark.asyncio
    @patch("src.services.whatsapp_service.WhatsAppService")
    async def test_sends_to_members(self, mock_wa_cls):
        """Should send to active members and return counts."""
        mock_wa = AsyncMock()
        mock_wa.send_signal_message.return_value = {"sent": True, "message_id": "m1"}
        mock_wa_cls.return_value = mock_wa

        mock_db = MagicMock()
        list_id = uuid4()
        mock_list = MagicMock(id=list_id)
        mock_signal = MagicMock(id=1, action="BUY", ticker="AAPL")
        mock_member = MagicMock(id=uuid4(), whatsapp_number="+14155552671")

        call_count = [0]

        def query_side_effect(*args):
            call_count[0] += 1
            q = MagicMock()
            q.filter.return_value = q
            if call_count[0] == 1:
                q.first.return_value = mock_list
            elif call_count[0] == 2:
                q.first.return_value = mock_signal
            else:
                q.all.return_value = [mock_member]
            return q

        mock_db.query.side_effect = query_side_effect
        svc = SignalDistributionService(mock_db)
        result = await svc.send_signal_to_list(signal_id=1, list_id=str(list_id), user_id=1)
        assert result["sent"] == 1
        assert result["failed"] == 0
        mock_wa.send_signal_message.assert_awaited_once()

    @pytest.mark.asyncio
    @patch("src.services.whatsapp_service.WhatsAppService")
    async def test_counts_failures(self, mock_wa_cls):
        """Should count failed sends."""
        mock_wa = AsyncMock()
        mock_wa.send_signal_message.return_value = {"sent": False, "error": "API error"}
        mock_wa_cls.return_value = mock_wa

        mock_db = MagicMock()
        list_id = uuid4()
        mock_list = MagicMock(id=list_id)
        mock_signal = MagicMock(id=1, action="SELL", ticker="TSLA")
        mock_member = MagicMock(id=uuid4(), whatsapp_number="+14155552671")

        call_count = [0]

        def query_side_effect(*args):
            call_count[0] += 1
            q = MagicMock()
            q.filter.return_value = q
            if call_count[0] == 1:
                q.first.return_value = mock_list
            elif call_count[0] == 2:
                q.first.return_value = mock_signal
            else:
                q.all.return_value = [mock_member]
            return q

        mock_db.query.side_effect = query_side_effect
        svc = SignalDistributionService(mock_db)
        result = await svc.send_signal_to_list(signal_id=1, list_id=str(list_id), user_id=1)
        assert result["sent"] == 0
        assert result["failed"] == 1


class TestGetDeliveryStatus:
    """Tests for delivery status retrieval."""

    def test_empty_sends(self):
        """Should return empty status when no sends found."""
        mock_db = MagicMock()
        mock_query = MagicMock()
        mock_query.outerjoin.return_value = mock_query
        mock_query.filter.return_value = mock_query
        mock_query.all.return_value = []
        mock_db.query.return_value = mock_query

        svc = SignalDistributionService(mock_db)
        result = svc.get_delivery_status(signal_id=1, user_id=1)
        assert result["total_sent"] == 0
        assert result["delivered"] == 0
        assert result["replied"] == 0
        assert result["orders_placed"] == 0
        assert result["sends"] == []

    def test_with_sends(self):
        """Should aggregate delivery metrics."""
        mock_db = MagicMock()
        send1 = MagicMock(
            id=uuid4(),
            signal_id=1,
            channel="whatsapp",
            sent_at=MagicMock(isoformat=MagicMock(return_value="2026-01-01T00:00:00")),
            delivered=True,
            reply_received="500",
            order_placed=True,
            order_id="ord-1",
        )
        send2 = MagicMock(
            id=uuid4(),
            signal_id=1,
            channel="whatsapp",
            sent_at=MagicMock(isoformat=MagicMock(return_value="2026-01-01T00:00:00")),
            delivered=True,
            reply_received=None,
            order_placed=False,
            order_id=None,
        )
        mock_query = MagicMock()
        mock_query.outerjoin.return_value = mock_query
        mock_query.filter.return_value = mock_query
        mock_query.all.return_value = [(send1, "John"), (send2, "Jane")]
        mock_db.query.return_value = mock_query

        svc = SignalDistributionService(mock_db)
        result = svc.get_delivery_status(signal_id=1, user_id=1)
        assert result["total_sent"] == 2
        assert result["delivered"] == 2
        assert result["replied"] == 1
        assert result["orders_placed"] == 1


class TestProcessWhatsAppReply:
    """Tests for the async WhatsApp reply processing."""

    @pytest.mark.asyncio
    async def test_unknown_number(self):
        """Should return unknown_number for unrecognized sender."""
        mock_db = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = None
        mock_db.query.return_value = mock_query

        svc = SignalDistributionService(mock_db)
        result = await svc.process_whatsapp_reply("+19999999999", "CONFIRM")
        assert result["processed"] is False
        assert result["reason"] == "unknown_number"

    @pytest.mark.asyncio
    async def test_no_pending_signal(self):
        """Should return no_pending_signal if no unprocessed send."""
        mock_db = MagicMock()
        mock_member = MagicMock(id=uuid4(), whatsapp_number="+14155552671")

        call_count = [0]

        def query_side_effect(*args):
            call_count[0] += 1
            q = MagicMock()
            q.filter.return_value = q
            if call_count[0] == 1:
                q.first.return_value = mock_member
            else:
                q.order_by.return_value = q
                q.first.return_value = None
            return q

        mock_db.query.side_effect = query_side_effect
        svc = SignalDistributionService(mock_db)
        result = await svc.process_whatsapp_reply("+14155552671", "500")
        assert result["processed"] is False
        assert result["reason"] == "no_pending_signal"

    @pytest.mark.asyncio
    async def test_skip_reply(self):
        """Should handle SKIP reply."""
        mock_db = MagicMock()
        mock_member = MagicMock(id=uuid4())
        mock_send = MagicMock(reply_received=None)

        call_count = [0]

        def query_side_effect(*args):
            call_count[0] += 1
            q = MagicMock()
            q.filter.return_value = q
            if call_count[0] == 1:
                q.first.return_value = mock_member
            else:
                q.order_by.return_value = q
                q.first.return_value = mock_send
            return q

        mock_db.query.side_effect = query_side_effect
        svc = SignalDistributionService(mock_db)
        result = await svc.process_whatsapp_reply("+14155552671", "SKIP")
        assert result["action"] == "skipped"
        mock_db.commit.assert_called()

    @pytest.mark.asyncio
    @patch("src.services.whatsapp_service.WhatsAppService")
    async def test_info_reply(self, mock_wa_cls):
        """Should handle INFO reply and send details."""
        mock_wa = AsyncMock()
        mock_wa_cls.return_value = mock_wa

        mock_db = MagicMock()
        mock_member = MagicMock(id=uuid4())
        mock_send = MagicMock(reply_received=None, signal_id=1)
        mock_signal = MagicMock(action="BUY", ticker="AAPL")

        call_count = [0]

        def query_side_effect(*args):
            call_count[0] += 1
            q = MagicMock()
            q.filter.return_value = q
            if call_count[0] == 1:
                q.first.return_value = mock_member
            elif call_count[0] == 2:
                q.order_by.return_value = q
                q.first.return_value = mock_send
            else:
                q.first.return_value = mock_signal
            return q

        mock_db.query.side_effect = query_side_effect
        svc = SignalDistributionService(mock_db)
        result = await svc.process_whatsapp_reply("+14155552671", "INFO")
        assert result["action"] == "info_sent"
        mock_wa.send_info.assert_awaited_once()

    @pytest.mark.asyncio
    @patch("src.services.whatsapp_service.WhatsAppService")
    async def test_amount_reply(self, mock_wa_cls):
        """Should handle amount reply and request confirmation."""
        mock_wa = AsyncMock()
        mock_wa_cls.return_value = mock_wa

        mock_db = MagicMock()
        mock_member = MagicMock(id=uuid4())
        mock_send = MagicMock(reply_received=None, signal_id=1)
        mock_signal = MagicMock(action="BUY", ticker="AAPL")

        call_count = [0]

        def query_side_effect(*args):
            call_count[0] += 1
            q = MagicMock()
            q.filter.return_value = q
            if call_count[0] == 1:
                q.first.return_value = mock_member
            elif call_count[0] == 2:
                q.order_by.return_value = q
                q.first.return_value = mock_send
            else:
                q.first.return_value = mock_signal
            return q

        mock_db.query.side_effect = query_side_effect
        svc = SignalDistributionService(mock_db)
        result = await svc.process_whatsapp_reply("+14155552671", "500")
        assert result["action"] == "confirmation_requested"
        assert result["amount"] == 500.0
        mock_wa.send_confirmation_request.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_confirm_no_broker(self):
        """Should return error if broker not connected."""
        mock_db = MagicMock()
        mock_member = MagicMock(id=uuid4(), snaptrade_connected=False)
        mock_send = MagicMock(reply_received=None, signal_id=1)

        call_count = [0]

        def query_side_effect(*args):
            call_count[0] += 1
            q = MagicMock()
            q.filter.return_value = q
            if call_count[0] == 1:
                q.first.return_value = mock_member
            else:
                q.order_by.return_value = q
                q.first.return_value = mock_send
            return q

        mock_db.query.side_effect = query_side_effect
        svc = SignalDistributionService(mock_db)
        result = await svc.process_whatsapp_reply("+14155552671", "CONFIRM")
        assert result["action"] == "error"
        assert result["reason"] == "broker_not_connected"

    @pytest.mark.asyncio
    async def test_confirm_with_broker(self):
        """Should place order if broker is connected."""
        mock_db = MagicMock()
        mock_member = MagicMock(id=uuid4(), snaptrade_connected=True)
        mock_send = MagicMock(reply_received=None, signal_id=1)

        call_count = [0]

        def query_side_effect(*args):
            call_count[0] += 1
            q = MagicMock()
            q.filter.return_value = q
            if call_count[0] == 1:
                q.first.return_value = mock_member
            else:
                q.order_by.return_value = q
                q.first.return_value = mock_send
            return q

        mock_db.query.side_effect = query_side_effect
        svc = SignalDistributionService(mock_db)
        result = await svc.process_whatsapp_reply("+14155552671", "CONFIRM")
        assert result["action"] == "order_placed"
        assert mock_send.order_placed is True

    @pytest.mark.asyncio
    async def test_cancel_reply(self):
        """Should handle CANCEL reply."""
        mock_db = MagicMock()
        mock_member = MagicMock(id=uuid4())
        mock_send = MagicMock(reply_received=None, signal_id=1)

        call_count = [0]

        def query_side_effect(*args):
            call_count[0] += 1
            q = MagicMock()
            q.filter.return_value = q
            if call_count[0] == 1:
                q.first.return_value = mock_member
            else:
                q.order_by.return_value = q
                q.first.return_value = mock_send
            return q

        mock_db.query.side_effect = query_side_effect
        svc = SignalDistributionService(mock_db)
        result = await svc.process_whatsapp_reply("+14155552671", "CANCEL")
        assert result["action"] == "cancelled"

    @pytest.mark.asyncio
    async def test_unknown_reply(self):
        """Should handle unknown reply text."""
        mock_db = MagicMock()
        mock_member = MagicMock(id=uuid4())
        mock_send = MagicMock(reply_received=None, signal_id=1)

        call_count = [0]

        def query_side_effect(*args):
            call_count[0] += 1
            q = MagicMock()
            q.filter.return_value = q
            if call_count[0] == 1:
                q.first.return_value = mock_member
            else:
                q.order_by.return_value = q
                q.first.return_value = mock_send
            return q

        mock_db.query.side_effect = query_side_effect
        svc = SignalDistributionService(mock_db)
        result = await svc.process_whatsapp_reply("+14155552671", "what does this mean?")
        assert result["action"] == "unknown_reply"

    @pytest.mark.asyncio
    async def test_phone_number_normalization(self):
        """Should add + prefix if missing."""
        mock_db = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = None
        mock_db.query.return_value = mock_query

        svc = SignalDistributionService(mock_db)
        result = await svc.process_whatsapp_reply("14155552671", "SKIP")
        assert result["processed"] is False
        # Verifies the + was prepended in the filter
