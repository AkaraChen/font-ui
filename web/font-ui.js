import { compile } from './codec.js'

// XML 1.0 excludes these individual UTF-16 units. The u flag keeps valid
// surrogate pairs together. Adjust each endpoint against the original string.
function readEdit(input, composing) {
  const { value: raw, selectionStart, selectionEnd, selectionDirection } = input
  let start = selectionStart
  let end = selectionEnd
  const value = raw.replace(
    /[\u0000-\u0008\u000b\u000c\u000e-\u001f\ud800-\udfff\ufffe\uffff]/gu,
    (_, offset) => {
      if (offset < selectionStart) start--
      if (offset < selectionEnd) end--
      return ''
    },
  )
  if (!composing && raw !== value) {
    input.value = value
    input.setSelectionRange(start, end, selectionDirection)
  }
  return { value, start, end }
}

function matchesSelection(input, selection) {
  return selection && input.selectionStart === selection[0] && input.selectionEnd === selection[1]
}

export class FontUI extends HTMLElement {
  #text = document.createTextNode('')
  #run = document.createElement('span')
  #bank = document.createElement('div')
  #proxies = new Map()
  #source = ''
  #layout
  #drag
  #composing = null
  #syncing = false

  constructor() {
    super()
    this.#run.className = 'portable'
    this.#run.setAttribute('aria-hidden', 'true')
    this.#run.append(this.#text)
    this.#bank.setAttribute('role', 'group')
    // A native touch scroll cancels pointerup. Only a completed tap activates.
    this.#run.onpointerdown = (e) => {
      if (e.pointerType !== 'touch') this.#press(e)
    }
    this.#run.onpointerup = (e) => {
      if (e.pointerType === 'touch') this.#press(e)
    }
    this.#run.onmousedown = (e) => e.preventDefault()
    this.#run.onpointermove = (e) => this.#extend(e)
    this.#run.onlostpointercapture = () => {
      this.#drag = null
    }
  }
  connectedCallback() {
    this.replaceChildren(this.#bank, this.#run)
    if (this.#layout) this.#sync(this.#layout.fields)
  }
  get dsl() {
    return this.#source
  }
  set dsl(source) {
    this.#display(compile(source), source)
  }
  // Alternate input for already encoded text and its hit ranges.
  set layout(layout) {
    this.#display(layout, '')
  }
  #display(layout, source) {
    this.#source = source
    this.#layout = layout
    this.#text.data = layout.text
    this.#run.style.fontFeatureSettings = layout.features || ''
    this.#run.style.fontVariationSettings = '"PADX" ' + layout.pad
    this.#sync(layout.fields)
  }

  #emit(action, id, extra = {}) {
    if (this.#syncing) return
    this.dispatchEvent(
      new CustomEvent('ui-action', { bubbles: true, detail: { action, id, ...extra } }),
    )
  }
  #make({ id, kind }) {
    const el = document.createElement(kind === 'button' ? 'button' : 'input')
    el.type = { check: 'checkbox', input: 'text' }[kind] || kind
    el.dataset.id = id
    el.dataset.kind = kind
    el.onfocus = () => this.#emit('focus', id, { start: el.selectionStart, end: el.selectionEnd })
    el.onblur = (e) => {
      if (!this.#bank.contains(e.relatedTarget)) this.#emit('blur', id)
    }
    if (kind === 'input') {
      el.autocomplete = 'off'
      el.oninput = () => this.#emit('input', id, readEdit(el, this.#composing === el))
      el.oncompositionstart = () => {
        this.#composing = el
      }
      el.oncompositionend = () => {
        this.#composing = null
        const edit = readEdit(el, false)
        const field = this.#layout.fields.find((f) => f.id === id)
        if (field && (edit.value !== (field.value || '') || !matchesSelection(el, field.selection)))
          this.#emit('input', id, edit)
      }
      el.onselectionchange = () => {
        // selectionchange is queued and can arrive after the setter has returned.
        if (el.matches(':focus') && this.#composing !== el) {
          const field = this.#layout.fields.find((f) => f.id === id)
          if (!matchesSelection(el, field?.selection))
            this.#emit('select', id, { start: el.selectionStart, end: el.selectionEnd })
        }
      }
      el.onkeydown = (e) => {
        if (e.key === 'Enter' && !e.isComposing) {
          e.preventDefault()
          this.#emit('submit', id)
        }
      }
    } else if (kind === 'button') el.onclick = () => this.#emit('submit', id)
    else el.onchange = () => this.#emit('change', id, { checked: el.checked })
    return el
  }
  #sync(fields) {
    this.#syncing = true
    try {
      this.#syncProxies(fields)
      const field = fields.find((f) => f.focused)
      const target = this.#proxies.get(field?.id)
      if (!target) {
        this.#bank.querySelector(':focus')?.blur()
        return
      }
      if (!target.matches(':focus')) target.focus({ preventScroll: true })
      if (
        field.selection &&
        this.#composing !== target &&
        !matchesSelection(target, field.selection)
      )
        target.setSelectionRange(...field.selection)
    } finally {
      this.#syncing = false
    }
  }
  #syncProxies(fields) {
    // Preserve the actual editable node, native selection and IME session across echoes.
    const live = new Set(fields.map((f) => f.id))
    for (const [id, p] of this.#proxies)
      if (!live.has(id)) {
        p.remove()
        this.#proxies.delete(id)
      }
    fields.forEach((f, i) => {
      let el = this.#proxies.get(f.id)
      if (el?.dataset.kind !== f.kind) {
        el?.remove()
        el = this.#make(f)
        this.#proxies.set(f.id, el)
      }
      if (this.#bank.children[i] !== el) this.#bank.insertBefore(el, this.#bank.children[i] || null)
      el.setAttribute('aria-label', f.label)
      el.setAttribute('aria-invalid', String(!!f.error))
      el.setAttribute('aria-description', f.error || f.hint || '')
      if (f.kind === 'input') {
        if (el.value !== (f.value || '') && this.#composing !== el) el.value = f.value || ''
      } else if (f.kind !== 'button') {
        if (f.group) el.name = this.#groupName + f.group
        el.checked = f.checked
      }
    })
  }
  #groupName = 'ui-' + Math.random().toString(36).slice(2) + '-'

  // Query actual line fragments only at hit time. No host paint rectangles.
  #range(start, end) {
    const r = new Range()
    r.setStart(this.#text, start)
    r.setEnd(this.#text, end)
    return r
  }
  #index(f, x) {
    let best = 0,
      distance = Infinity
    for (const [offset, index] of f.stops) {
      const d = Math.abs(this.#range(offset, offset).getBoundingClientRect().left - x)
      if (d < distance) {
        distance = d
        best = index
      }
    }
    return best
  }
  #press(e) {
    if (e.button !== 0) return
    const x = e.clientX,
      y = e.clientY
    const f = this.#layout.fields.find((f) =>
      [...this.#range(f.from, f.end).getClientRects()].some(
        (r) => x >= r.left && x <= r.right && y >= r.top && y <= r.bottom,
      ),
    )
    if (!f) return
    e.preventDefault()
    const el = this.#proxies.get(f.id)
    const index = f.kind === 'input' ? this.#index(f, x) : 0
    el.focus({ preventScroll: true })
    if (f.kind !== 'input') return el.click()
    el.setSelectionRange(index, index)
    this.#emit('select', f.id, { start: el.selectionStart, end: el.selectionEnd })
    if (e.pointerType === 'touch') return
    this.#drag = { id: f.id, anchor: el.selectionStart }
    this.#run.setPointerCapture(e.pointerId)
  }
  #extend(e) {
    if (!this.#drag) return
    const { id, anchor } = this.#drag
    const field = this.#layout.fields.find((f) => f.id === id)
    if (!field) return
    const index = this.#index(field, e.clientX)
    this.#proxies
      .get(id)
      .setSelectionRange(
        Math.min(index, anchor),
        Math.max(index, anchor),
        index < anchor ? 'backward' : 'forward',
      )
  }
}
customElements.define('font-ui', FontUI)
