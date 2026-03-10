"""SnapTrade API authentication utilities.

Implements the official SnapTrade signature algorithm as documented in
the SnapTrade Python SDK (snaptrade_client/request_after_hook.py):

    sig_object = {"content": body_or_null, "path": api_path, "query": query_string}
    sig_content = json.dumps(sig_object, separators=(",", ":"), sort_keys=True)
    signature = base64(HMAC-SHA256(consumer_key, sig_content))

Auth placement per SDK (configuration.py):
    - clientId  → query parameter
    - timestamp → query parameter
    - Signature → HTTP header
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from base64 import b64encode
from urllib.parse import urlencode


def compute_snaptrade_signature(
    consumer_key: str,
    api_path: str,
    query_params: dict[str, str],
    body: dict | None = None,
) -> str:
    """Compute the SnapTrade HMAC-SHA256 request signature.

    Matches the algorithm in
    ``snaptrade_client.request_after_hook.compute_request_signature``.

    Args:
        consumer_key: SnapTrade consumer (secret) key.
        api_path: Full API path starting with ``/api/v1``,
                  e.g. ``"/api/v1/snapTrade/registerUser"``.
        query_params: All query parameters that will be sent on the request
                      (clientId, timestamp, userId, userSecret …).
        body: JSON request body dict, or *None* for GET / empty-body requests.
              An empty dict ``{}`` is treated as *None*.

    Returns:
        Base64-encoded HMAC-SHA256 signature string.
    """
    query_string = urlencode(query_params)
    content = body if body and body != {} else None
    sig_object = {
        "content": content,
        "path": api_path,
        "query": query_string,
    }
    sig_content = json.dumps(sig_object, separators=(",", ":"), sort_keys=True)
    sig_digest = hmac.new(consumer_key.encode(), sig_content.encode(), hashlib.sha256).digest()
    return b64encode(sig_digest).decode()


def snaptrade_request_auth(
    client_id: str,
    consumer_key: str,
    api_path: str,
    extra_params: dict[str, str] | None = None,
    body: dict | None = None,
) -> tuple[dict[str, str], dict[str, str]]:
    """Build SnapTrade auth headers **and** query params for a single request.

    Args:
        client_id: SnapTrade client ID (``SNAPTRADE_CLIENT_ID``).
        consumer_key: SnapTrade consumer / secret key
                      (``SNAPTRADE_CONSUMER_KEY``).
        api_path: Full API path, e.g. ``"/api/v1/snapTrade/registerUser"``.
        extra_params: Additional query params (``userId``, ``userSecret``, …).
        body: JSON body dict, or *None*.

    Returns:
        ``(headers, query_params)`` tuple.

        * ``headers`` – includes ``Content-Type`` and ``Signature``.
        * ``query_params`` – includes ``clientId``, ``timestamp`` and any
          *extra_params*.
    """
    timestamp = str(int(time.time()))

    # Build the full query-params dict (clientId + timestamp + extras)
    params: dict[str, str] = {"clientId": client_id, "timestamp": timestamp}
    if extra_params:
        params.update(extra_params)

    # Compute signature over the *full* query-string + path + body
    signature = compute_snaptrade_signature(consumer_key, api_path, params, body)

    headers = {
        "Content-Type": "application/json",
        "Signature": signature,
    }

    return headers, params
