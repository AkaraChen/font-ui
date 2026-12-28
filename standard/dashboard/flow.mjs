import { layout, tuples } from './port.mjs'
import { compose, measureText, typeset } from './text.mjs'
import { bindings, chartRequest } from './bindings.mjs'
import { plot } from './series.mjs'

// Optional read-only diagnostics. Callers observe copies, never the
// mutable inputs or the on-screen text.
let observer
export function observe(listener) { observer = listener }

// A reply contains concrete requests, in order. A batch supplies the
// operands for the same requests on several immutable references. A
// continuation inserted by Lua completes before the next sibling.
function mailbox(request) {
  const pending = []
  function send(c, result) {
    for (let i=result.children.length-1; i>=0; i--)
      pending.push([c,result.children[i]])
  }
  function reply(c, name, ...args) { send(c,request(name,...args)) }
  function batch(task, inputs) {
    const ordered = []
    for (let i=0; i<inputs.length; i+=20) {
      const n = Math.min(inputs.length-i,20)
      const refs = request('order',n,task.item ?? '').children
      for (const ref of refs) {
        const first = +ref.column, last = +(ref.high ?? first), step = +(ref.shift ?? 1)
        if (![first,last].every(j => Number.isInteger(j) && j >= 1 && j <= n) ||
            Math.abs(step) !== 1 || (last-first)*step < 0) throw Error('Invalid batch reference')
        for (let j=first; j!==last+step; j+=step) ordered.push(inputs[i+j-1])
      }
    }
    for (let i=ordered.length-1; i>=0; i--) send(ordered[i],task)
  }
  return {pending, reply, batch, request}
}

function caption(n) {
  return n.letters ?? n.children.map(c => c.label || c.caption).filter(Boolean).join(', ')
}

export async function flow(model, view, focus, pause = () => {}) {
  const { fragments, reads, values } = model
  const box = mailbox(model.request)
  const { pending, reply, batch } = box
  const output = compose(view.density)
  const targets = [], runs = [], regions = []
  function scope(n, width) {
    return layout(1, [view.width, width, n.minWidth, n.maxWidth, n.above, n.below,
      n.wide, n.px ?? n.pad, n.horizontal, -1, n.grow], 4)
  }
  const frame = {node:model.root, available:view.width, width:view.width, w:view.width,
    demand:-1, depth:0, dest:[], x:0, left:0, top:0}
  const operations = {
    ...bindings(model,view,{...box,scope}),
    root(c) {
      if (c.dest.length !== 1) throw Error('Expected one visible root')
      c.sourceNode = c.dest[0]
    },
    measure(c) {
      if (c.depth > 48) throw Error('Circular flow')
      const { sourceNode:source, width, demand, depth } = c
      const {template, record} = source
      const saved = template && fragments.get(record || template)
      if (!c.fresh && saved && saved.template === template && saved.record === record &&
          saved.view === view && saved.width === width && saved.demand === demand && saved.depth === depth &&
          saved.deps.every(([k,v]) => values.get(k) === v)) {
        for (const [k] of saved.deps) reads.push(k)
        c.n = { ...saved.box, saved }
      } else {
        const [,basis,inner] = scope(source,width)
        c.start = reads.length
        c.basis = basis
        c.inner = inner
        const n = c.n = {...source, sourceNode:source, basis:width}
        n.px ??= n.pad
        n.py ??= n.pad
        n.flex ||= !!n.grow
        reply(c,'measure', demand, +(n.horizontal===1), +!!n.wide, +!!n.grow, +(n.active==='tracks'))
      }
      if (c.list) c.list[c.index] = c.n
    },
    defer(c) { c.n.basis = -1 },
    children(c, task) {
      const dest = c.inputs = []
      batch(task,c.n.children.map(node => ({node,dest,available:c.basis,width:c.inner,
        record:c.n.record,depth:0})))
    },
    descend(c, task) {
      const list = c.n.children = []
      batch(task,c.inputs.map((sourceNode,index) => ({list,index,sourceNode,
        width:c.n.tracks?.[index][2] ?? c.inner, demand:+task.initial, depth:c.depth+1})))
    },
    natural(c, task) {
      const {n, width, demand, depth} = c
      if (n.letters !== undefined) measureText(n)
      n.natural = n.wide
      if (+task.initial === 2) {
        const widths = n.children.map(child => child.natural)
        ;[n.natural] = layout(2, [n.wide, n.px, n.horizontal, n.gap, n.span, n.icon !== undefined,
          n.measured, widths.length, ...widths], 1)
      }
      if (n.template) n.entry = {template:n.template, record:n.record, view, width, demand, depth,
        keys:reads.slice(c.start)}
    },

    async tracks(c) {
      c.items = await model.get(c.n.item)
      reply(c,'tracks','start',+!!c.n.binding)
    },
    lanes(c, task) {
      const {n, items} = c
      const count = +n.grid, units = +(n.cap ?? count)
      if (!Number.isInteger(count) || count < 1 || count > 128) throw Error('Invalid track count')
      if (!Number.isInteger(units) || units < 1 || units > 128) throw Error('Invalid track resolution')
      const ruler = layout(3, [c.basis, n.px, 0, n.gap, units, units, ...Array(8*units).fill(0)],
        2 + 3*units, 2048)
      const edges = tuples(ruler.slice(2),3)
      c.lanes = n.children.map(ref => {
        const index = +ref.column - 1, lane = +ref.inset
        const first = edges[+(ref.shift ?? lane)-1], last = edges[+(ref.high ?? lane)-1]
        if (!items[index] || !Number.isInteger(lane) || lane < 1 || lane > count ||
            !first || !last || first[0] > last[0] || first[2] < 0 || last[2] < 0)
          throw Error('Invalid track')
        return [index, first[1], last[1]+last[2]-first[1]]
      })
      c.hidden = new Set()
      c.inputs = []
      n.tracks = []
      batch(task,c.lanes.map(([index]) => ({group:c, index, node:items[index], record:n.record, dest:[], depth:0})))
    },
    lane(c) {
      const [,x,w] = c.group.lanes[c.group.inputs.length]
      c.x = x
      c.available = c.width = w
    },
    accept(c) {
      const {group,index,dest} = c
      if (dest.length > 1 || c.node.slot) throw Error('Expected one track child')
      if (!dest.length) group.hidden.add(index)
      else {
        group.n.tracks.push([group.inputs.length,c.x,c.width])
        group.inputs.push(dest[0])
      }
    },
    fitted(c) { reply(c,'tracks',+!!c.hidden.size,+!!c.n.binding) },
    retain(c) { c.n.children = c.inputs },
    survivors(c, task) {
      const items = c.items.filter((_,i) => !c.hidden.has(i))
      if (items.length >= c.items.length) throw Error('Invalid track binding')
      batch(task,[{group:c,node:c.n.binding,width:c.width,depth:0,subset:{port:c.n.item,items}}])
    },
    replan(c) {
      const {node,group,subset} = c
      if (node.active !== 'tracks' || node.item !== subset.port) throw Error('Invalid track binding')
      Object.assign(group.n,node,{binding:c.binding})
      group.items = subset.items
      reply(group,'tracks','start',+!!c.binding)
    },

    grant(c) {
      const {n,x,w} = c
      if (n.saved && w === n.w) {
        n.x = x
        return
      }
      c.keyStart = reads.length
      Object.assign(n,{x,w,y:0})
      reply(c,'place',n.active || '', +(n.letters !== undefined), +!!n.ticks, +!!n.saved,
        +(n.horizontal===1), +!!n.grid, +(n.measured>w))
    },
    fresh(c) {
      const {width,demand,depth} = c.n.saved
      Object.assign(c,{width,demand,depth,fresh:true,sourceNode:c.n.sourceNode})
    },
    async typeset(c, task) {
      await typeset(c.n, task.item === 'wrap' && model.line, pause)
      c.n.caption = c.n.letters
    },
    rectangles({n}, task) {
      n.content = n.h = +n.high
      n.sizes = []
      batch(task,n.children.map(child => {
        const rect = [+child.inset, +child.shift, +child.wide, +child.high]
        if (!rect.every(Number.isSafeInteger) || rect[2] < 0 || rect[3] < 0)
          throw Error('Invalid placement')
        n.sizes.push(rect[1],rect[3])
        return {n:child,x:rect[0],w:rect[2]}
      }))
    },
    distribute(c, task) {
      const {n,w} = c
      const {children} = n
      const [columns, width, ...jobs] = task.item === 'tracks' ? [+n.grid, w] :
        layout(3, [w,n.px,+(task.item==='row'),n.gap,task.item==='grid' ? n.grid : 0,children.length,
          ...children.flatMap(child => [child.natural,child.flex]),
          ...children.flatMap(child => [child.natural,child.flex,child.letters !== undefined,
            child.wide,child.grow,child.grow && child.basis])],2+3*children.length,2048)
      c.columns = columns
      c.inner = width
      batch(task,(n.tracks ?? tuples(jobs,3)).map(([ref,x,w]) => {
        const index = ref < 0 ? ~ref : ref
        const child = children[index]
        return {list:children,index,n:child,sourceNode:child.sourceNode,x,w,width:w,demand:-1,depth:0}
      }))
    },
    constraint(c) { reply(c,'constraint',+!!c.n.grow,+(+c.n.basis === c.w)) },
    ticks({n,inner}, task) {
      const sizes = n.ticks.map(measureText)
      const anchors = layout(13,[inner,n.axis,sizes.length,...sizes],32,4096)
      batch(task,tuples(anchors,2).map(([k,x]) => {
        const child = n.ticks[k]
        n.children.push(child)
        return {n:child,x,w:child.measured}
      }))
    },
    height(c) {
      const {n,columns} = c
      const sizes = layout(4,[n.horizontal,columns,n.py,n.gap,n.high,n.span,n.icon !== undefined,
        n.children.length,view.height,view.visibleHeight ?? view.height,n.viewport?.charCodeAt(0),
        ...n.children.map(child => child.h)],3+2*n.children.length)
      ;[n.content,n.h,n.sticky] = sizes.slice(-3)
      n.sizes = sizes
      n.caption = caption(n)
      if (n.entry) {
        const entry = n.entry
        entry.deps = Array.from(new Set(entry.keys.concat(reads.slice(c.keyStart))), k => [k,values.get(k)])
        entry.box = {...n}
        fragments.set(n.record || n.template,entry)
      }
    },
    draw(c) {
      const {n} = c
      c.x = n.x + c.left
      c.y = n.y + c.top
      const entry = c.entry = !output.recording && n.entry
      const part = entry && entry.part
      if (part && part.x === c.x && part.y === c.y && part.h === n.h &&
          part.focus === focus && part.ink === frame.n.ink && part.swatch === frame.n.swatch) {
        output.append(part.text)
        for (const t of part.targets) targets.push({...t})
        runs.push(...part.runs)
        return
      }
      Object.assign(c,{first:targets.length,line:runs.length,groups:regions.length,start:output.finish().length})
      c.ring = n.key && n.key === focus ? frame.n.swatch : 0
      const sinks = layout(24,[n.ink,n.shadow,n.outline,c.ring,n.icon !== undefined,
        !!n.key,!!n.layers,!!n.lines,!!n.children.length],5)
      reply(c,'paint',...[-1,-2,-3,-4,-5].map(i => +sinks.includes(i)))
    },
    surface({n,x,y,ring}) { output.paint(n,x,y,frame.n.ink,ring) },
    hit({n,left,top}) {
      const area = layout(19,[n.key.charCodeAt(0),left,top,n.x,n.y,n.w,n.h],5)
      if (area.length) targets.push({...output.hit(...area),label:n.label || n.caption})
    },
    async plot({n,x,y}) {
      const input = await chartRequest(n,pause)
      const records = await plot(input,pause)
      observer?.(structuredClone({action:'chart',x,y,input,records}))
      for (const r of records) {
        if (r.kind === 'plane') output.plane(r.mask,x,y+r.y,r.width,r.size,r.ink)
        else output.path(x,y+r.y,r.points,r.ink,r.fill)
      }
    },
    line({n,x,y}) {
      runs.push({text:n.letters,x,y,w:n.w,h:n.h})
      output.line(n,x,y)
    },
    align({n,x,y},task) {
      const jobs = layout(5,[n.horizontal,n.py,n.h,n.content,n.children.length,
        ...n.children.flatMap((child,j) => [n.sizes[2*j],n.sizes[2*j+1],child.stretch,child.flex,child.sticky])],
        4*n.children.length,2048)
      batch(task,tuples(jobs,4).map(([j,dy,h,limit]) =>
        ({n:{...n.children[j],y:dy,h},left:x,top:y,limit})))
    },
    begin(c) {
      if (c.limit >= 0) c.region = {stop:output.begin(),first:targets.length,line:runs.length}
    },
    end(c) {
      if (!c.region) return
      const {stop,first,line} = c.region
      regions.push({range:stop(),y:c.y,height:c.n.h,limit:c.limit,offset:0,
        items:[...targets.slice(first),...runs.slice(line)]})
    },
    save(c) {
      if (c.entry && c.groups === regions.length) c.entry.part = {
        x:c.x,y:c.y,h:c.n.h,focus,ink:frame.n.ink,swatch:frame.n.swatch,text:output.finish().slice(c.start),
        targets:targets.slice(c.first).map(t => ({...t})),runs:runs.slice(c.line)
      }
    }
  }
  reply(frame,'frame',view.width)
  let steps = 0
  while (pending.length) {
    if (++steps > 200000) throw Error('Flow capacity')
    await pause()
    const [context,task] = pending.pop()
    if (!Object.hasOwn(operations,task.active)) throw Error('Unknown request ' + task.active)
    if (observer) {
      const n = context.n || context.node || context.sourceNode
      observer({action:task.active,index:context.index,depth:context.depth,width:context.width,
        field:task.column, row:task.high, item:task.item, key:n?.key, port:n?.port, slot:n?.slot,
        id:context.record?.dataKey ?? n?.record?.dataKey, demand:context.demand,
        text:n?.letters, x:context.x, w:context.w})
    }
    await operations[task.active](context,task)
  }
  const width = view.width, height = Math.max(1,frame.n.h)
  if (!(width > 0 && width <= 8184 && height <= 8184)) throw Error('Layout capacity')
  return {width,height,targets,runs,regions,content:output.seal(),swatch:frame.n.swatch}
}

// An oversized group scrolls normally until its trailing edge is visible.
// Beyond that point it follows the viewport, stopping at its parent's end.
export function position(regions, top, height, replace) {
  let shift = 0, changed = false
  for (const region of regions) {
    const { range, y, limit, offset } = region
    range.start += shift
    const dy = Math.max(0, Math.min(limit, top - y - Math.max(0, region.height - height)))
    if (dy === offset) continue
    const text = range.at(dy)
    replace(range.start, range.length, text)
    shift += text.length - range.length
    range.length = text.length
    for (const item of region.items) item.y += dy - offset
    region.offset = dy
    changed = true
  }
  return changed
}
