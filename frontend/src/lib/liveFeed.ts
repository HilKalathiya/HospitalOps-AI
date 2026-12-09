import { useEffect, useState } from 'react'
import { getAccessToken } from '../api/client'

/**
 * Live feed: one WebSocket to /api/v1/live/ws.
 * Recommendation and alert events re-fire the existing
 * 'hospitalops:alerts-changed' window event, so every list that already
 * listens to it refreshes at once. The 60 s poll stays as a safety net.
 */

export type LiveStatus = 'off' | 'connecting' | 'live'

export const ALERTS_CHANGED = 'hospitalops:alerts-changed'

/** ws:// or wss:// URL for the feed, on the same origin as the page unless an absolute API base is set. */
export function liveUrl(apiBase: string, loc: { protocol: string; host: string }): string {
  const path = '/live/ws'
  if (/^https?:\/\//.test(apiBase)) return apiBase.replace(/^http/, 'ws').replace(/\/$/, '') + path
  const scheme = loc.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${scheme}//${loc.host}${apiBase.replace(/\/$/, '')}${path}`
}

/** Reconnect delay: 1 s, 2 s, 4 s ... capped at 30 s. */
export function backoffMs(attempt: number): number {
  return Math.min(30_000, 1000 * 2 ** Math.max(0, attempt))
}

/** Events that change what the approvals, alerts bell or command center show. */
export function changesAlerts(type: unknown): boolean {
  return typeof type === 'string' && (type.startsWith('recommendation.') || type.startsWith('alert.'))
}

const API_BASE = (import.meta.env?.VITE_API_BASE_URL as string | undefined) ?? '/api/v1'

export function useLiveFeed(enabled: boolean): LiveStatus {
  const [status, setStatus] = useState<LiveStatus>('off')

  useEffect(() => {
    if (!enabled || typeof WebSocket === 'undefined') {
      setStatus('off')
      return
    }
    let ws: WebSocket | undefined
    let timer: ReturnType<typeof setTimeout> | undefined
    let attempt = 0
    let stopped = false

    const connect = () => {
      const token = getAccessToken()
      if (!token) {
        timer = setTimeout(connect, backoffMs(attempt++))
        return
      }
      setStatus('connecting')
      ws = new WebSocket(liveUrl(API_BASE, window.location))
      ws.onopen = () => ws?.send(JSON.stringify({ type: 'auth', token }))
      ws.onmessage = (msg) => {
        let event: { type?: unknown }
        try {
          event = JSON.parse(String(msg.data))
        } catch {
          return
        }
        if (event.type === 'ready') {
          attempt = 0
          setStatus('live')
          // catch up on anything missed while disconnected
          window.dispatchEvent(new Event(ALERTS_CHANGED))
        } else if (changesAlerts(event.type)) {
          window.dispatchEvent(new Event(ALERTS_CHANGED))
        }
      }
      ws.onclose = () => {
        setStatus('off')
        if (!stopped) timer = setTimeout(connect, backoffMs(attempt++))
      }
    }

    connect()
    return () => {
      stopped = true
      if (timer) clearTimeout(timer)
      ws?.close()
    }
  }, [enabled])

  return status
}

/** Call `reload` whenever alerts or recommendations change (live event or a local action). */
export function useOnAlertsChanged(reload: () => void): void {
  useEffect(() => {
    window.addEventListener(ALERTS_CHANGED, reload)
    return () => window.removeEventListener(ALERTS_CHANGED, reload)
  }, [reload])
}
