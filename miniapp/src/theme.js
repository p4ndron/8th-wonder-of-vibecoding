// Кольори зон і рівнів впевненості (з макета), окремо для світлої і темної теми Telegram
const LIGHT = {
  solid: '#1e8e4e', illusion: '#d9480f', gap: '#7d8794', lucky: '#6741d9',
  good: '#1e8e4e', illusionSoft: '#fdeee4',
  sure: '#2fb344', guess: '#e8a900', dont_know: '#e03131',
}
const DARK = {
  solid: '#46c77a', illusion: '#ff9450', gap: '#a3adb8', lucky: '#a594f9',
  good: '#46c77a', illusionSoft: '#3a2a20',
  sure: '#46c77a', guess: '#f5c542', dont_know: '#ff6b6b',
}

export function palette(scheme) {
  return scheme === 'dark' ? DARK : LIGHT
}

export function cssVar(name, fallback) {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim()
  return v || fallback
}

export const ZONE_META = {
  solid: { name: 'Міцні знання', short: 'Міцні', desc: '«Знаю» і відповів вірно' },
  illusion: { name: 'Ілюзія знання', short: 'Ілюзія', desc: '«Знаю», але помилився' },
  gap: { name: 'Чесна прогалина', short: 'Прогалина', desc: 'Не впевнений і помилився' },
  lucky: { name: 'Вгадав', short: 'Вгадав', desc: 'Не впевнений, але вірно' },
}
export const ZONE_ORDER = ['solid', 'illusion', 'gap', 'lucky']

export const LEVEL_META = {
  sure: { name: 'Знаю', axis: 'знаю' },
  guess: { name: 'Здогадуюсь', axis: 'здогадуюсь' },
  dont_know: { name: 'Не знаю', axis: 'не знаю' },
}
