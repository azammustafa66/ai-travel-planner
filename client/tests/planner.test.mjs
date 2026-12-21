import test from 'node:test'
import assert from 'node:assert/strict'
import { makeRequest, defaults, resumeBody, api, describeCost } from '../src/planner.ts'

const form = { ...defaults, origin: ' Kochi ', budget: '25000.50', travelers: 2, duration: 4 }

test('discovery omits the destination and preserves group prices', () => {
  const { trip } = makeRequest(form)
  assert.equal(trip.origin, 'Kochi')
  assert.equal(trip.destination, undefined)
  assert.equal(trip.duration_days, 4)
  assert.equal(trip.budget, '25000.50')
  assert.equal(trip.budget_flexibility_percent, 0)
})
test('known dates and destination use the exact schedule', () => {
  const { trip } = makeRequest({
    ...form,
    destination: ' Goa ',
    timing: 'dates',
    start: '2032-07-01',
    end: '2032-07-03',
  })
  assert.equal(trip.destination, 'Goa')
  assert.equal(trip.duration_days, undefined)
  assert.equal(trip.start_date, '2032-07-01')
  assert.throws(() =>
    makeRequest({ ...form, timing: 'dates', start: '2032-07-01', end: '2032-06-01' }),
  )
})
test('invalid budget, duration and missing origin fail early', () => {
  for (const patch of [{ budget: '0' }, { origin: ' ' }, { duration: 0 }, { travelers: 1.5 }]) {
    assert.throws(() => makeRequest({ ...form, ...patch }))
  }
})
test('message mode sends no structured values', () => {
  assert.deepEqual(makeRequest({ ...defaults, mode: 'text', message: ' From Pune  ' }), {
    message: 'From Pune',
  })
  assert.throws(() => makeRequest({ ...defaults, mode: 'text', message: ' ' }))
})
test('decisions keep the checkpoint and reject unavailable actions', () => {
  const trip = { checkpoint: 'v1', actions: ['choose'] }
  assert.deepEqual(resumeBody(trip, { action: 'choose', choice: 0 }), {
    action: 'choose',
    choice: 0,
    checkpoint: 'v1',
  })
  assert.throws(() => resumeBody(trip, { action: 'approve' }))
})
test('API decodes validation failures and missing settings', async () => {
  const request = async (status, data) => {
    const old = global.fetch
    try {
      global.fetch = async () => Response.json(data, { status })
      await api('/trips', { message: 'Goa' })
    } finally {
      global.fetch = old
    }
  }
  await assert.rejects(request(503, {}), /server\/.env/)
  await assert.rejects(request(422, { detail: [{ msg: 'Bad budget' }] }), /Bad budget/)
})
test('preserves different price bounds', () => {
  assert.equal(describeCost('300', '300', 'INR'), '₹300')
  assert.equal(describeCost('300', '320.50', 'INR'), '₹300 – ₹320.5')
})
