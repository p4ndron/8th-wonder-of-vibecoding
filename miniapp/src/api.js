import { DEMO } from './demo.js'

export const tg = window.Telegram?.WebApp
// initData є лише коли сторінку відкрито з Telegram. У звичайному браузері показуємо демо.
export const inTelegram = Boolean(tg && tg.initData)

async function call(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      'X-Telegram-Init-Data': tg?.initData || '',
      'ngrok-skip-browser-warning': '1', // щоб безкоштовний ngrok не підміняв відповідь API сторінкою-попередженням
      ...(options.headers || {}),
    },
  })
  let body = null
  try { body = await res.json() } catch { /* не JSON */ }
  if (!res.ok) {
    const err = new Error(body?.error || `Помилка сервера (${res.status})`)
    err.status = res.status
    throw err
  }
  return body
}

export async function loadProgress(materialId) {
  if (!inTelegram) return structuredClone(DEMO)
  const q = materialId ? `?material_id=${materialId}` : ''
  return call(`/api/progress${q}`)
}

export async function startReview(materialId) {
  if (!inTelegram) return { ok: true, demo: true }
  return call('/api/review', { method: 'POST', body: JSON.stringify({ material_id: materialId }) })
}
