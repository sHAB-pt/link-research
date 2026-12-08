type DateRecord = { story: { timeline: { date: string }[] } }

export function countryKey(value: string) {
  const name = value.trim().toLowerCase()
  return ['united states of america', 'usa', 'us'].includes(name) ? 'united states' : name
}

export const eventYear = (event: { date: string }) => Number(event.date.slice(0, 4))
export const inYearRange = (event: { date: string }, from: string, to: string) =>
  (!from || eventYear(event) >= Number(from)) && (!to || eventYear(event) <= Number(to))

export function caseDensity(cases: DateRecord[]) {
  const years = cases.flatMap(record => record.story.timeline.map(eventYear))
  if (!years.length) return []
  const start = years.reduce((a, b) => Math.min(a, b))
  const end = years.reduce((a, b) => Math.max(a, b))
  const width = Math.max(1, Math.ceil((end - start + 1) / 24))
  return Array.from({ length: Math.ceil((end - start + 1) / width) }, (_, index) => {
    const low = start + index * width
    const high = Math.min(end, low + width - 1)
    return { low, high, count: cases.filter(record => record.story.timeline.some(event => {
      const year = eventYear(event)
      return year >= low && year <= high
    })).length }
  })
}
