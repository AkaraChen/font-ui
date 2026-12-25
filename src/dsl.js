// The parsed XML is data only. Build new HTML elements from this vocabulary.
const attributes = {
  form: [],
  sample: ['features', 'axes'],
  label: ['for', 'features', 'axes'],
  input: ['name', 'value', 'placeholder', 'features', 'axes'],
  group: ['name', 'label'],
  radio: ['value', 'features', 'axes'],
  checkbox: ['name', 'features', 'axes'],
  button: ['features', 'axes'],
  glyph: ['name', 'features', 'axes'],
  error: ['for'],
  status: [],
}

const children = {
  form: ['sample', 'label', 'input', 'group', 'checkbox', 'button', 'error', 'status'],
  group: ['radio'],
  button: ['glyph', '#text'],
  sample: ['#text'], label: ['#text'], radio: ['#text'], checkbox: ['#text'],
  error: ['#text'], status: ['#text'],
}

const icons = { box: '\uE000', radio: '\uE001', arrow: '\uE002', alert: '\uE003', tick: '\uE004', cursor: '\uE005' }
const textFeatures = ['kern', 'calt', 'tnum', 'frac']
const textAxes = { wght: [100, 900], opsz: [14, 32] }
const iconAxes = { wght: [400, 700] }

function requireDSL(ok, message) {
  if (!ok) throw new SyntaxError(`font-ui: ${message}`)
}

function validate(node) {
  for (const attr of node.getAttributeNames()) {
    requireDSL(attributes[node.tagName].includes(attr), `unexpected ${attr} on <${node.tagName}>`)
  }
  for (const child of node.childNodes) {
    if (child.nodeType === Node.TEXT_NODE && !child.data.trim()) continue
    requireDSL(children[node.tagName]?.includes(child.nodeName), `unexpected ${child.nodeName} in <${node.tagName}>`)
    if (child.nodeType === Node.ELEMENT_NODE) validate(child)
  }
}

function required(node, key) {
  const value = node.getAttribute(key)
  requireDSL(value?.trim(), `<${node.tagName}> needs ${key}`)
  return value
}

function tokens(node, key) {
  return node?.getAttribute(key)?.trim().split(/\s+/).filter(Boolean) ?? []
}

function typography(element, node, symbol) {
  const state = symbol === 'box' || symbol === 'radio'
  const allowed = !symbol ? textFeatures : state ? ['ss01'] : ['palt']
  const ranges = symbol ? iconAxes : textAxes
  const features = new Map()
  const axes = new Map()
  for (const token of tokens(node, 'features')) {
    const tag = token.slice(1)
    requireDSL(/^[+-]/.test(token) && allowed.includes(tag) && !features.has(tag), `invalid feature ${token}`)
    features.set(tag, token[0] === '+' ? 1 : 0)
  }
  for (const token of tokens(node, 'axes')) {
    const [tag, value] = token.split('=')
    requireDSL(/^[a-z]{4}=\d+(\.\d+)?$/.test(token) && Object.hasOwn(ranges, tag)
      && !axes.has(tag) && +value >= ranges[tag][0] && +value <= ranges[tag][1], `invalid axis ${token}`)
    axes.set(tag, +value)
  }
  if (state && !features.has('ss01')) features.set('ss01', 0)
  const settings = map => [...map].map(([key, value]) => `"${key}" ${value}`).join(', ')
  element.style.fontFeatureSettings = settings(features)
  element.style.fontVariationSettings = settings(axes)
  return features.get('ss01') === 1
}

function create(tag, className) {
  const el = document.createElement(tag)
  if (className) el.className = className
  return el
}

function glyph(name, source) {
  requireDSL(Object.hasOwn(icons, name), `unknown glyph ${name}`)
  const span = create('span', 'glyph')
  span.ariaHidden = 'true'
  span.textContent = icons[name]
  const selected = typography(span, source, name)
  return { span, selected }
}

function choice(node, name) {
  const label = create('label', 'choice')
  const input = create('input')
  input.type = node.tagName
  input.name = name
  const radio = input.type === 'radio'
  if (radio) input.value = required(node, 'value')
  const { span, selected } = glyph(radio ? 'radio' : 'box', node)
  input.defaultChecked = selected
  label.append(input, span, node.textContent)
  return label
}

function group(node, name) {
  const fieldset = create('fieldset')
  const legend = create('legend')
  legend.textContent = required(node, 'label')
  fieldset.append(legend)
  const values = new Set()
  let selected = false
  requireDSL(node.children.length, 'empty radio group')
  for (const radio of node.children) {
    const label = choice(radio, name)
    const input = label.firstChild
    requireDSL(!values.has(input.value), 'duplicate radio value')
    requireDSL(!selected || !input.checked, 'multiple selected radios')
    values.add(input.value)
    selected ||= input.checked
    fieldset.append(label)
  }
  return fieldset
}

function render(node, name) {
  switch (node.tagName) {
    case 'checkbox': return choice(node, name)
    case 'group': return group(node, name)
    case 'input': {
      const field = create('div', 'field')
      const input = create('input')
      input.type = 'text'
      input.id = input.name = name
      input.defaultValue = node.getAttribute('value') ?? ''
      input.placeholder = node.getAttribute('placeholder') ?? ''
      typography(input, node)
      field.append(glyph('cursor').span, input)
      return field
    }
    case 'button': {
      const button = create('button')
      button.type = 'submit'
      typography(button, node)
      for (const child of node.childNodes) {
        button.append(child.nodeType === Node.TEXT_NODE ? child.data : glyph(required(child, 'name'), child).span)
      }
      return button
    }
    case 'error':
    case 'status': {
      const error = node.tagName === 'error'
      const message = create('div', 'message')
      message.role = error ? 'alert' : 'status'
      if (error) message.id = `error:${required(node, 'for')}`
      message.append(glyph(error ? 'alert' : 'tick').span, node.textContent)
      return message
    }
    default: {
      const label = node.tagName === 'label'
      const text = label ? create('label') : create('div', 'sample')
      if (label) text.htmlFor = required(node, 'for')
      text.textContent = node.textContent
      typography(text, node)
      return text
    }
  }
}

export function parseForm(source) {
  requireDSL(typeof source === 'string' && !/<!|<\?/.test(source), 'expected XML without declarations')
  const root = new DOMParser().parseFromString(source, 'application/xml').documentElement
  requireDSL(root.tagName === 'form', 'expected a well-formed <form>')
  validate(root)
  const form = create('div', 'fields')
  const names = new Set()
  const fields = new Map()
  for (const node of root.children) {
    let name
    if (['input', 'group', 'checkbox'].includes(node.tagName)) {
      name = required(node, 'name')
      requireDSL(/^[a-zA-Z][\w-]*$/.test(name) && !names.has(name), `invalid or duplicate name ${name}`)
      names.add(name)
    }
    const el = render(node, name)
    if (node.tagName === 'input') fields.set(name, el.lastChild)
    form.append(el)
  }
  for (const node of root.querySelectorAll('[for]')) {
    const name = node.getAttribute('for')
    const input = fields.get(name)
    requireDSL(input, `missing text input ${name}`)
    if (node.tagName === 'error') {
      requireDSL(!input.hasAttribute('aria-invalid'), `duplicate error for ${name}`)
      input.setAttribute('aria-invalid', 'true')
      input.setAttribute('aria-describedby', `error:${name}`)
    }
  }
  return form
}
