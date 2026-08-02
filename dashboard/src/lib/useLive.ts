import { useEffect, useRef, useState } from 'react'
import { wsUrl } from './api'

export type LiveEvent =
  | { type: 'hello'; session_id: number | null }
  | { type: 'pong' }
  | { type: 'session_started' | 'session_stopped'; session_id: number; data: unknown }
  | {
      type: 'readings'
      session_id: number
      device_id: number
      data: Partial<Record<'acc' | 'gyro' | 'mag', [number, number, number, number][]>>
    }
  | { type: 'steps'; session_id: number; device_id: number; data: { step_count: number; distance_m: number } }
  | {
      type: 'positions'
      session_id: number
      device_id: number
      data: { ts: number; x: number; y: number; z: number; heading_rad: number }[]
    }

export type LiveStatus = 'connecting' | 'open' | 'closed'

/**
 * Subscribes to /ws/live. Reconnects with backoff (1s, 2s, 4s ... max 15s)
 * and sends a ping every 25s so proxies don't close an idle connection.
 */
export function useLive(onEvent: (e: LiveEvent) => void, sessionId?: number): LiveStatus {
  const [status, setStatus] = useState<LiveStatus>('connecting')
  const handler = useRef(onEvent)
  useEffect(() => {
    handler.current = onEvent
  })

  useEffect(() => {
    let ws: WebSocket | null = null
    let retry = 0
    let stopped = false
    let reconnectTimer: number | undefined
    let pingTimer: number | undefined

    const connect = () => {
      setStatus('connecting')
      ws = new WebSocket(wsUrl(sessionId))
      ws.onopen = () => {
        retry = 0
        setStatus('open')
        pingTimer = window.setInterval(() => ws?.readyState === WebSocket.OPEN && ws.send('ping'), 25_000)
      }
      ws.onmessage = (msg) => {
        try {
          handler.current(JSON.parse(msg.data))
        } catch {
          /* ignore malformed */
        }
      }
      ws.onclose = () => {
        window.clearInterval(pingTimer)
        setStatus('closed')
        if (stopped) return
        const delay = Math.min(1000 * 2 ** retry, 15_000)
        retry += 1
        reconnectTimer = window.setTimeout(connect, delay)
      }
    }
    connect()
    return () => {
      stopped = true
      window.clearTimeout(reconnectTimer)
      window.clearInterval(pingTimer)
      ws?.close()
    }
  }, [sessionId])

  return status
}
