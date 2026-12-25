// Wire format shared with font/events.py. No running totals or per-row filtering.
export const ids = ['A', 'B', 'C', 'D']
export const capacity = 64
const code = String.fromCharCode

export function layout(program, events, focus) {
  if (events.length > capacity) throw Error('事件序列已满')
  const tape = events
    .map((id) => {
      const index = ids.indexOf(id)
      if (index < 0 || !program[index]) throw Error('未知事件 ' + id)
      return code(0x2580 + index)
    })
    .join('')

  function encode(part) {
    if (typeof part === 'string') return part.replaceAll(' ', '─')
    const { initial, add } = part
    return (
      code(0x2540, 0x2550 + Math.floor(initial / 10), 0x2560 + (initial % 10)) +
      add.map((k) => code(0x2570 + k)).join('') +
      tape
    )
  }

  let text = ''
  const fields = program.map(({ id, label }) => {
    if (text) text += '\n'
    const from = text.length
    const focused = focus === id
    const cap = focused ? 0x251c : 0x251a
    text += code(cap) + label.map(encode).join('') + code(cap + 1)
    const description = label
      .filter((part) => typeof part === 'string')
      .join('')
      .trim()
    return { id, kind: 'button', label: id + ' ' + description, focused, from, end: text.length }
  })
  return { text, fields, pad: 20, features: '"calt" 1, "ss01" var(--replay, 1)' }
}

// Use the existing native proxies and Range hit testing. Only submit appends a slot.
export function mount(view, program, onChange = () => {}) {
  const events = []
  let focus
  function refresh() {
    view.layout = layout(program, events, focus)
    onChange([...events])
  }
  function dispatch({ detail: { action, id } }) {
    if (action === 'focus') focus = id
    else if (action === 'blur') focus = null
    else if (action === 'submit' && events.length < capacity) events.push(id)
    else return
    refresh()
  }
  refresh()
  view.addEventListener('ui-action', dispatch)
  return () => view.removeEventListener('ui-action', dispatch)
}
