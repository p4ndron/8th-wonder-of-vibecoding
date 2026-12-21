import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { inTelegram, loadProgress, startReview, tg } from './api.js'
import { CalibrationChart, RoundsChart } from './Charts.jsx'
import { longDate, plural, whenLabel } from './dates.js'
import { cssVar, LEVEL_META, palette, ZONE_META, ZONE_ORDER } from './theme.js'

const TABS = [['overview', 'Огляд'], ['map', 'Теми'], ['cal', 'Калібрування'], ['review', 'Повторити']]

function useColors() {
  const [scheme, setScheme] = useState(tg?.colorScheme || 'light')
  useEffect(() => {
    if (!tg) return
    const h = () => setScheme(tg.colorScheme)
    tg.onEvent('themeChanged', h)
    return () => tg.offEvent('themeChanged', h)
  }, [])
  return useMemo(() => {
    document.documentElement.dataset.scheme = scheme
    const z = palette(scheme)
    const dark = scheme === 'dark'
    const colors = {
      ...z,
      bg: cssVar('--tg-theme-section-bg-color', '') || cssVar('--tg-theme-bg-color', dark ? '#17212b' : '#ffffff'),
      text: cssVar('--tg-theme-text-color', dark ? '#f5f5f5' : '#000000'),
      hint: cssVar('--tg-theme-hint-color', dark ? '#8d9cab' : '#666b72'),
      button: cssVar('--tg-theme-button-color', dark ? '#3d78b5' : '#2481cc'),
      sep: dark ? '#2b3846' : '#e3e5e8',
      seg: dark ? '#232e3c' : '#e4e7ec',
    }
    for (const [k, v] of Object.entries(z)) document.documentElement.style.setProperty(`--z-${k}`, v)
    return colors
  }, [scheme])
}

function haptic() {
  try { tg?.HapticFeedback?.selectionChanged() } catch { /* старий клієнт */ }
}

export default function App() {
  const colors = useColors()
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [materialId, setMaterialId] = useState(null)
  const [tab, setTab] = useState('overview')
  const [sending, setSending] = useState(false)
  const [toast, setToast] = useState(null)

  useEffect(() => {
    let alive = true
    setError(null)
    loadProgress(materialId)
      .then((d) => alive && setData(d))
      .catch((e) => alive && setError(e))
    return () => { alive = false }
  }, [materialId])

  const hasAnswers = data && !data.empty && data.material.answers > 0
  const reviewCount = data?.questions_per_round || 8
  const buttonText = data?.weak_topics?.length
    ? `Почати повторення · ${reviewCount} ${plural(reviewCount, 'питання', 'питання', 'питань')}`
    : 'Новий раунд'

  const onStart = useCallback(async () => {
    if (sending || !data || data.empty) return
    setSending(true)
    tg?.MainButton?.showProgress?.()
    try {
      const r = await startReview(data.material.id)
      if (r.demo) {
        setToast('Це демо. У Telegram бот надішле нові питання в чат.')
      } else {
        try { tg.HapticFeedback.notificationOccurred('success') } catch { /* */ }
        tg.close()
      }
    } catch (e) {
      setToast(e.message)
    } finally {
      setSending(false)
      tg?.MainButton?.hideProgress?.()
    }
  }, [sending, data])

  // Нативна кнопка Telegram внизу екрана
  useEffect(() => {
    if (!inTelegram || !tg.MainButton) return
    const mb = tg.MainButton
    if (data && !data.empty) {
      mb.setParams({ text: buttonText, is_visible: true, is_active: true })
      mb.onClick(onStart)
    } else {
      mb.hide()
    }
    return () => mb.offClick(onStart)
  }, [data, buttonText, onStart])

  useEffect(() => {
    if (!toast) return
    const t = setTimeout(() => setToast(null), 3500)
    return () => clearTimeout(t)
  }, [toast])

  if (error) {
    return (
      <Screen>
        <Empty
          title={error.status === 401 ? 'Відкрий Mini App з бота' : 'Не вдалося завантажити дані'}
          text={error.status === 401
            ? 'Сторінка показує твій прогрес, тому її треба відкривати кнопкою «📊 Прогрес» у чаті з ботом.'
            : error.message}
        />
      </Screen>
    )
  }
  if (!data) return <Screen><div className="loader" aria-label="Завантаження" /></Screen>
  if (data.empty) {
    return (
      <Screen>
        <Empty title="Ще немає матеріалів"
          text="Надішли боту PDF або фото конспекту, пройди тест, і тут з’явиться твоя карта знань." />
      </Screen>
    )
  }

  const m = data.material
  return (
    <Screen>
      <header className="head">
        <h1>{m.title}</h1>
        <p className="hint">
          {m.rounds} {plural(m.rounds, 'раунд', 'раунди', 'раундів')} · {m.answers} {plural(m.answers, 'відповідь', 'відповіді', 'відповідей')}
          {data.demo && ' · демо-дані'}
        </p>
        {data.materials.length > 1 && (
          <select className="picker" value={m.id} onChange={(e) => { haptic(); setMaterialId(Number(e.target.value)) }}
            aria-label="Матеріал">
            {data.materials.map((x) => <option key={x.id} value={x.id}>{x.title}</option>)}
          </select>
        )}
      </header>

      <div role="tablist" aria-label="Розділи" className="tabs">
        {TABS.map(([id, label]) => (
          <button key={id} role="tab" aria-selected={tab === id} className={tab === id ? 'on' : ''}
            onClick={() => { if (tab !== id) { haptic(); setTab(id) } }}>{label}</button>
        ))}
      </div>

      <main className="content">
        {!hasAnswers ? (
          <Empty title="Пройди перший тест"
            text="Натисни «🧠 Почати тест» під конспектом у чаті або надішли /test. Після відповідей тут з’являться графіки." />
        ) : (
          <>
            {tab === 'overview' && <Overview data={data} colors={colors} />}
            {tab === 'map' && <Topics data={data} />}
            {tab === 'cal' && <Calibration data={data} colors={colors} />}
            {tab === 'review' && <Review data={data} />}
          </>
        )}
      </main>

      {!inTelegram && (
        <div className="bottom">
          <button className="main-btn" onClick={onStart} disabled={sending}>{buttonText}</button>
        </div>
      )}
      {toast && <div className="toast" role="status">{toast}</div>}
    </Screen>
  )
}

function Screen({ children }) {
  return <div className="screen">{children}</div>
}

function Empty({ title, text }) {
  return (
    <section className="card empty">
      <h2>{title}</h2>
      <p className="hint">{text}</p>
    </section>
  )
}

function ZoneBar({ zones, height = 14 }) {
  const keys = ZONE_ORDER.filter((k) => zones[k] > 0)
  return (
    <div className="zbar" style={{ height, borderRadius: height / 2 }}>
      {keys.map((k) => <div key={k} style={{ flexGrow: zones[k], background: `var(--z-${k})` }} />)}
    </div>
  )
}

function Overview({ data, colors }) {
  const r = data.rounds
  const delta = r.length > 1 ? r[r.length - 1].acc - r[0].acc : null
  return (
    <>
      <section className="card">
        <div className="row-between">
          <h2>Точність по раундах</h2>
          {delta !== null && (
            <span className="delta" style={{ color: delta >= 0 ? 'var(--z-good)' : 'var(--z-illusion)' }}>
              {delta >= 0 ? '+' : '−'}{Math.abs(delta)} п.п.
            </span>
          )}
        </div>
        <RoundsChart rounds={r.slice(-8)} colors={colors} />
        <div className="ills" style={{ gridTemplateColumns: `repeat(${Math.min(r.length, 8)}, minmax(0, 1fr))` }}>
          {r.slice(-8).map((x) => (
            <div key={x.n} style={{ color: 'var(--z-illusion)' }}>ілюзій: {x.illusions}</div>
          ))}
        </div>
      </section>

      <section className="card">
        <h2>Чотири зони знань</h2>
        <p className="hint sub">Впевненість перед відповіддю проти результату</p>
        <ZoneBar zones={data.zones} />
        <div className="legend">
          {ZONE_ORDER.map((k) => (
            <div key={k} className="legend-row">
              <span className="dot" style={{ background: `var(--z-${k})` }} />
              <div className="grow">
                <div className="strong">{ZONE_META[k].name}</div>
                <div className="hint small">{ZONE_META[k].desc}</div>
              </div>
              <span className="num">{data.zones[k]}</span>
            </div>
          ))}
        </div>
      </section>

      {data.next_check && (
        <section className="card next">
          <div className="icon">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M3 10h18M8 3v4M16 3v4" /></svg>
          </div>
          <div>
            <div className="strong">Наступне повторення: {longDate(data.next_check)}</div>
            <div className="hint small">Інтервали ростуть, коли тема переходить у «міцні знання»</div>
          </div>
        </section>
      )}
    </>
  )
}

function Topics({ data }) {
  const [filter, setFilter] = useState('all')
  const filters = [['all', 'Усі'], ['illusion', 'Ілюзія'], ['gap', 'Прогалина'], ['lucky', 'Вгадав'], ['solid', 'Міцні']]
  const list = data.topics.filter((t) => filter === 'all' || t.dominant === filter)
  return (
    <>
      <div className="chips">
        {filters.map(([id, label]) => (
          <button key={id} aria-pressed={filter === id} className={filter === id ? 'on' : ''}
            onClick={() => { haptic(); setFilter(id) }}>{label}</button>
        ))}
      </div>
      <section className="card list">
        {list.map((t) => (
          <div key={t.name} className="topic">
            <div className="row-between">
              <span className="strong">{t.name}</span>
              <span className="tag" style={{ color: `var(--z-${t.dominant})` }}>{ZONE_META[t.dominant].name}</span>
            </div>
            <div className="topic-bar">
              <ZoneBar zones={t.zones} height={8} />
              <span className="hint small nowrap">{t.right} з {t.total} вірно</span>
            </div>
          </div>
        ))}
        {list.length === 0 && <p className="hint pad">У цій зоні тем немає.</p>}
      </section>
    </>
  )
}

function Calibration({ data, colors }) {
  const sure = data.calibration.find((c) => c.level === 'sure')
  const illusions = data.zones.illusion
  let verdict = null
  if (sure.total >= 3) {
    const wrong = sure.total - sure.right
    if (sure.acc < 75 && wrong > 0) {
      const oneIn = Math.max(2, Math.round(sure.total / wrong))
      verdict = { bad: true, title: `Коли ти кажеш «знаю», ти помиляєшся приблизно в 1 з ${oneIn} випадків.`,
        text: `Це і є ілюзія знання: ${illusions} ${plural(illusions, 'відповідь', 'відповіді', 'відповідей')}. Вони повертатимуться в раундах найчастіше.` }
    } else {
      verdict = { bad: false, title: 'Твоє «знаю» заслуговує на довіру.',
        text: `${sure.acc}% правильних відповідей, коли ти впевнений. Так тримати!` }
    }
  }
  return (
    <>
      <section className="card">
        <h2>Калібрування впевненості</h2>
        <p className="hint sub">Наскільки «знаю» збігається з реальністю</p>
        <CalibrationChart items={data.calibration} colors={colors} />
        <div className="cal-legend hint small">
          <span><i className="dash" />ідеальне калібрування</span>
          <span><i className="gapline" />розрив «знаю» і реальності</span>
        </div>
      </section>
      <section className="card list">
        {data.calibration.map((lv) => {
          const d = lv.acc == null ? null : lv.acc - lv.expected
          let txt = '—', col = colors.hint
          if (d !== null) {
            if (d <= -10) { txt = `−${Math.abs(d)} п.п., переоцінка`; col = colors.illusion }
            else if (d >= 10) { txt = `+${d} п.п., недооцінка`; col = colors.lucky }
            else { txt = `${d >= 0 ? '+' : '−'}${Math.abs(d)} п.п., точно`; col = colors.good }
          }
          return (
            <div key={lv.level} className="legend-row level">
              <span className="dot big" style={{ background: colors[lv.level] }} />
              <div className="grow">
                <div className="strong">{LEVEL_META[lv.level].name}</div>
                <div className="hint small">{lv.right} з {lv.total} · очікувано ~{lv.expected}%</div>
              </div>
              <div className="right">
                <div className="num">{lv.acc == null ? '—' : `${lv.acc}%`}</div>
                <div className="small strong" style={{ color: col }}>{txt}</div>
              </div>
            </div>
          )
        })}
      </section>
      {verdict && (
        <section className="card verdict" style={{ background: verdict.bad ? 'var(--z-illusionSoft)' : undefined }}>
          <div className="strong">{verdict.title}</div>
          <div className="soft small">{verdict.text}</div>
        </section>
      )}
    </>
  )
}

function zoneTag(zones) {
  const parts = ['illusion', 'gap', 'lucky'].filter((z) => zones[z])
  if (parts.length === 1) {
    const n = zones[parts[0]]
    return `${ZONE_META[parts[0]].name} · ${n} ${plural(n, 'раз', 'рази', 'разів')}`
  }
  return parts.map((z, i) => `${i === 0 ? ZONE_META[z].short : ZONE_META[z].short.toLowerCase()} · ${zones[z]}`).join(', ')
}

function Review({ data }) {
  const [open, setOpen] = useState(data.review[0]?.topic ?? null)
  const [notes, setNotes] = useState({})
  if (!data.review.length) {
    return <Empty title="Нічого повторювати 🏆" text="Усі теми в зоні міцних знань. Повернись за кілька днів і перевір, що не забулося." />
  }
  return (
    <>
      <p className="hint small intro">Спершу ілюзії знання, потім прогалини. Натисни тему, щоб побачити, де саме помилка.</p>
      {data.review.map((rv) => {
        const isOpen = open === rv.topic
        const when = whenLabel(rv.due)
        const mk = rv.mistake
        return (
          <section key={rv.topic} className="card review">
            <button aria-expanded={isOpen} className="review-head" onClick={() => { haptic(); setOpen(isOpen ? null : rv.topic) }}>
              <span className="stripe" style={{ background: `var(--z-${rv.dominant})` }} />
              <span className="grow">
                <span className="strong block">{rv.topic}</span>
                <span className="small strong block" style={{ color: `var(--z-${rv.dominant})` }}>{zoneTag(rv.zones)}</span>
              </span>
              <span className={`when ${when === 'Сьогодні' ? 'today' : ''}`}>{when}</span>
            </button>
            {isOpen && (
              <div className="review-body">
                {mk && (
                  <>
                    <p className="q">{mk.question}</p>
                    <p>
                      Твоя відповідь{mk.confident ? ' (з позначкою «знаю»)' : ''}: «{mk.chosen}». Правильно: <b>«{mk.correct}»</b>.
                    </p>
                    {mk.trap && <p>🪤 {mk.trap}</p>}
                    <p className="hint">💡 {mk.explanation}</p>
                  </>
                )}
                {notes[rv.topic] && (rv.summary || rv.facts.length > 0) && (
                  <div className="note">
                    {rv.summary && <p>{rv.summary}</p>}
                    {rv.facts.length > 0 && <ul>{rv.facts.map((f) => <li key={f}>{f}</li>)}</ul>}
                  </div>
                )}
                {(rv.summary || rv.facts.length > 0) && (
                  <div className="actions">
                    <button onClick={() => setNotes({ ...notes, [rv.topic]: !notes[rv.topic] })}>
                      {notes[rv.topic] ? 'Сховати конспект' : 'Конспект'}
                    </button>
                  </div>
                )}
              </div>
            )}
          </section>
        )
      })}
    </>
  )
}
