<!-- Part of Requirements Specification v5.3.0 -->
<!-- See [Index](README.md) for full table of contents -->

## 7. Technical Analysis

### 7.1 Trend Indicators
| Indicator | Parameters | Signal |
|-----------|------------|--------|
| SMA | 20, 50, 200 days | Price vs SMA |
| EMA | 12, 26, 50 days | Faster trend |
| MACD | 12, 26, 9 | Line crossover |
| ADX | 14 | Trend strength (>25 = strong) |
| Parabolic SAR | 0.02, 0.2 | Trend direction |

### 7.2 Momentum Indicators
| Indicator | Parameters | Overbought/Oversold |
|-----------|------------|---------------------|
| RSI | 14 | >70 / <30 |
| Stochastic | 14, 3, 3 | >80 / <20 |
| CCI | 20 | >100 / <-100 |
| Williams %R | 14 | >-20 / <-80 |
| ROC | 10 | Positive/Negative |

### 7.3 Volatility Indicators
| Indicator | Parameters | Usage |
|-----------|------------|-------|
| Bollinger Bands | 20, 2σ | Mean reversion |
| ATR | 14 | Position sizing |
| Keltner Channels | 20, 1.5×ATR | Breakout detection |
| Standard Deviation | 20 | Volatility measurement |

### 7.4 Volume Indicators
| Indicator | Formula | Signal |
|-----------|---------|--------|
| OBV | Cumulative volume | Divergence with price |
| VWAP | Σ(Price × Volume) / Σ(Volume) | Intraday fair value |
| A/D Line | ((Close - Low) - (High - Close)) / (High - Low) × Volume | Money flow |
| CMF | Sum(A/D × Volume) / Sum(Volume) | Buying/selling pressure |

### 7.5 Signal Aggregation
```python
def calculate_composite_signal(indicators: Dict) -> float:
    """
    Aggregate multiple indicators into single signal.
    
    Returns: Float from -1.0 (strong sell) to +1.0 (strong buy)
    
    Weights:
        - Trend indicators: 40%
        - Momentum indicators: 30%
        - Volume indicators: 20%
        - Volatility indicators: 10%
    """
```

---

## 8. Sentiment Analysis

### 8.1 NLP Pipeline

```
News Article → Preprocessing → Tokenization → Sentiment Model → Score
                    ↓
            (Clean HTML, normalize)
                    ↓
            FinBERT / VADER
                    ↓
            Aggregate Score (-1 to +1)
```

### 8.2 Sentiment Models

| Model | Type | Best For |
|-------|------|----------|
| VADER | Rule-based | Social media, short text |
| TextBlob | Lexicon-based | General text |
| FinBERT | Transformer | Financial news |

### 8.3 Panic Detection

```python
PANIC_KEYWORDS = {
    "critical": ["fraud", "bankrupt", "delisted", "sec investigation"],
    "high": ["lawsuit", "recall", "breach", "scandal"],
    "medium": ["downgrade", "layoffs", "guidance cut", "miss estimates"]
}

def detect_panic(text: str) -> Tuple[bool, List[str]]:
    """
    Detect panic indicators in text.
    
    Returns:
        (is_panic, list of detected keywords)
    """
```

### 8.4 Source Weighting
| Source | Weight | Reason |
|--------|--------|--------|
| SEC Filings | 1.0 | Official, factual |
| Major News (Reuters, Bloomberg) | 0.9 | Reliable |
| Financial News (CNBC, WSJ) | 0.8 | Established |
| General News | 0.6 | Variable quality |
| Social Media | 0.3 | Noisy, speculative |

---

