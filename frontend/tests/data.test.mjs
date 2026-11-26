import test from 'node:test'
import assert from 'node:assert/strict'
import { series, number, object } from '../src/features/experiments/data.ts'
test('les séries sont triées et les valeurs invalides exclues', () => {
  assert.deepEqual(series({ '2024-02-01': 3, '2024-01-01': 2, invalid: null }), [['2024-01-01', 2], ['2024-02-01', 3]])
  assert.deepEqual(series(null), [])
  assert.deepEqual(object([]), {})
})
test('les mesures absentes restent indisponibles', () => {
  assert.equal(number(null, true), '—')
  assert.equal(number(0.125, true), '12,50 %')
})
