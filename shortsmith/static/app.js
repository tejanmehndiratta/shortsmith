// Shortsmith web app. Text is always inserted as text nodes, never as HTML.
const $main = document.getElementById('main')
let timer, view = 0, meta

function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag)
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v)
    else if (k in el && !['list', 'style'].includes(k)) el[k] = v
    else el.setAttribute(k, v === true ? '' : v)
  }
  el.append(...kids.flat(9).filter(x => x != null && x !== false))
  return el
}
function toast(msg) {
  const t = document.getElementById('toast')
  t.textContent = msg; t.classList.add('show')
  clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove('show'), 4500)
}
async function api(path, method = 'GET', body) {
  const opt = { method }
  if (body instanceof FormData) opt.body = body
  else if (body) { opt.body = JSON.stringify(body); opt.headers = { 'Content-Type': 'application/json' } }
  const r = await fetch('/api' + path, opt)
  if (r.status === 401) {
    const key = prompt('Enter the API key for this server')
    if (key) { document.cookie = `shortsmith_key=${encodeURIComponent(key)};path=/;SameSite=Strict;max-age=31536000`; location.reload() }
  }
  if (r.status === 204) return null
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw Error(typeof data.detail === 'string' ? data.detail : data.detail?.[0] ? `${data.detail[0].loc.at(-1)}: ${data.detail[0].msg}` : `The request failed (${r.status}).`)
  return data
}
// Wrap a handler: lock the button, and show any error.
const act = fn => async e => {
  const b = e?.currentTarget; e?.preventDefault?.()
  if (b instanceof HTMLButtonElement) b.disabled = true
  try { await fn(e) } catch (err) { toast(err.message) } finally { if (b instanceof HTMLButtonElement) b.disabled = false }
}
const clock = s => { s = Math.max(0, s); const m = Math.floor(s / 60); return `${m}:${(s % 60).toFixed(1).padStart(4, '0')}` }
function seconds(text) {
  if (!text.trim()) return null
  const p = text.trim().split(':').map(Number)
  if (p.some(isNaN) || p.length > 3) throw Error(`"${text}" is not a time. Use a form like 12:30.`)
  return p.reduce((a, b) => a * 60 + b, 0)
}
const field = (label, input) => h('label', {}, h('span', {}, label), input)
const select = (opts, value) => { const s = h('select', {}, opts.map(([v, t]) => h('option', { value: v }, t))); s.value = value ?? opts[0][0]; return s }
const check = (label, checked) => { const i = h('input', { type: 'checkbox', checked }); return { i, el: h('label', { className: 'check' }, i, label) } }
const files = names => [['', 'None'], ...names.map(n => [n, n])]
const confirmDelete = what => confirm(`Delete ${what}? This cannot be undone.`)
const isBusy = s => ['queued', 'processing', 'rendering'].includes(s)

// Shared form for the look of a clip. Returns {el, extras, value()}.
function lookForm(o, lib) {
  let template = o.template || 'pop'
  const tiles = h('div', { className: 'tiles', role: 'group', 'aria-label': 'Caption style' }, meta.templates.map(t => {
    const word = s => t.upper ? s.toUpperCase() : s
    const b = h('button', { type: 'button', className: 'tile', 'aria-pressed': String(t.id === template), onclick: () => {
      template = t.id
      for (const x of tiles.children) x.setAttribute('aria-pressed', String(x === b))
    } }, h('span', { className: 'sample', style: `font-family:${t.font};color:#${t.color};${t.box ? `background:#${t.box}` : ''}` },
      t.id === 'single' ? '' : h('b', {}, word('Say')), h('b', { style: `color:#${t.active}` }, word('it'))), t.label)
    return b
  }))
  const layout = select([['auto', 'Auto: follow faces, else fit'], ['fill', 'Fill the screen'], ['fit', 'Fit with blurred edges'], ['square', 'Square'], ['game', 'Game: face cam on top']], o.layout)
  const pos = select([['bottom', 'Lower third'], ['middle', 'Middle'], ['top', 'Top']], o.caption_position)
  const caps = check('Show captions', o.captions ?? true), hook = check('Show hook title', o.show_hook ?? true)
  const cut = check('Cut long pauses', o.auto_cut), zoom = check('Zoom in on the speaker', o.auto_zoom), trans = check('Transitions on shot changes', o.transitions)
  const music = select(files(lib.music), o.music || ''), gameplay = select(files(lib.gameplay), o.gameplay || '')
  const vol = h('input', { type: 'range', min: 0, max: 0.6, step: 0.02 }); vol.value = o.music_volume ?? 0.12
  return {
    el: [field('Caption style', ''), tiles, h('div', { className: 'grid', style: 'margin-top:16px' }, field('Layout', layout), field('Caption position', pos))],
    extras: [h('div', { className: 'grid' }, caps.el, hook.el, cut.el, zoom.el, trans.el),
      h('div', { className: 'grid', style: 'margin-top:16px' }, field('Background music', music), field('Music volume', vol), field('Gameplay below the clip', gameplay))],
    value: () => ({ template, layout: layout.value, caption_position: pos.value, captions: caps.i.checked, show_hook: hook.i.checked, auto_cut: cut.i.checked, auto_zoom: zoom.i.checked, transitions: trans.i.checked, music: music.value, music_volume: +vol.value, gameplay: gameplay.value }),
  }
}
const PLATFORMS = ['YouTube Shorts', 'TikTok', 'Instagram Reels', 'X']
function platformPicks() {
  const cs = PLATFORMS.map(p => check(p, true))
  return { el: h('div', { className: 'row' }, cs.map(c => c.el)), value: () => PLATFORMS.filter((_, i) => cs[i].i.checked) }
}

function optionForm(lib) {
  const look = lookForm({}, lib)
  const length = select([['under30', 'Under 30 seconds'], ['under60', 'Under 60 seconds'], ['under90', 'Under 90 seconds'], ['under180', 'Under 3 minutes']], 'under60')
  const count = h('input', { type: 'number', min: 1, max: 20, value: 5 })
  const start = h('input', { placeholder: '0:00' }), end = h('input', { placeholder: 'End of video' })
  const lang = h('input', { placeholder: 'Detect, or a code like en', maxLength: 3 }), tr = h('input', { placeholder: 'e.g. Hindi', maxLength: 40 }), cta = h('input', { placeholder: 'e.g. Follow for part 2', maxLength: 80 })
  return {
    el: ranged => [h('div', { className: 'grid', style: 'margin-bottom:18px' }, field('Clip length', length), field('Most clips to make', count), ranged && field('Start at', start), ranged && field('Stop at', end)),
      look.el, h('details', {}, h('summary', {}, 'More options'), h('div', {}, look.extras, h('div', { className: 'grid', style: 'margin-top:16px' }, field('Spoken language', lang), field('Translate captions to', tr), field('Call to action at the end', cta))))],
    value: () => ({ ...look.value(), length: length.value, count: +count.value, start: seconds(start.value), end: seconds(end.value), language: lang.value.trim().toLowerCase() || null, translate_to: tr.value.trim(), cta: cta.value.trim() }),
  }
}

const pages = {
  async home() {
    const form = optionForm(await api('/library'))
    let file
    const url = h('input', { className: 'big', type: 'url', placeholder: 'https://', 'aria-label': 'Video link' })
    const pick = h('input', { type: 'file', accept: '.mp4,.mov,.webm,.mkv,.m4v', hidden: true, onchange: () => choose(pick.files[0]) })
    const label = h('span', {}, 'or drop a video file here')
    const choose = f => { if (f) { file = f; label.textContent = f.name; url.value = '' } }
    const drop = h('div', { className: 'drop', ondragover: e => { e.preventDefault(); drop.classList.add('over') }, ondragleave: () => drop.classList.remove('over'),
      ondrop: e => { e.preventDefault(); drop.classList.remove('over'); choose(e.dataTransfer.files[0]) } }, label, ' ', h('button', { type: 'button', onclick: () => pick.click() }, 'Choose file'), pick)
    url.oninput = () => { file = null; label.textContent = 'or drop a video file here' }
    const go = h('button', { className: 'hot big', onclick: act(async () => {
      const options = form.value()
      if (!file && !url.value.trim()) throw Error('Add a video link or choose a file first.')
      let body = { url: url.value.trim(), options }
      if (file) {
        go.textContent = 'Uploading…'
        const fd = new FormData(); fd.append('file', file)
        try { body = { ...await api('/uploads', 'POST', fd), options } } finally { go.textContent = 'Make clips' }
      }
      location.hash = '#/project/' + (await api('/projects', 'POST', body)).id
    }) }, 'Make clips')
    return [h('h1', {}, 'Turn a long video into shorts'), h('p', { className: 'mute' }, 'Paste a YouTube, Twitch, Kick or Vimeo link. Use videos you own or have permission to edit.'),
      h('div', { className: 'card' }, url, drop), h('div', { className: 'card' }, form.el(true)), go]
  },

  async projects(_, live) {
    const box = h('div', { className: 'list' })
    await live(async () => {
      const ps = await api('/projects')
      box.replaceChildren(...ps.map(p => h('a', { className: 'card item', href: '#/project/' + p.id },
        p.thumb_url ? h('img', { src: p.thumb_url, alt: '' }) : h('span', { className: 'ph' }),
        h('div', { className: 'grow' }, h('b', {}, p.title), h('div', { className: 'mute small' }, new Date(p.created * 1000).toLocaleString()),
          isBusy(p.status) ? h('div', { className: 'small' }, `${p.stage}, ${Math.round(p.progress)}%`) : p.status === 'failed' ? h('div', { className: 'small bad' }, 'Failed') : h('div', { className: 'small' }, `${p.clip_count} clip${p.clip_count === 1 ? '' : 's'}`)))))
      if (!ps.length) box.append(h('p', { className: 'mute' }, 'Nothing here yet. ', h('a', { href: '#/' }, 'Make your first clips.')))
      return ps.some(p => isBusy(p.status))
    })
    return [h('h1', {}, 'Projects'), h('br'), box]
  },

  async project([id], live) {
    const title = h('h1'), info = h('div'), clips = h('div', { className: 'clips' })
    let last
    await live(async () => {
      const p = await api('/projects/' + id)
      title.textContent = p.title
      info.replaceChildren(...[
        isBusy(p.status) && h('div', { className: 'card' }, h('div', { className: 'row' }, h('b', { className: 'grow' }, p.stage), `${Math.round(p.progress)}%`), h('br'), h('div', { className: 'bar' }, h('i', { style: `width:${p.progress}%` }))),
        p.status === 'failed' && h('div', { className: 'card' }, h('p', { className: 'bad' }, p.error), h('button', { onclick: act(async () => { await api(`/projects/${id}/retry`, 'POST'); route() }) }, 'Try again')),
        p.status === 'completed' && p.error && h('p', { className: 'mute small' }, p.error)].filter(Boolean))
      const key = JSON.stringify(p.clips.map(c => [c.id, c.status, c.version]))
      if (key !== last) { last = key; clips.replaceChildren(...p.clips.map(clipCard)) } // leave playing videos alone
      return isBusy(p.status) || p.clips.some(c => isBusy(c.status))
    })
    return [h('div', { className: 'row', style: 'align-items:start;margin-bottom:18px' }, h('div', { className: 'grow' }, title), h('button', { onclick: act(async () => { if (confirmDelete('this project and its clips')) { await api('/projects/' + id, 'DELETE'); location.hash = '#/projects' } }) }, 'Delete')), info, clips]
  },

  async studio([id], live) {
    const [c, lib] = await Promise.all([api('/clips/' + id), api('/library')])
    const look = lookForm(c.options, lib), preview = h('div', { className: 'sticky' })
    let version = -1, state
    const poll = () => live(async () => {
      const n = await api('/clips/' + id)
      if (n.version !== version || n.status !== state) {
        version = n.version; state = n.status
        preview.replaceChildren(...[n.video_url ? h('video', { src: n.video_url, poster: n.thumb_url, controls: true, playsInline: true }) : h('div', { className: 'frame' }, 'Not rendered yet'),
          isBusy(n.status) && h('p', {}, 'Rendering your changes…'), n.status === 'failed' && h('p', { className: 'bad' }, n.error),
          n.video_url && !isBusy(n.status) && h('a', { className: 'btn', href: n.video_url + '?download=1' }, 'Download')].filter(Boolean))
      }
      return isBusy(n.status)
    })
    await poll()
    const title = h('input', { value: c.title, maxLength: 200 }), hook = h('input', { value: c.hook, maxLength: 120 }), cta = h('input', { value: c.cta, maxLength: 80 })
    const desc = h('textarea', { rows: 3, value: c.description }), tags = h('input', { value: (c.hashtags || []).map(t => '#' + t).join(' ') })
    const start = h('input', { value: clock(c.start) }), end = h('input', { value: clock(c.end) })
    const phrases = []
    for (const w of c.words) { const p = phrases.at(-1); if (!p || p.length >= 7 || /[.!?]$/.test(p.at(-1).w)) phrases.push([w]); else p.push(w) }
    const inputs = phrases.map(p => h('input', { value: p.map(w => w.w).join(' '), 'aria-label': `Caption at ${clock(p[0].s)}` }))
    const words = () => phrases.flatMap((p, i) => {
      const t = inputs[i].value.trim().split(/\s+/).filter(Boolean)
      if (t.length === p.length) return p.map((w, j) => ({ ...w, w: t[j] }))
      const a = p[0].s, b = p.at(-1).e, total = t.join(' ').length + 1; let at = a
      return t.map(w => { const d = (b - a) * (w.length + 1) / total, r = { w, s: at, e: at + d }; at += d; return r })
    })
    const save = h('button', { className: 'hot', onclick: act(async () => {
      const body = { title: title.value, hook: hook.value, cta: cta.value, description: desc.value, hashtags: tags.value.split(/[\s,#]+/).filter(Boolean), options: look.value(), words: words() }
      // Times show one decimal, so only send them when they were edited.
      if (start.value !== clock(c.start)) body.start = seconds(start.value)
      if (end.value !== clock(c.end)) body.end = seconds(end.value)
      await api('/clips/' + id, 'PATCH', body)
      toast('Saved. Rendering the new version.')
      if (body.start != null || body.end != null) route(); else { state = null; await poll() }
    }) }, 'Save and render')
    return [h('div', { className: 'row', style: 'margin-bottom:18px' }, h('div', { className: 'grow' }, h('a', { href: '#/project/' + c.project_id }, 'Back to project'), h('h1', {}, 'Edit clip')), save),
      h('div', { className: 'studio' }, preview, h('div', {},
        h('div', { className: 'card' }, h('h2', {}, 'Text on screen'), h('div', { className: 'grid' }, field('Hook title', hook), field('Call to action', cta))),
        h('div', { className: 'card' }, h('h2', {}, 'Trim'), h('div', { className: 'grid' }, field('Starts at', start), field('Ends at', end)), h('p', { className: 'mute small', style: 'margin:10px 0 0' }, `Times are positions in the source video, which is ${clock(c.source_duration)} long.`)),
        h('div', { className: 'card' }, h('h2', {}, 'Look'), look.el, h('br'), look.extras),
        h('div', { className: 'card' }, h('h2', {}, 'Captions'), h('div', { className: 'phrases' }, inputs.map((x, i) => h('div', { className: 'phrase' }, h('span', { className: 'mute small' }, clock(phrases[i][0].s)), x)))),
        h('div', { className: 'card list' }, h('h2', {}, 'Post details'), field('Title', title), field('Description', desc), field('Hashtags', tags), h('p', { className: 'mute small' }, `Score ${c.score}. ${c.reason}`))))]
  },

  async calendar() {
    const posts = await api('/posts'), days = Map.groupBy(posts, p => new Date(p.due * 1000).toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' }))
    return [h('h1', {}, 'Schedule'), h('p', { className: 'mute' }, 'At its scheduled time, each clip is sent to the publishing webhook in Settings. Shortsmith must be running then.'),
      posts.length ? [...days].map(([day, ps]) => h('div', { className: 'card' }, h('h2', {}, day), h('div', { className: 'list' }, ps.map(p => h('div', { className: 'row' },
        h('span', { className: 'mute' }, new Date(p.due * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })),
        h('div', { className: 'grow' }, h('a', { href: '#/project/' + p.project_id }, p.title), h('div', { className: 'small mute' }, (p.platforms || []).join(', ')), p.error && h('div', { className: 'small bad' }, p.error)),
        h('span', { className: p.status === 'sent' ? 'good' : p.status === 'failed' ? 'bad' : '' }, { scheduled: 'Scheduled', sending: 'Sending', sent: 'Sent', failed: 'Failed' }[p.status]),
        h('button', { onclick: act(async () => { await api('/posts/' + p.id, 'DELETE'); route() }) }, 'Remove'))))))
        : h('p', {}, 'Nothing is scheduled. Open a project and choose Schedule on a clip.')]
  },

  async automations() {
    const [list, lib] = await Promise.all([api('/automations'), api('/library')])
    const url = h('input', { type: 'url', placeholder: 'https://www.youtube.com/@channel/videos' }), form = optionForm(lib)
    const post = check('Schedule finished clips automatically', false), min = h('input', { type: 'number', min: 0, max: 100, value: 70 }), plats = platformPicks()
    return [h('h1', {}, 'Channels'), h('p', { className: 'mute' }, 'Shortsmith checks each channel every 30 minutes and clips new uploads. Videos already on the channel are skipped.'),
      list.map(a => h('div', { className: 'card row' }, h('div', { className: 'grow' }, h('b', {}, a.url), h('div', { className: 'small mute' }, a.last_check ? 'Last checked ' + new Date(a.last_check * 1000).toLocaleString() : 'Not checked yet'), a.error && h('div', { className: 'small bad' }, a.error)),
        h('button', { onclick: act(async () => { await api(`/automations/${a.id}/toggle`, 'POST'); route() }) }, a.enabled ? 'Pause' : 'Resume'),
        h('button', { onclick: act(async () => { if (confirmDelete('this channel')) { await api('/automations/' + a.id, 'DELETE'); route() } }) }, 'Delete'))),
      h('div', { className: 'card' }, h('h2', {}, 'Watch a channel'), field('Channel or playlist link', url), h('br'), form.el(false), h('br'),
        h('div', { className: 'list' }, post.el, plats.el, h('div', { className: 'grid' }, field('Lowest score to schedule', min))), h('br'),
        h('button', { className: 'hot', onclick: act(async () => { await api('/automations', 'POST', { url: url.value, options: { ...form.value(), platforms: plats.value() }, auto_post: post.i.checked, min_score: +min.value }); route() }) }, 'Watch channel'))]
  },

  async library() {
    const lib = await api('/library')
    const section = (kind, title, note, accept) => {
      const f = h('input', { type: 'file', accept, hidden: true, onchange: act(async () => { if (!f.files[0]) return; const fd = new FormData(); fd.append('file', f.files[0]); toast('Uploading…'); await api('/library/' + kind, 'POST', fd); toast('Added.'); route() }) })
      return h('div', { className: 'card' }, h('div', { className: 'row' }, h('div', { className: 'grow' }, h('h2', { style: 'margin:0' }, title), h('p', { className: 'mute small' }, note)), h('button', { onclick: () => f.click() }, 'Add file'), f),
        h('div', { className: 'list' }, lib[kind].map(n => h('div', { className: 'row' }, h('span', { className: 'grow' }, n), h('button', { onclick: act(async () => { if (confirmDelete(n)) { await api(`/library/${kind}/${encodeURIComponent(n)}`, 'DELETE'); route() } }) }, 'Delete')))))
    }
    return [h('h1', {}, 'Library'), h('p', { className: 'mute' }, 'Add music and gameplay footage that you have the right to use.'),
      section('music', 'Music', 'MP3, WAV, M4A, OGG or FLAC', '.mp3,.wav,.m4a,.ogg,.flac'), section('gameplay', 'Gameplay', 'Plays below the main video', '.mp4,.mov,.webm,.mkv,.m4v')]
  },

  async settings() {
    const s = await api('/settings')
    const model = select(['tiny', 'base', 'small', 'medium', 'large-v3-turbo', 'large-v3'].map(x => [x, x]), s.whisper_model), device = select([['cpu', 'Processor (works everywhere)'], ['cuda', 'NVIDIA GPU (needs CUDA libraries)']], s.whisper_device)
    const prov = select([['ollama', 'Ollama on this computer'], ['openai', 'OpenAI-compatible server'], ['off', 'Off: use simple scoring']], s.llm_provider)
    const url = h('input', { value: s.llm_url }), name = h('input', { value: s.llm_model, placeholder: 'Smallest installed Ollama model' }), pub = h('input', { value: s.publish_webhook, placeholder: 'https://' }), done = h('input', { value: s.done_webhook, placeholder: 'https://' })
    return [h('h1', {}, 'Settings'), h('br'),
      h('div', { className: 'card' }, h('h2', {}, 'Speech recognition'), h('div', { className: 'grid' }, field('Model', model), field('Run on', device)), h('p', { className: 'mute small', style: 'margin:10px 0 0' }, 'Larger models are more accurate and slower. A model downloads the first time it is used.')),
      h('div', { className: 'card' }, h('h2', {}, 'Choosing moments and translating'), h('div', { className: 'grid' }, field('Language model', prov), field('Address', url), field('Model name', name))),
      h('div', { className: 'card list' }, h('h2', {}, 'Webhooks'), field('Publishing webhook: receives each scheduled clip', pub), field('Finished webhook: called when a project completes', done)),
      h('button', { className: 'hot', onclick: act(async () => { await api('/settings', 'PUT', { whisper_model: model.value, whisper_device: device.value, llm_provider: prov.value, llm_url: url.value, llm_model: name.value.trim(), publish_webhook: pub.value, done_webhook: done.value }); toast('Settings saved.') }) }, 'Save settings')]
  },
}

function clipCard(c) {
  const sched = h('div', { className: 'list', hidden: true })
  const openSchedule = () => {
    sched.hidden = !sched.hidden
    if (sched.childNodes.length) return
    const d = new Date(Date.now() + 3600e3), at = h('input', { type: 'datetime-local', value: new Date(d - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 16) }), plats = platformPicks()
    sched.append(field('Post at', at), plats.el, h('button', { className: 'hot', onclick: act(async () => {
      if (!at.value) throw Error('Choose a date and time.')
      await api('/posts', 'POST', { clip_id: c.id, due: new Date(at.value) / 1000, platforms: plats.value() }); sched.hidden = true; toast('Scheduled.')
    }) }, 'Add to schedule'))
  }
  const ready = c.video_url && !isBusy(c.status)
  return h('article', { className: 'card clip' },
    c.video_url ? h('video', { className: 'frame', src: c.video_url, poster: c.thumb_url, controls: true, preload: 'none', playsInline: true }) : h('div', { className: 'frame' }, c.status === 'failed' ? 'Failed' : 'Rendering…'),
    h('div', { className: 'body' }, h('div', { className: 'row small' }, h('span', { className: 'score', title: c.reason }, c.score), h('span', { className: 'mute' }, `${Math.round(c.length || c.end - c.start)} seconds`)),
      h('h3', {}, c.title), c.error && h('p', { className: 'small bad' }, c.error),
      h('div', { className: 'row' }, h('a', { className: 'btn', href: '#/studio/' + c.id }, 'Edit'), ready && h('a', { className: 'btn', href: c.video_url + '?download=1' }, 'Download'), ready && h('button', { onclick: openSchedule }, 'Schedule')), sched))
}

async function route() {
  const [name = '', ...args] = location.hash.replace(/^#\/?/, '').split('/'), mine = ++view
  clearTimeout(timer)
  // live(fn): run now, then again every two seconds for as long as fn returns true and the page is open.
  const live = async fn => {
    if (mine !== view) return
    clearTimeout(timer)
    const loop = async () => { try { if (await fn() && mine === view) timer = setTimeout(loop, 2000) } catch (e) { if (mine === view) { toast(e.message); timer = setTimeout(loop, 6000) } } }
    if (await fn() && mine === view) timer = setTimeout(loop, 2000)
  }
  const tab = { '': '#/', project: '#/projects', studio: '#/projects' }[name] ?? '#/' + name
  for (const a of document.querySelectorAll('nav a')) a.classList.toggle('on', a.getAttribute('href') === tab)
  try {
    meta ??= await api('/meta')
    const content = await (pages[name || 'home'] ?? (async () => [h('h1', {}, 'Page not found')]))(args, live)
    if (mine === view) $main.replaceChildren(...content.flat(9).filter(Boolean))
  } catch (e) { if (mine === view) $main.replaceChildren(h('h1', {}, 'Something went wrong'), h('p', {}, e.message)) }
}
addEventListener('hashchange', route)
route()
