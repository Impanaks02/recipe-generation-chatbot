import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

const load = (code) => JSON.parse(readFileSync(new URL(`../src/i18n/${code}.json`, import.meta.url), 'utf8'))
const english = load('en')
const placeholders = (text) => [...text.matchAll(/\{(\w+)\}/g)].map((match) => match[1]).sort()

for (const code of ['hi', 'fr', 'kn', 'ta']) {
  const dictionary = load(code)

  test(`${code}: every English UI string has a translation`, () => {
    const missing = Object.keys(english).filter((key) => !dictionary[key]?.trim())
    assert.deepEqual(missing, [])
  })

  test(`${code}: placeholders like {n} are preserved exactly`, () => {
    const broken = Object.keys(english).filter((key) => dictionary[key] && placeholders(dictionary[key]).join() !== placeholders(english[key]).join())
    assert.deepEqual(broken, [])
  })

  test(`${code}: has no keys that English lacks`, () => {
    assert.deepEqual(Object.keys(dictionary).filter((key) => !(key in english)), [])
  })
}

test('Indic translations actually use their own script', () => {
  const scripts = { hi: /[ऀ-ॿ]/, kn: /[ಀ-೿]/, ta: /[஀-௿]/ }
  for (const [code, pattern] of Object.entries(scripts)) {
    const dictionary = load(code)
    const share = Object.values(dictionary).filter((text) => pattern.test(text)).length / Object.keys(dictionary).length
    assert.ok(share > 0.9, `${code}: only ${(share * 100).toFixed(0)}% of strings are in the expected script`)
  }
})
