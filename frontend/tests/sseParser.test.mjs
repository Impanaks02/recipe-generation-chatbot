import test from 'node:test'
import assert from 'node:assert/strict'
import { createSseParser } from '../src/services/sseParser.mjs'

test('parses complete events', () => {
  const parser = createSseParser()
  const events = parser.push('event: token\ndata: {"text":"Hi"}\n\nevent: done\ndata: {"message_id":"1"}\n\n')
  assert.deepEqual(events, [
    { event: 'token', data: { text: 'Hi' } },
    { event: 'done', data: { message_id: '1' } },
  ])
})

test('reassembles events split across chunks, including mid-line', () => {
  const parser = createSseParser()
  assert.deepEqual(parser.push('event: tok'), [])
  assert.deepEqual(parser.push('en\ndata: {"text":"a'), [])
  assert.deepEqual(parser.push('b"}\n'), [])
  assert.deepEqual(parser.push('\n'), [{ event: 'token', data: { text: 'ab' } }])
})

test('handles CRLF and skips malformed events', () => {
  const parser = createSseParser()
  const events = parser.push('event: token\r\ndata: not json\r\n\r\nevent: token\r\ndata: {"text":"ok"}\r\n\r\n')
  assert.deepEqual(events, [{ event: 'token', data: { text: 'ok' } }])
})
