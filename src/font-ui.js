import { parseForm } from './dsl.js'

function stylesheet(file) {
  const link = document.createElement('link')
  link.rel = 'stylesheet'
  link.href = new URL(file, import.meta.url)
  return link
}

// Register font faces at document scope so Shadow DOM can resolve them.
document.head.append(stylesheet('fonts.css'))

// Patch in place so typing, selection and keyboard focus survive DSL updates.
function sync(current, next) {
  if (current.nodeName !== next.nodeName) {
    current.replaceWith(next)
    return
  }
  if (next.nodeType === Node.TEXT_NODE) {
    if (current.data !== next.data) current.data = next.data
    return
  }
  for (const name of current.getAttributeNames()) {
    if (!next.hasAttribute(name)) current.removeAttribute(name)
  }
  for (const { name, value } of next.attributes) {
    if (current.getAttribute(name) !== value) current.setAttribute(name, value)
  }
  if (next instanceof HTMLInputElement) {
    if (current.value !== next.value) current.value = next.value
    if (current.checked !== next.checked) current.checked = next.checked
  }
  const old = [...current.childNodes]
  const fresh = [...next.childNodes]
  fresh.forEach((node, i) => old[i] ? sync(old[i], node) : current.append(node))
  for (const extra of old.slice(fresh.length)) extra.remove()
}

export class FontUI extends HTMLElement {
  #source = ''
  #fields = document.createElement('div')

  constructor() {
    super()
    const root = this.attachShadow({ mode: 'open' })
    const form = document.createElement('form')
    form.append(this.#fields)
    root.append(stylesheet('controls.css'), form)
    const emit = (type, detail) => this.dispatchEvent(new CustomEvent(type, { detail, bubbles: true }))
    root.addEventListener('input', ({ target }) => {
      const { name, type, value, checked } = target
      const before = this.#source
      emit('ui-input', { name, value: type === 'checkbox' ? checked : value })
      // Without a new DSL, native edits must not become a second source of truth.
      if (this.#source === before) HTMLFormElement.prototype.reset.call(form)
    })
    root.addEventListener('submit', event => {
      event.preventDefault()
      emit('ui-submit', new FormData(form))
    })
  }

  get dsl() { return this.#source }

  set dsl(source) {
    sync(this.#fields, parseForm(source))
    this.#source = source
  }
}

customElements.define('font-ui', FontUI)
