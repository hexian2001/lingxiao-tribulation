"use client";
import { useEffect, useRef, useState } from "react";
import type { WSEvent } from "./types";

function resolveWsBase(): string {
  if (typeof window === "undefined") return "";
  const env = process.env.NEXT_PUBLIC_BACKEND_WS;
  if (env && env.length > 0) return env;
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${window.location.hostname}:8077`;
}

export interface UseRunSocketOptions {
  onEvent?: (e: WSEvent) => void;
  enabled?: boolean;
  bufferLimit?: number;
}

export interface UseRunSocketResult {
  events: WSEvent[];
  status: "idle" | "connecting" | "open" | "closed" | "error";
  reconnectAt: number | null;
  send: (data: unknown) => void;
}

/**
 * 订阅 /ws/runs/{id}：自动重连 + 历史回放（后端 connect 时已 replay buffer）。
 */
export function useRunSocket(
  runId: string | undefined | null,
  opts: UseRunSocketOptions = {}
): UseRunSocketResult {
  const { onEvent, enabled = true, bufferLimit = 500 } = opts;
  const [events, setEvents] = useState<WSEvent[]>([]);
  const [status, setStatus] =
    useState<UseRunSocketResult["status"]>("idle");
  const [reconnectAt, setReconnectAt] = useState<number | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const retryRef = useRef(0);
  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;

  useEffect(() => {
    if (!enabled || !runId) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const connect = () => {
      if (cancelled) return;
      const url = `${resolveWsBase()}/ws/runs/${runId}`;
      setStatus("connecting");
      let ws: WebSocket;
      try {
        ws = new WebSocket(url);
      } catch {
        scheduleRetry();
        return;
      }
      wsRef.current = ws;
      ws.onopen = () => {
        retryRef.current = 0;
        setReconnectAt(null);
        setStatus("open");
      };
      ws.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data) as WSEvent;
          setEvents((prev) => {
            const next = prev.concat(data);
            return next.length > bufferLimit
              ? next.slice(next.length - bufferLimit)
              : next;
          });
          onEventRef.current?.(data);
        } catch {
          // ignore non-json
        }
      };
      ws.onerror = () => setStatus("error");
      ws.onclose = () => {
        setStatus("closed");
        if (!cancelled) scheduleRetry();
      };
    };

    const scheduleRetry = () => {
      retryRef.current = Math.min(retryRef.current + 1, 6);
      const delay = 500 * Math.pow(2, retryRef.current - 1); // 0.5s..32s
      const at = Date.now() + delay;
      setReconnectAt(at);
      timer = setTimeout(connect, delay);
    };

    setEvents([]);
    connect();

    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
      const ws = wsRef.current;
      wsRef.current = null;
      if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
        try {
          ws.close();
        } catch {
          // ignore
        }
      }
    };
  }, [runId, enabled, bufferLimit]);

  const send = (data: unknown) => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    ws.send(typeof data === "string" ? data : JSON.stringify(data));
  };

  return { events, status, reconnectAt, send };
}

/**
 * 轻量心跳：每 N 秒拉 /health。
 */
export function useBackendHealth(intervalMs = 8000) {
  const [ok, setOk] = useState<boolean | null>(null);
  const [model, setModel] = useState<string>("");
  useEffect(() => {
    let cancelled = false;
    const tick = async () => {
      try {
        const r = await fetch("/health", { cache: "no-store" });
        if (cancelled) return;
        if (r.ok) {
          const data = await r.json();
          setOk(true);
          setModel(data?.model ?? "");
        } else {
          setOk(false);
        }
      } catch {
        if (!cancelled) setOk(false);
      }
    };
    tick();
    const id = setInterval(tick, intervalMs);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [intervalMs]);
  return { ok, model };
}
