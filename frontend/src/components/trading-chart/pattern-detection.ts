/**
 * Client-side candlestick pattern detection.
 *
 * Detects 11 classical patterns used in the Expert chart overlay.
 *
 * Phase K.1.3
 */

import type { OHLCVBar, DetectedPattern } from "./types";

/* ── helpers ─────────────────────────────────────────────────────────────── */

function bodySize(b: OHLCVBar): number {
  return Math.abs(b.close - b.open);
}
function upperShadow(b: OHLCVBar): number {
  return b.high - Math.max(b.open, b.close);
}
function lowerShadow(b: OHLCVBar): number {
  return Math.min(b.open, b.close) - b.low;
}
function range(b: OHLCVBar): number {
  return b.high - b.low || 0.0001;
}
function isUp(b: OHLCVBar): boolean {
  return b.close >= b.open;
}

/* ── individual pattern matchers ─────────────────────────────────────────── */

function isDoji(b: OHLCVBar): boolean {
  return bodySize(b) / range(b) < 0.1;
}

function isHammer(b: OHLCVBar): boolean {
  const body = bodySize(b);
  const ls = lowerShadow(b);
  const us = upperShadow(b);
  return ls > body * 2 && us < body * 0.5 && body > 0;
}

function isInvertedHammer(b: OHLCVBar): boolean {
  const body = bodySize(b);
  const ls = lowerShadow(b);
  const us = upperShadow(b);
  return us > body * 2 && ls < body * 0.5 && body > 0;
}

function isShootingStar(b: OHLCVBar): boolean {
  return isInvertedHammer(b) && !isUp(b);
}

function isMarubozu(b: OHLCVBar): boolean {
  const r = range(b);
  return upperShadow(b) / r < 0.05 && lowerShadow(b) / r < 0.05 && bodySize(b) / r > 0.9;
}

/* ── main scanner ────────────────────────────────────────────────────────── */

export function detectPatterns(bars: OHLCVBar[]): DetectedPattern[] {
  if (bars.length < 5) return [];

  const patterns: DetectedPattern[] = [];

  for (let i = 0; i < bars.length; i++) {
    const b = bars[i]!;

    // === Single candle patterns ===
    if (isDoji(b)) {
      patterns.push({
        name: "Doji",
        startIdx: i,
        endIdx: i,
        type: "neutral",
        confidence: 0.7,
      });
    }

    if (isHammer(b) && i > 0 && !isUp(bars[i - 1]!)) {
      patterns.push({
        name: "Hammer",
        startIdx: i,
        endIdx: i,
        type: "bullish",
        confidence: 0.65,
      });
    }

    if (isShootingStar(b) && i > 0 && isUp(bars[i - 1]!)) {
      patterns.push({
        name: "Shooting Star",
        startIdx: i,
        endIdx: i,
        type: "bearish",
        confidence: 0.65,
      });
    }

    if (isMarubozu(b)) {
      patterns.push({
        name: isUp(b) ? "Bullish Marubozu" : "Bearish Marubozu",
        startIdx: i,
        endIdx: i,
        type: isUp(b) ? "bullish" : "bearish",
        confidence: 0.7,
      });
    }

    // === Two candle patterns ===
    if (i < 1) continue;
    const prev = bars[i - 1]!;

    // Bullish Engulfing
    if (
      !isUp(prev) &&
      isUp(b) &&
      b.open <= prev.close &&
      b.close >= prev.open &&
      bodySize(b) > bodySize(prev)
    ) {
      patterns.push({
        name: "Bullish Engulfing",
        startIdx: i - 1,
        endIdx: i,
        type: "bullish",
        confidence: 0.75,
      });
    }

    // Bearish Engulfing
    if (
      isUp(prev) &&
      !isUp(b) &&
      b.open >= prev.close &&
      b.close <= prev.open &&
      bodySize(b) > bodySize(prev)
    ) {
      patterns.push({
        name: "Bearish Engulfing",
        startIdx: i - 1,
        endIdx: i,
        type: "bearish",
        confidence: 0.75,
      });
    }

    // Piercing Line
    if (
      !isUp(prev) &&
      isUp(b) &&
      b.open < prev.low &&
      b.close > (prev.open + prev.close) / 2 &&
      b.close < prev.open
    ) {
      patterns.push({
        name: "Piercing Line",
        startIdx: i - 1,
        endIdx: i,
        type: "bullish",
        confidence: 0.7,
      });
    }

    // Dark Cloud Cover
    if (
      isUp(prev) &&
      !isUp(b) &&
      b.open > prev.high &&
      b.close < (prev.open + prev.close) / 2 &&
      b.close > prev.open
    ) {
      patterns.push({
        name: "Dark Cloud Cover",
        startIdx: i - 1,
        endIdx: i,
        type: "bearish",
        confidence: 0.7,
      });
    }

    // === Three candle patterns ===
    if (i < 2) continue;
    const prev2 = bars[i - 2]!;

    // Three White Soldiers
    if (
      isUp(prev2) &&
      isUp(prev) &&
      isUp(b) &&
      prev.close > prev2.close &&
      b.close > prev.close &&
      bodySize(prev2) > range(prev2) * 0.4 &&
      bodySize(prev) > range(prev) * 0.4 &&
      bodySize(b) > range(b) * 0.4
    ) {
      patterns.push({
        name: "Three White Soldiers",
        startIdx: i - 2,
        endIdx: i,
        type: "bullish",
        confidence: 0.8,
      });
    }

    // Three Black Crows
    if (
      !isUp(prev2) &&
      !isUp(prev) &&
      !isUp(b) &&
      prev.close < prev2.close &&
      b.close < prev.close &&
      bodySize(prev2) > range(prev2) * 0.4 &&
      bodySize(prev) > range(prev) * 0.4 &&
      bodySize(b) > range(b) * 0.4
    ) {
      patterns.push({
        name: "Three Black Crows",
        startIdx: i - 2,
        endIdx: i,
        type: "bearish",
        confidence: 0.8,
      });
    }

    // Morning Star
    if (
      !isUp(prev2) &&
      bodySize(prev2) > range(prev2) * 0.5 &&
      bodySize(prev) < range(prev) * 0.3 &&
      isUp(b) &&
      b.close > (prev2.open + prev2.close) / 2
    ) {
      patterns.push({
        name: "Morning Star",
        startIdx: i - 2,
        endIdx: i,
        type: "bullish",
        confidence: 0.8,
      });
    }

    // Evening Star
    if (
      isUp(prev2) &&
      bodySize(prev2) > range(prev2) * 0.5 &&
      bodySize(prev) < range(prev) * 0.3 &&
      !isUp(b) &&
      b.close < (prev2.open + prev2.close) / 2
    ) {
      patterns.push({
        name: "Evening Star",
        startIdx: i - 2,
        endIdx: i,
        type: "bearish",
        confidence: 0.8,
      });
    }
  }

  return patterns;
}
