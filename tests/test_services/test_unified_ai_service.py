"""Tests for circuit breaker and AIResult from src/services/unified_ai_service.py"""

import time

from src.services.unified_ai_service import AIResult, CircuitBreaker, CircuitState


class TestCircuitState:
    def test_values(self):
        assert CircuitState.CLOSED.value == "closed"
        assert CircuitState.OPEN.value == "open"
        assert CircuitState.HALF_OPEN.value == "half_open"


class TestCircuitBreaker:
    def test_init(self):
        cb = CircuitBreaker(name="claude")
        assert cb.state == CircuitState.CLOSED
        assert cb.failure_count == 0

    def test_closed_can_execute(self):
        cb = CircuitBreaker(name="claude")
        ok, msg = cb.can_execute()
        assert ok is True
        assert msg == ""

    def test_record_success_resets_in_half_open(self):
        """Success in HALF_OPEN resets failures and transitions to CLOSED."""
        cb = CircuitBreaker(name="claude", failure_threshold=2, reset_timeout=0)
        # Drive to OPEN
        cb.record_failure("e1")
        cb.record_failure("e2")
        assert cb.state == CircuitState.OPEN
        # Simulate cooldown expiry, transition to HALF_OPEN
        cb.last_failure_time = time.time() - 1
        cb.can_execute()
        assert cb.state == CircuitState.HALF_OPEN
        # Success in HALF_OPEN resets failures and closes
        cb.record_success()
        assert cb.failure_count == 0
        assert cb.state == CircuitState.CLOSED

    def test_failure_opens_circuit(self):
        cb = CircuitBreaker(name="claude", failure_threshold=3)
        for _ in range(3):
            cb.record_failure("error")
        assert cb.state == CircuitState.OPEN

    def test_open_rejects_requests(self):
        cb = CircuitBreaker(name="claude", failure_threshold=2)
        cb.record_failure("e1")
        cb.record_failure("e2")
        ok, msg = cb.can_execute()
        assert ok is False
        assert "OPEN" in msg

    def test_recovery_after_timeout(self):
        cb = CircuitBreaker(name="claude", failure_threshold=1, reset_timeout=1)
        cb.record_failure("e1")
        assert cb.state == CircuitState.OPEN
        # Simulate time passage (last_failure_time is a float from time.time())
        cb.last_failure_time = time.time() - 2
        ok, _ = cb.can_execute()
        assert ok is True
        assert cb.state == CircuitState.HALF_OPEN

    def test_half_open_limits_calls(self):
        cb = CircuitBreaker(
            name="claude", failure_threshold=1, reset_timeout=0, half_open_max_calls=1
        )
        cb.record_failure("e1")
        cb.last_failure_time = time.time() - 1
        # First call: transitions OPEN -> HALF_OPEN, returns True (transition call)
        ok1, _ = cb.can_execute()
        assert ok1 is True
        assert cb.state == CircuitState.HALF_OPEN
        # Second call: enters HALF_OPEN, half_open_calls < 1, allows
        ok2, _ = cb.can_execute()
        assert ok2 is True
        # Third call: half_open_calls == 1 == max, rejected
        ok3, msg3 = cb.can_execute()
        assert ok3 is False
        assert "HALF_OPEN" in msg3

    def test_half_open_success_closes(self):
        cb = CircuitBreaker(name="claude", failure_threshold=1, reset_timeout=0)
        cb.record_failure("e1")
        cb.last_failure_time = time.time() - 1
        cb.can_execute()  # Transitions to HALF_OPEN
        cb.record_success()
        assert cb.state == CircuitState.CLOSED

    def test_half_open_failure_reopens(self):
        cb = CircuitBreaker(name="claude", failure_threshold=1, reset_timeout=0)
        cb.record_failure("e1")
        cb.last_failure_time = time.time() - 1
        cb.can_execute()
        cb.record_failure("e2")
        assert cb.state == CircuitState.OPEN

    def test_backward_compat_properties(self):
        """Verify backward-compatibility aliases work."""
        cb = CircuitBreaker(name="test", failure_threshold=5, reset_timeout=30)
        assert cb.failure_count == 0  # property alias for failures
        assert cb.recovery_timeout == 30  # property alias for reset_timeout
        cb.failures = 3
        assert cb.failure_count == 3


class TestAIResult:
    def test_success(self):
        r = AIResult(success=True, content="test response", model="claude-4")
        assert r.success is True
        assert r.error is None

    def test_failure(self):
        r = AIResult(success=False, error="timeout")
        assert r.success is False
        assert r.error == "timeout"

    def test_metrics(self):
        r = AIResult(
            success=True,
            latency_ms=150,
            input_tokens=100,
            output_tokens=200,
            total_tokens=300,
            estimated_cost_usd=0.01,
        )
        assert r.total_tokens == 300
        assert r.estimated_cost_usd == 0.01
