// Calcula los plazos con la hora real para tolerar la suspensión de pestañas.
export const WARNING_MS = 20 * 60_000
export const LOCK_MS = 22 * 60_000
export function inactivity(last: number, now = Date.now()) {
  const elapsed = Math.max(0, now - last)
  return {
    phase: elapsed >= LOCK_MS ? 'expired' : elapsed >= WARNING_MS ? 'warning' : 'active',
    seconds: Math.max(0, Math.ceil((LOCK_MS - elapsed) / 1000)),
  } as const
}
export const validUsername = (name: string) => /^[\p{L}\p{N}\p{M}@.+_\-]{1,150}$/u.test(name)
