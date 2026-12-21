function dayStart(d) {
  const x = new Date(d)
  x.setHours(0, 0, 0, 0)
  return x
}

export function daysFromToday(iso) {
  return Math.round((dayStart(iso) - dayStart(new Date())) / 86400000)
}

export function whenLabel(iso) {
  const d = daysFromToday(iso)
  if (d <= 0) return 'Сьогодні'
  if (d === 1) return 'Завтра'
  return `Через ${d} дн.`
}

export function longDate(iso) {
  const d = daysFromToday(iso)
  if (d <= 0) return 'сьогодні'
  if (d === 1) return 'завтра'
  return new Date(iso).toLocaleDateString('uk-UA', { weekday: 'short', day: 'numeric', month: 'long' })
}

export function plural(n, one, few, many) {
  const m10 = n % 10, m100 = n % 100
  if (m10 === 1 && m100 !== 11) return one
  if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return few
  return many
}
