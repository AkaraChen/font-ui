// The transport is XML. Only a text node ever receives the compiled string.
export function parse(source) {
  if (/<!/u.test(source)) throw Error('Declarations are not allowed')
  const root = new DOMParser().parseFromString(source, 'application/xml').documentElement
  if (root.nodeName !== 'form' || root.textContent.trim())
    throw Error('Expected <form> with empty child elements')
  const ids = new Set()
  for (const el of root.children) {
    const id = el.getAttribute('id')
    if (
      !['input', 'check', 'radio', 'button'].includes(el.tagName) ||
      el.childElementCount ||
      !id ||
      ids.has(id) ||
      !el.getAttribute('label') ||
      (el.tagName === 'radio' && !el.getAttribute('group'))
    )
      throw Error('Invalid field or duplicate id')
    ids.add(id)
  }
  return root
}

const code = String.fromCharCode
const latin = (ch) => /^[!-~\u00a1-\u00ac\u00ae-\u00ff€’—]$/u.test(ch)
const wide = (ch) => /^[\u4e00-\u9fff]$/u.test(ch)
function letter(ch) {
  if (ch === ' ') return '─'
  return latin(ch) ? ch : '?'
}
const label = (s) => Array.from(s, letter).join('')

function entry(form, f, focused) {
  const hint = !focused && !f.value && !f.error && f.hint
  const state = f.error ? (focused ? 4 : 3) : focused ? 2 : hint ? 1 : 0
  const cap = 0x2510 + state * 2
  const cols = Math.max(2, Math.min(96, parseInt(f.cols || form.getAttribute('cols')) || 24))
  const [startOffset, endOffset = startOffset] = (form.getAttribute('selection') || '0')
    .split(':')
    .map(Number)
  const length = (f.value || '').length
  const clamp = (n) => Math.min(length, Math.max(0, Math.trunc(n) || 0))
  const a = clamp(startOffset)
  const b = Math.max(a, clamp(endOffset))
  const value = Array.from(hint || f.value || '')
  const offsets = [0]
  for (const ch of value) offsets.push(offsets.at(-1) + ch.length)
  const cells = (c) => (wide(c) ? 2 : 1)
  // A logical window, in slots. Advances, contours and pixel positions live in the font.
  let start = 0,
    used = 0
  if (focused) {
    for (let i = 0; i < value.length && offsets[i] < b; i++) {
      used += cells(value[i])
      while (used > cols) used -= cells(value[start++])
    }
  }
  let text = code(cap),
    i = start
  used = 0
  const stops = []
  while (true) {
    stops.push([text.length, offsets[i]])
    if (focused && offsets[i] === a && a === b) text += '┃'
    if (i === value.length || used + cells(value[i]) > cols) break
    used += cells(value[i])
    const ch = value[i]
    if (focused && offsets[i] >= a && offsets[i] < b) text += wide(ch) ? '┅' : '┄'
    text += wide(ch) ? code(0x2530 + 2 * state) + ch + code(0x180 + state) : letter(ch)
    i++
  }
  return { text: text + '━'.repeat(cols - used) + code(cap + 1), stops, selection: [a, b] }
}

export function compile(source) {
  const form = parse(source)
  let text = '',
    lastGroup = null
  const fields = []
  for (const node of form.children) {
    const attrs = Object.fromEntries(Array.from(node.attributes, (attr) => [attr.name, attr.value]))
    const kind = node.tagName
    const focused = form.getAttribute('focus') === attrs.id
    const checked = attrs.checked === 'true'
    const group = kind === 'radio' ? attrs.group : null
    if (text) text += group && group === lastGroup ? '│' : '\n'
    lastGroup = group
    const from = text.length
    if (kind === 'input') text += '┆' + label(attrs.label) + '\n'
    const start = text.length
    let stops = [],
      selection
    if (kind === 'input') {
      const row = entry(form, attrs, focused)
      text += row.text
      if (focused) selection = row.selection
      stops = row.stops.map(([offset, index]) => [start + offset, index])
    } else if (kind === 'button') {
      const cap = focused ? 0x251c : 0x251a
      text += code(cap) + label(attrs.label) + code(cap + 1)
    } else {
      text +=
        code(0x2520 + (group ? 4 : 0) + (focused ? 2 : 0) + Number(checked)) + label(attrs.label)
    }
    fields.push({
      ...attrs,
      kind,
      checked,
      focused,
      from,
      start,
      end: text.length,
      stops,
      selection,
    })
    if (attrs.error) text += '\n┇' + label(attrs.error)
  }
  return { text, fields, pad: Math.min(100, Math.max(0, Number(form.getAttribute('pad')) || 0)) }
}
