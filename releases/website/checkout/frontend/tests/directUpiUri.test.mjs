import assert from 'node:assert/strict'
import { test } from 'node:test'
import { buildDirectUpiUri } from '../src/lib/directUpiUri.ts'

const reference = 'D8P' + 'A'.repeat(32)
const daaceReference = 'DISHA-123456ABCDEF'

test('reference checkout retains exact server amount, VPA and public reference', () => {
  const uri = new URL(buildDirectUpiUri('example@bank', 101, reference))
  assert.equal(uri.protocol, 'upi:')
  assert.equal(uri.hostname, 'pay')
  assert.deepEqual(Object.fromEntries(uri.searchParams), {
    pa: 'example@bank', am: '1.01', cu: 'INR', tr: reference, tn: reference,
  })
})
test('DAACE keeps its distinct public identity in both correlation fields', () => {
  const uri = new URL(buildDirectUpiUri('a.b-1@bank', 250000, daaceReference))
  assert.equal(uri.searchParams.get('am'), '2500.00')
  assert.equal(uri.searchParams.get('tr'), daaceReference)
  assert.equal(uri.searchParams.get('tn'), daaceReference)
  assert.equal(uri.searchParams.has('mc'), false)
  assert.equal(uri.searchParams.has('mode'), false)
  assert.equal(uri.searchParams.has('sign'), false)
})
test('rejects invalid, fractional, negative and unsafe minor-unit amounts', () => {
  for (const amount of [0, -100, 1.5, NaN, Infinity, Number.MAX_SAFE_INTEGER + 1]) {
    assert.throws(() => buildDirectUpiUri('example@bank', amount, reference))
  }
})
test('rejects invalid VPA and query parameter injection', () => {
  for (const vpa of ['', 'example', 'a@b&am=0.01', 'a@b@c', 'a b@bank']) {
    assert.throws(() => buildDirectUpiUri(vpa, 100, reference))
  }
})
test('rejects private order IDs, bank RRNs and arbitrary references', () => {
  for (const ref of ['', 'a'.repeat(48), '123456789012', 'DISHA-INVALID', reference + '&am=1']) {
    assert.throws(() => buildDirectUpiUri('example@bank', 100, ref))
  }
})
test('one paisa and maximum safe integer are formatted without floating rounding', () => {
  assert.equal(new URL(buildDirectUpiUri('example@bank', 1, reference)).searchParams.get('am'), '0.01')
  assert.equal(new URL(buildDirectUpiUri('example@bank', Number.MAX_SAFE_INTEGER, reference)).searchParams.get('am'), '90071992547409.91')
})
