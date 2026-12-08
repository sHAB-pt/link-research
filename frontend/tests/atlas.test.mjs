import assert from 'node:assert/strict'
import { test } from 'node:test'
import { caseDensity, countryKey, inYearRange } from '../src/atlas-filters.ts'

const story = (...dates) => ({ story: { timeline: dates.map(date => ({ date })) } })

test('matches country aliases and trims labels', () => {
  for (const country of ['USA', 'us', ' United States of America ', 'United States']) {
    assert.equal(countryKey(country), 'united states')
  }
  assert.equal(countryKey('Portugal'), 'portugal')
})

test('filters inclusively for differently precise event dates', () => {
  for (const date of ['1996', '1996-03', '1996-04-04']) {
    assert.equal(inYearRange({ date }, '1996', '1996'), true)
  }
  assert.equal(inYearRange({ date: '1997' }, '', '1996'), false)
})

test('density counts distinct cases per bin and bounds the number of bins', () => {
  assert.deepEqual(caseDensity([story()]), [])
  assert.deepEqual(caseDensity([story('1996', '1996-04'), story('1996')]), [
    { low: 1996, high: 1996, count: 2 },
  ])
  const centuries = caseDensity([story('1500'), story('2026')])
  assert.ok(centuries.length <= 24)
  assert.equal(centuries.at(-1).high, 2026)
  assert.equal(centuries.at(-1).count, 1)
})
