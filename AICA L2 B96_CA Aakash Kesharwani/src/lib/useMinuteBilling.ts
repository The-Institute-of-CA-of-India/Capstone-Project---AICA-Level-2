import { useCallback, useEffect, useRef, useState } from "react";
import { GST_RATE, LOW_BALANCE_MINUTES, type DemoSpeed } from "@/config";
import { billedMinutes, billedMs, grossPerMinute, MINUTE_MS, receipt, sessionLimitMs } from "./billing";

export interface SessionEnd { durationSec: number; billedMs: number }

/**
 * Live per-minute meter for a chat/call. The wallet is debited one full minute at the START of each minute
 * (minute 1 at 0:00, minute 2 at 1:00 …) — the amount never changes second by second.
 * The session ends automatically when the wallet cannot pay for the next minute.
 */
export function useMinuteBilling(rate: number, startBalance: number, speed: DemoSpeed, onLimit: (r: SessionEnd) => void) {
  const startRef = useRef(Date.now());
  const endedRef = useRef(false);
  const [realMs, setRealMs] = useState(0);
  const onLimitRef = useRef(onLimit);
  onLimitRef.current = onLimit;
  const limitMs = sessionLimitMs(startBalance, rate);

  const snapshot = useCallback((): SessionEnd => {
    const real = Date.now() - startRef.current;
    const b = Math.min(billedMs(real, speed), limitMs);
    return { durationSec: Math.floor(b / 1000), billedMs: b };
  }, [limitMs, speed]);

  const stop = useCallback((): SessionEnd | null => {
    if (endedRef.current) return null;
    endedRef.current = true;
    return snapshot();
  }, [snapshot]);

  useEffect(() => {
    const id = setInterval(() => {
      const real = Date.now() - startRef.current;
      setRealMs(real);
      if (!endedRef.current && billedMs(real, speed) >= limitMs) {
        const r = stop();
        if (r) onLimitRef.current(r);
      }
    }, 250);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [limitMs, speed]);

  const elapsed = Math.min(billedMs(realMs, speed), limitMs);
  const minutes = billedMinutes(elapsed);
  const live = receipt(rate, elapsed);
  const remaining = Math.max(0, Math.round((startBalance - live.total) * 100) / 100);
  const msLeft = Math.max(0, limitMs - elapsed);
  const nextChargeInSec = Math.max(0, Math.ceil((minutes * MINUTE_MS - elapsed) / 1000 / (speed === 1 ? 1 : 30)));
  const isLastMinute = minutes * MINUTE_MS >= limitMs;

  return {
    elapsedSec: elapsed / 1000,
    minutes,
    charged: live.total,
    fee: live.fee,
    remaining,
    minutesLeft: Math.floor(msLeft / MINUTE_MS),
    low: msLeft <= LOW_BALANCE_MINUTES * MINUTE_MS,
    isLastMinute,
    nextChargeInSec,
    perMinute: grossPerMinute(rate, GST_RATE),
    stop,
  };
}
