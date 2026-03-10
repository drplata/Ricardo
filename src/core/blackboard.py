"""
Blackboard Pattern Implementation

Thread-safe shared state for multi-agent communication.
Provides a centralized data store for analysis workflows.
"""

import threading
from copy import deepcopy
from typing import Any


class Blackboard:
    """
    Thread-safe blackboard for multi-agent coordination.

    All operations are protected by a lock to prevent race conditions
    when multiple agents read/write simultaneously.
    """

    def __init__(self):
        self._state: dict[str, Any] = {}
        self._lock = threading.RLock()  # Reentrant lock for nested calls

    def set(self, key: str, value: Any) -> None:
        """Thread-safe set operation."""
        with self._lock:
            self._state[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        """Thread-safe get operation with optional default."""
        with self._lock:
            return self._state.get(key, default)

    def clear(self) -> None:
        """Thread-safe clear operation."""
        with self._lock:
            self._state.clear()

    def update(self, updates: dict[str, Any]) -> None:
        """Thread-safe bulk update operation."""
        with self._lock:
            self._state.update(updates)

    def get_all(self) -> dict[str, Any]:
        """Thread-safe copy of all state."""
        with self._lock:
            return deepcopy(self._state)

    def delete(self, key: str) -> bool:
        """Thread-safe delete operation. Returns True if key existed."""
        with self._lock:
            if key in self._state:
                del self._state[key]
                return True
            return False

    def has(self, key: str) -> bool:
        """Thread-safe existence check."""
        with self._lock:
            return key in self._state

    def keys(self) -> list:
        """Thread-safe list of keys."""
        with self._lock:
            return list(self._state.keys())
