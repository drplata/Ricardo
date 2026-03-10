"""Tests for src/core/blackboard.py — thread-safe shared state.

Tests cover all 8 public methods + thread safety via concurrent access.
"""

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from src.core.blackboard import Blackboard

# ============================================================================
# Basic operations
# ============================================================================


class TestBlackboardSetGet:
    def test_set_and_get(self):
        bb = Blackboard()
        bb.set("key", "value")
        assert bb.get("key") == "value"

    def test_get_missing_returns_none(self):
        bb = Blackboard()
        assert bb.get("missing") is None

    def test_get_missing_returns_default(self):
        bb = Blackboard()
        assert bb.get("missing", "default") == "default"

    @pytest.mark.parametrize(
        "value",
        [
            42,
            3.14,
            "hello",
            True,
            False,
            None,
            [1, 2, 3],
            {"a": 1},
            (1, 2),
            {1, 2, 3},
        ],
    )
    def test_set_various_types(self, value):
        bb = Blackboard()
        bb.set("key", value)
        assert bb.get("key") == value

    def test_overwrite_value(self):
        bb = Blackboard()
        bb.set("key", "v1")
        bb.set("key", "v2")
        assert bb.get("key") == "v2"

    def test_multiple_keys(self):
        bb = Blackboard()
        for i in range(100):
            bb.set(f"key_{i}", i)
        for i in range(100):
            assert bb.get(f"key_{i}") == i

    def test_empty_string_key(self):
        bb = Blackboard()
        bb.set("", "empty_key")
        assert bb.get("") == "empty_key"

    def test_large_value(self):
        bb = Blackboard()
        large = "x" * 1_000_000
        bb.set("big", large)
        assert bb.get("big") == large


class TestBlackboardClear:
    def test_clear_removes_all(self):
        bb = Blackboard()
        bb.set("a", 1)
        bb.set("b", 2)
        bb.clear()
        assert bb.get("a") is None
        assert bb.get("b") is None

    def test_clear_on_empty(self):
        bb = Blackboard()
        bb.clear()  # Should not raise

    def test_clear_then_set(self):
        bb = Blackboard()
        bb.set("a", 1)
        bb.clear()
        bb.set("a", 2)
        assert bb.get("a") == 2


class TestBlackboardUpdate:
    def test_update_adds_multiple(self):
        bb = Blackboard()
        bb.update({"a": 1, "b": 2, "c": 3})
        assert bb.get("a") == 1
        assert bb.get("b") == 2
        assert bb.get("c") == 3

    def test_update_overwrites(self):
        bb = Blackboard()
        bb.set("a", "old")
        bb.update({"a": "new"})
        assert bb.get("a") == "new"

    def test_update_empty_dict(self):
        bb = Blackboard()
        bb.set("a", 1)
        bb.update({})
        assert bb.get("a") == 1

    def test_update_preserves_existing(self):
        bb = Blackboard()
        bb.set("existing", "keep")
        bb.update({"new": "added"})
        assert bb.get("existing") == "keep"
        assert bb.get("new") == "added"


class TestBlackboardGetAll:
    def test_get_all_empty(self):
        bb = Blackboard()
        assert bb.get_all() == {}

    def test_get_all_returns_copy(self):
        bb = Blackboard()
        bb.set("a", [1, 2, 3])
        snapshot = bb.get_all()
        snapshot["a"].append(4)
        # Original should be unmodified (deep copy)
        assert bb.get("a") == [1, 2, 3]

    def test_get_all_contains_all_keys(self):
        bb = Blackboard()
        bb.update({"x": 10, "y": 20, "z": 30})
        result = bb.get_all()
        assert set(result.keys()) == {"x", "y", "z"}


class TestBlackboardDelete:
    def test_delete_existing(self):
        bb = Blackboard()
        bb.set("key", "value")
        result = bb.delete("key")
        assert result is True
        assert bb.get("key") is None

    def test_delete_missing(self):
        bb = Blackboard()
        result = bb.delete("nonexistent")
        assert result is False

    def test_delete_returns_false_after_clear(self):
        bb = Blackboard()
        bb.set("key", "value")
        bb.clear()
        assert bb.delete("key") is False


class TestBlackboardHas:
    def test_has_existing(self):
        bb = Blackboard()
        bb.set("key", "value")
        assert bb.has("key") is True

    def test_has_missing(self):
        bb = Blackboard()
        assert bb.has("missing") is False

    def test_has_after_delete(self):
        bb = Blackboard()
        bb.set("key", "value")
        bb.delete("key")
        assert bb.has("key") is False

    def test_has_with_none_value(self):
        bb = Blackboard()
        bb.set("key", None)
        assert bb.has("key") is True


class TestBlackboardKeys:
    def test_keys_empty(self):
        bb = Blackboard()
        assert bb.keys() == []

    def test_keys_returns_list(self):
        bb = Blackboard()
        bb.set("a", 1)
        bb.set("b", 2)
        keys = bb.keys()
        assert isinstance(keys, list)
        assert set(keys) == {"a", "b"}

    def test_keys_returns_copy(self):
        bb = Blackboard()
        bb.set("a", 1)
        keys = bb.keys()
        keys.append("fake")
        assert "fake" not in bb.keys()


# ============================================================================
# Thread safety
# ============================================================================


class TestBlackboardThreadSafety:
    @pytest.mark.timeout(10)
    def test_concurrent_writes(self):
        bb = Blackboard()
        n_threads = 50
        n_ops = 100

        def writer(thread_id):
            for i in range(n_ops):
                bb.set(f"thread_{thread_id}_key_{i}", thread_id * 1000 + i)

        with ThreadPoolExecutor(max_workers=n_threads) as pool:
            futures = [pool.submit(writer, t) for t in range(n_threads)]
            for f in futures:
                f.result()

        # Verify all writes landed
        for t in range(n_threads):
            for i in range(n_ops):
                assert bb.get(f"thread_{t}_key_{i}") == t * 1000 + i

    @pytest.mark.timeout(10)
    def test_concurrent_read_write(self):
        bb = Blackboard()
        bb.set("counter", 0)
        errors = []

        def reader():
            for _ in range(200):
                val = bb.get("counter")
                if val is not None and not isinstance(val, int):
                    errors.append(f"Unexpected type: {type(val)}")

        def writer():
            for i in range(200):
                bb.set("counter", i)

        threads = [
            threading.Thread(target=reader),
            threading.Thread(target=writer),
            threading.Thread(target=reader),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)

        assert len(errors) == 0

    @pytest.mark.timeout(10)
    def test_concurrent_clear(self):
        bb = Blackboard()

        def writer():
            for i in range(100):
                bb.set(f"key_{i}", i)

        def clearer():
            for _ in range(50):
                bb.clear()

        threads = [
            threading.Thread(target=writer),
            threading.Thread(target=clearer),
            threading.Thread(target=writer),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)

        # No crash — that's the test. State may be anything.

    @pytest.mark.timeout(10)
    def test_concurrent_update_and_get_all(self):
        bb = Blackboard()

        def updater():
            for i in range(100):
                bb.update({f"u_{i}": i})

        def snapshot_reader():
            for _ in range(100):
                result = bb.get_all()
                assert isinstance(result, dict)

        threads = [
            threading.Thread(target=updater),
            threading.Thread(target=snapshot_reader),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)

    @pytest.mark.timeout(10)
    def test_concurrent_has_and_delete(self):
        bb = Blackboard()
        for i in range(100):
            bb.set(f"key_{i}", i)

        def deleter():
            for i in range(100):
                bb.delete(f"key_{i}")

        def checker():
            for i in range(100):
                bb.has(f"key_{i}")  # Should not crash

        threads = [
            threading.Thread(target=deleter),
            threading.Thread(target=checker),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)
