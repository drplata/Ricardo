"""
FinBERT Sentiment Analysis Service

Uses the ProsusAI/finbert model via the HuggingFace Inference API
for finance-specific sentiment classification. Falls back to TextBlob
when the API is unavailable.

Model: ProsusAI/finbert — fine-tuned BERT on financial text
Labels: positive, negative, neutral (with confidence scores)
"""

import logging
import time

import httpx

from src.config.settings import config

logger = logging.getLogger(__name__)

HF_INFERENCE_URL = "https://api-inference.huggingface.co/models/ProsusAI/finbert"

# Maximum text length for the model (FinBERT has 512-token limit).
# We truncate at ~1500 chars to stay safely within token limits.
_MAX_TEXT_LENGTH = 1500

# Rate-limit retry configuration
_MAX_RETRIES = 2
_RETRY_DELAY_SECONDS = 3.0


class FinBertResult:
    """Single text sentiment result from FinBERT."""

    __slots__ = ("label", "score", "confidence", "raw_scores")

    def __init__(
        self,
        label: str,
        score: float,
        confidence: float,
        raw_scores: dict[str, float],
    ):
        self.label = label  # "positive", "negative", "neutral"
        self.score = score  # Mapped to [-1, 1] range
        self.confidence = confidence  # Winning class probability (0-1)
        self.raw_scores = raw_scores  # All class probabilities


class FinBertService:
    """
    Finance-specific sentiment analysis via HuggingFace Inference API.

    Uses ProsusAI/finbert for 3-class financial sentiment classification.
    Falls back gracefully when the API is unavailable or unconfigured.
    """

    def __init__(self, api_token: str | None = None, timeout: float = 15.0):
        self._api_token = api_token or config.HF_TOKEN
        self._timeout = timeout
        self._available: bool | None = None  # Lazy — checked on first call
        self._last_failure: float = 0.0
        # Circuit breaker: skip API calls for 60s after a failure
        self._cooldown_seconds = 60.0

    @property
    def is_configured(self) -> bool:
        """Check if HF token is available."""
        return bool(self._api_token)

    def _should_skip(self) -> bool:
        """Circuit breaker — skip if we recently failed."""
        if self._last_failure == 0.0:
            return False
        return (time.time() - self._last_failure) < self._cooldown_seconds

    def _record_failure(self) -> None:
        self._last_failure = time.time()
        self._available = False

    def _record_success(self) -> None:
        self._last_failure = 0.0
        self._available = True

    def analyze_text(self, text: str) -> FinBertResult | None:
        """
        Classify a single text using FinBERT.

        Args:
            text: Financial text to analyze (truncated to ~1500 chars)

        Returns:
            FinBertResult or None if the API is unavailable
        """
        if not self.is_configured or self._should_skip():
            return None

        truncated = text[:_MAX_TEXT_LENGTH] if len(text) > _MAX_TEXT_LENGTH else text
        if not truncated.strip():
            return None

        headers = {"Authorization": f"Bearer {self._api_token}"}
        payload = {"inputs": truncated, "options": {"wait_for_model": True}}

        for attempt in range(_MAX_RETRIES + 1):
            try:
                response = httpx.post(
                    HF_INFERENCE_URL,
                    json=payload,
                    headers=headers,
                    timeout=self._timeout,
                )

                if response.status_code == 503:
                    # Model loading — wait and retry
                    logger.info("FinBERT model loading, retrying...")
                    time.sleep(_RETRY_DELAY_SECONDS * (attempt + 1))
                    continue

                if response.status_code == 429:
                    logger.warning("FinBERT rate limited")
                    self._record_failure()
                    return None

                if response.status_code != 200:
                    logger.warning(
                        "FinBERT API error %d: %s",
                        response.status_code,
                        response.text[:200],
                    )
                    self._record_failure()
                    return None

                data = response.json()
                result = self._parse_response(data)
                if result:
                    self._record_success()
                return result

            except httpx.TimeoutException:
                logger.warning("FinBERT API timeout (attempt %d)", attempt + 1)
                continue
            except Exception as e:
                logger.warning("FinBERT API error: %s", e)
                self._record_failure()
                return None

        self._record_failure()
        return None

    def analyze_batch(self, texts: list[str]) -> list[FinBertResult | None]:
        """
        Classify multiple texts. Uses HF batch inference when possible.

        Args:
            texts: List of financial texts

        Returns:
            List of FinBertResult (or None for failed items)
        """
        if not self.is_configured or self._should_skip() or not texts:
            return [None] * len(texts)

        truncated = [t[:_MAX_TEXT_LENGTH] if len(t) > _MAX_TEXT_LENGTH else t for t in texts]

        headers = {"Authorization": f"Bearer {self._api_token}"}
        payload = {"inputs": truncated, "options": {"wait_for_model": True}}

        try:
            response = httpx.post(
                HF_INFERENCE_URL,
                json=payload,
                headers=headers,
                timeout=self._timeout + 10,  # Extra time for batch
            )

            if response.status_code != 200:
                logger.warning("FinBERT batch error %d", response.status_code)
                self._record_failure()
                return [None] * len(texts)

            data = response.json()
            self._record_success()

            # Batch response: list of list of label-score dicts
            results: list[FinBertResult | None] = []
            for item_scores in data:
                results.append(self._parse_response([item_scores]))
            return results

        except Exception as e:
            logger.warning("FinBERT batch error: %s", e)
            self._record_failure()
            return [None] * len(texts)

    @staticmethod
    def _parse_response(data: list) -> FinBertResult | None:
        """
        Parse HF Inference API response into FinBertResult.

        HF returns: [[{"label": "positive", "score": 0.95}, ...]]
        """
        try:
            # Unwrap outer list if nested
            scores = data[0] if data and isinstance(data[0], list) else data
            if not scores:
                return None

            raw_scores: dict[str, float] = {}
            best_label = "neutral"
            best_score = 0.0

            for item in scores:
                label = item["label"].lower()
                prob = item["score"]
                raw_scores[label] = prob
                if prob > best_score:
                    best_score = prob
                    best_label = label

            # Map to [-1, 1] polarity scale:
            #   positive: +prob_positive
            #   negative: -prob_negative
            #   neutral:  0.0 (weighted toward sentiment direction)
            pos = raw_scores.get("positive", 0.0)
            neg = raw_scores.get("negative", 0.0)
            polarity = pos - neg  # Range: [-1, 1]

            return FinBertResult(
                label=best_label,
                score=round(polarity, 4),
                confidence=round(best_score, 4),
                raw_scores=raw_scores,
            )

        except (KeyError, IndexError, TypeError) as e:
            logger.warning("Failed to parse FinBERT response: %s", e)
            return None
