import '../src/font-ui.js'

const ui = document.querySelector('font-ui')
const initial = { text: 'AV 1/2', weight: '400', kern: true, frac: false, submissions: 0 }
let state = { ...initial }
let revision = 0

function xml(value) {
  return value.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll('\t', '&#9;')
}

function view({ text, weight, kern, frac, error, submitted, submissions }) {
  const selected = on => on ? '+ss01' : '-ss01'
  const features = [kern ? '+kern' : '-kern', frac ? '+frac' : '-frac'].join(' ')
  return `<form>
  <sample axes="wght=${weight} opsz=32" features="${features}">${xml(text)}</sample>
  <label for="text">Sample text</label>
  <input name="text" value="${xml(text)}"/>${error ? '\n  <error for="text">Enter sample text.</error>' : ''}

  <group name="weight" label="Weight">
    <radio value="400" features="${selected(weight === '400')}">Regular</radio>
    <radio value="700" features="${selected(weight === '700')}">Bold</radio>
  </group>
  <checkbox name="kern" features="${selected(kern)}">Kerning</checkbox>
  <checkbox name="frac" features="${selected(frac)}">Fractions</checkbox>

  <button>Submit sample <glyph name="arrow" features="+palt"/></button>${submitted ? `\n  <status>Submitted locally · ${submissions}</status>` : ''}
</form>`
}

// Highlight only the exact accepted string. Never execute it as page HTML.
function showSource(source) {
  const code = document.querySelector('pre code')
  code.replaceChildren()
  for (const token of source.split(/(<\/?[a-z]+|"[^"]*")/g)) {
    if (token.startsWith('<') || token.startsWith('"')) {
      const part = document.createElement(token.startsWith('<') ? 'b' : 'span')
      part.textContent = token
      code.append(part)
    } else code.append(token)
  }
  document.querySelector('#revision').textContent = `Render ${String(++revision).padStart(2, '0')}`
}

function update(patch) {
  state = { ...state, error: false, submitted: false, ...patch }
  ui.dsl = view(state)
  showSource(ui.dsl)
}

ui.addEventListener('ui-input', ({ detail: { name, value } }) => {
  // Text inputs can receive XML 1.0 control characters via paste.
  if (name === 'text') value = value.replace(/[\x00-\x08\x0B\x0C\x0E-\x1F\uFFFE\uFFFF]/g, '')
  update({ [name]: value })
})
ui.addEventListener('ui-submit', ({ detail }) => {
  if (!detail.get('text').trim()) update({ error: true })
  else update({ submitted: true, submissions: state.submissions + 1 })
})
document.querySelector('#reset').addEventListener('click', () => update(initial))
update({})
