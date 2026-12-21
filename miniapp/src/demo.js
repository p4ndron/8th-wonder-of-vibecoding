// Демо-дані з макета: показуються, коли сторінку відкрито не з Telegram.
const day = (d) => {
  const t = new Date()
  t.setDate(t.getDate() + d)
  return t.toISOString()
}

const topic = (name, solid, illusion, gap, lucky, dominant, due) => ({
  name, zones: { solid, illusion, gap, lucky }, right: solid + lucky,
  total: solid + illusion + gap + lucky, dominant, due: day(due),
})

export const DEMO = {
  demo: true,
  material: { id: 0, title: 'Українська революція 1917–1921', rounds: 4, answers: 42 },
  materials: [{ id: 0, title: 'Українська революція 1917–1921', answers: 42 }],
  questions_per_round: 8,
  rounds: [
    { n: 1, acc: 48, illusions: 4, right: 5, total: 10 },
    { n: 2, acc: 57, illusions: 3, right: 6, total: 10 },
    { n: 3, acc: 66, illusions: 1, right: 7, total: 11 },
    { n: 4, acc: 74, illusions: 1, right: 8, total: 11 },
  ],
  zones: { solid: 18, illusion: 9, gap: 8, lucky: 7 },
  topics: [
    topic('Акт Злуки 1919 р.', 1, 4, 0, 1, 'illusion', 0),
    topic('I–IV Універсали', 2, 3, 0, 1, 'illusion', 0),
    topic('Директорія УНР', 1, 1, 3, 1, 'gap', 1),
    topic('ЗУНР', 1, 0, 3, 2, 'gap', 1),
    topic('Гетьманат Скоропадського', 3, 1, 1, 1, 'illusion', 3),
    topic('Центральна Рада', 5, 0, 1, 0, 'solid', 7),
    topic('Бій під Крутами', 5, 0, 0, 1, 'solid', 7),
  ],
  calibration: [
    { level: 'sure', right: 18, total: 27, acc: 67, expected: 90 },
    { level: 'guess', right: 5, total: 9, acc: 56, expected: 50 },
    { level: 'dont_know', right: 2, total: 6, acc: 33, expected: 10 },
  ],
  review: [
    {
      topic: 'Акт Злуки 1919 р.', zones: { illusion: 4, lucky: 1 }, dominant: 'illusion', due: day(0),
      mistake: {
        question: 'Коли проголошено Акт Злуки УНР і ЗУНР?', chosen: '22 січня 1918 р.', correct: '22 січня 1919 р.',
        confident: true, trap: 'Плутають з IV Універсалом: обидві події датовані 22 січня.',
        explanation: 'Акт Злуки проголошено 22 січня 1919 р. на Софійській площі в Києві.',
      },
      summary: 'Об’єднання УНР і ЗУНР в одну державу.',
      facts: ['22 січня 1919 р., Софійська площа, Київ', 'Ухвалено Трудовим конгресом'],
    },
    {
      topic: 'I–IV Універсали', zones: { illusion: 3, lucky: 1 }, dominant: 'illusion', due: day(0),
      mistake: {
        question: 'Який Універсал проголосив незалежність УНР?', chosen: 'III Універсал', correct: 'IV Універсал',
        confident: true, trap: 'III Універсал проголосив УНР, але у складі федерації з Росією.',
        explanation: 'Незалежність проголосив IV Універсал 22 січня 1918 р.',
      },
      summary: 'Чотири законодавчі акти Центральної Ради.',
      facts: ['I — автономія (червень 1917)', 'III — УНР у федерації (листопад 1917)', 'IV — незалежність (22 січня 1918)'],
    },
    {
      topic: 'Директорія УНР', zones: { illusion: 1, gap: 3, lucky: 1 }, dominant: 'gap', due: day(1),
      mistake: {
        question: 'Хто першим очолив Директорію?', chosen: 'С. Петлюра', correct: 'В. Винниченко',
        confident: false, trap: null,
        explanation: 'Директорію утворено 14 листопада 1918 р., спершу її очолив В. Винниченко.',
      },
      summary: 'Орган влади УНР після повалення Гетьманату.',
      facts: ['Утворена 14 листопада 1918 р.', 'Голова: В. Винниченко, згодом С. Петлюра'],
    },
    {
      topic: 'ЗУНР', zones: { gap: 3, lucky: 2 }, dominant: 'gap', due: day(1),
      mistake: {
        question: 'Внаслідок якої події постала ЗУНР?', chosen: 'Акт Злуки', correct: 'Листопадовий чин',
        confident: false, trap: null,
        explanation: 'Держава постала внаслідок Листопадового чину 1 листопада 1918 р. у Львові.',
      },
      summary: null, facts: [],
    },
    {
      topic: 'Гетьманат Скоропадського', zones: { illusion: 1, gap: 1, lucky: 1 }, dominant: 'illusion', due: day(3),
      mistake: {
        question: 'Коли П. Скоропадського проголошено гетьманом?', chosen: '29 квітня 1917 р.', correct: '29 квітня 1918 р.',
        confident: true, trap: null, explanation: 'П. Скоропадського проголошено гетьманом 29 квітня 1918 р.',
      },
      summary: null, facts: [],
    },
  ],
  weak_topics: ['Акт Злуки 1919 р.', 'I–IV Універсали', 'Директорія УНР', 'ЗУНР', 'Гетьманат Скоропадського'],
  next_check: day(0),
}
