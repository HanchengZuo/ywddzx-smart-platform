// Mirrored by backend/standard_numbers.py. Keep the BIGINT key for writes and joins.
export function standardNumber(value) {
  const text = String(value ?? '')
  const number = Number(text)
  if (!Number.isSafeInteger(number) || number < 3_000_000_000) return text
  let page = Math.floor(number / 3_000_000_000)
  const raw = number % 3_000_000_000
  let letters = ''
  while (page) {
    letters = String.fromCharCode(65 + (page - 1) % 26) + letters
    page = Math.floor((page - 1) / 26)
  }
  return Math.floor(raw / 1000) + letters + String(raw % 1000).padStart(3, '0')
}
