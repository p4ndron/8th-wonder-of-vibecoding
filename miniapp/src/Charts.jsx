import React from 'react'
import {
  Chart as ChartJS, BarElement, CategoryScale, LinearScale, LineElement, PointElement, Tooltip,
} from 'chart.js'
import { Bar, Line } from 'react-chartjs-2'
import { LEVEL_META } from './theme.js'

ChartJS.register(BarElement, CategoryScale, LinearScale, LineElement, PointElement, Tooltip)

const FONT = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif'

// Підписи над стовпчиками
const barLabels = {
  id: 'barLabels',
  afterDatasetsDraw(chart, _args, opts) {
    const { ctx } = chart
    const meta = chart.getDatasetMeta(0)
    ctx.save()
    ctx.font = `700 14px ${FONT}`
    ctx.fillStyle = opts.color
    ctx.textAlign = 'center'
    meta.data.forEach((bar, i) => {
      ctx.fillText(`${chart.data.datasets[0].data[i]}%`, bar.x, bar.y - 6)
    })
    ctx.restore()
  },
}

export function RoundsChart({ rounds, colors }) {
  const last = rounds.length - 1
  const data = {
    labels: rounds.map((r) => `Раунд ${r.n}`),
    datasets: [{
      data: rounds.map((r) => r.acc),
      backgroundColor: rounds.map((_, i) => (i === last ? colors.button : colors.seg)),
      borderRadius: { topLeft: 6, topRight: 6 },
      borderSkipped: 'bottom',
      maxBarThickness: 56,
    }],
  }
  const options = {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    layout: { padding: { top: 22 } },
    scales: {
      y: { min: 0, max: 100, display: false },
      x: {
        grid: { display: false },
        border: { color: colors.sep },
        ticks: { color: colors.text, font: { family: FONT, size: 12, weight: '600' } },
      },
    },
    plugins: {
      legend: { display: false },
      tooltip: {
        callbacks: {
          label: (c) => {
            const r = rounds[c.dataIndex]
            return `${r.right} з ${r.total} вірно · ілюзій: ${r.illusions}`
          },
        },
      },
      barLabels: { color: colors.text },
    },
  }
  return (
    <div style={{ height: 150 }}>
      <Bar data={data} options={options} plugins={[barLabels]} />
    </div>
  )
}

// Вертикальні відрізки «очікувано → насправді» і підписи точності
const calOverlay = {
  id: 'calOverlay',
  afterDatasetsDraw(chart, _args, opts) {
    const { ctx, scales } = chart
    const actual = chart.getDatasetMeta(1)
    ctx.save()
    opts.items.forEach((it, i) => {
      if (it.acc == null) return
      const pt = actual.data[i]
      const yExp = scales.y.getPixelForValue(it.expected)
      const diff = it.acc - it.expected
      if (Math.abs(diff) >= 10) {
        ctx.strokeStyle = diff < 0 ? opts.illusion : opts.lucky
        ctx.lineWidth = diff < 0 ? 3 : 2
        ctx.beginPath()
        ctx.moveTo(pt.x, yExp)
        ctx.lineTo(pt.x, pt.y)
        ctx.stroke()
      }
      ctx.font = `700 12px ${FONT}`
      ctx.fillStyle = opts.text
      ctx.textAlign = i === opts.items.length - 1 ? 'right' : 'left'
      const dx = i === opts.items.length - 1 ? -12 : 12
      ctx.fillText(`${it.acc}%`, pt.x + dx, pt.y + 4)
      if (diff <= -10) {
        ctx.fillStyle = opts.illusion
        ctx.fillText(`−${Math.abs(diff)} п.п.`, pt.x + dx, yExp + 14)
      }
    })
    ctx.restore()
  },
}

export function CalibrationChart({ items, colors }) {
  // На осі X: не знаю → здогадуюсь → знаю
  const ordered = ['dont_know', 'guess', 'sure'].map((lv) => items.find((i) => i.level === lv))
  const data = {
    labels: ordered.map((i) => LEVEL_META[i.level].axis),
    datasets: [
      {
        label: 'Ідеальне калібрування',
        data: ordered.map((i) => i.expected),
        borderColor: colors.hint,
        borderDash: [5, 5],
        borderWidth: 1.5,
        pointRadius: 0,
        pointHoverRadius: 0,
        tension: 0,
      },
      {
        label: 'Твоя точність',
        data: ordered.map((i) => i.acc),
        showLine: false,
        pointRadius: 7,
        pointHoverRadius: 8,
        pointBorderWidth: 2,
        pointBorderColor: colors.bg,
        pointBackgroundColor: ordered.map((i) => colors[i.level]),
      },
    ],
  }
  const options = {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    layout: { padding: { left: 4, right: 8, top: 8 } },
    scales: {
      y: {
        min: 0, max: 100,
        ticks: { stepSize: 50, color: colors.hint, font: { family: FONT, size: 11 }, callback: (v) => `${v}%` },
        grid: { color: colors.sep, borderDash: [2, 4] },
        border: { display: false },
      },
      x: {
        offset: true,
        grid: { display: false },
        border: { color: colors.sep },
        ticks: { color: colors.hint, font: { family: FONT, size: 11 } },
      },
    },
    plugins: {
      legend: { display: false },
      tooltip: {
        filter: (c) => c.datasetIndex === 1,
        callbacks: {
          label: (c) => {
            const it = ordered[c.dataIndex]
            return it.total ? `${it.right} з ${it.total} вірно (${it.acc}%)` : 'ще немає відповідей'
          },
        },
      },
      calOverlay: { items: ordered, illusion: colors.illusion, lucky: colors.lucky, text: colors.text },
    },
  }
  return (
    <div style={{ height: 232 }} role="img"
      aria-label={ordered.map((i) => `${LEVEL_META[i.level].axis}: ${i.acc ?? '—'}%`).join(', ')}>
      <Line data={data} options={options} plugins={[calOverlay]} />
    </div>
  )
}
