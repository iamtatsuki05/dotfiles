import assert from 'node:assert/strict'
import test from 'node:test'
import { submit } from '../scripts/gemini_task_web/extension/task.mjs'
import { prepare } from '../scripts/gemini_task_web/extension/page.mjs'

const url = 'https://geminiweb-pa.clients6.google.com/v1/processSession'
const app = 'Demo Mac 2'
const prompt = '確認文字列のみ'
const query = { app, prompt, model: 'neon', effort: 'high' }
const visible = entry => ({ getClientRects: () => [1], ...entry })
const invoke = (fn, ...args) => Function('return (' + fn.toString() + ')')()(...args)

function fixture(t, { label, mode = 40, target = app, api = 'xhr', original, binaryReply, followup, modelURL, late }) {
  const globals = Object.getOwnPropertyDescriptors(globalThis)
  const root = []
  root[42] = label
  root[24] = [['custom_mcp__example', 'read_file']]
  const reply = JSON.stringify([[1, binaryReply ?? [[[null], [0, 0, 0, 0, 0, 0, [[0, 0, 0, [0, 0, 0, root]]]]]]]])
  const task = []
  task[9] = [['custom_mcp__example', target]]
  task[49] = mode
  task[80] = 1
  task[83] = 1
  const message = []
  message[7] = [0, 0, 0, 0, [task]]
  const body = original ?? new URLSearchParams({ count: '2', req0___data__: JSON.stringify([message]),
    req1___data__: JSON.stringify([[...Array(10),[prompt]]]) }).toString()
  const sent = []
  const fetch = async (input, init) => {
    if (init.method === 'POST') sent.push(init.body)
    return { clone: () => ({ text: async () => reply }) }
  }
  const XHR = class {
    open(method, dest) { this.method = method; if (dest.includes('CVER=')) sent.handshake = dest }
    send(data) {
      if (this.method === 'POST') sent.push(data)
      else {
        this.responseText = '123\n' + reply + '\n'
        this.load()
      }
    }
    addEventListener(type, handler) { this[type] = handler }
  }
  const originalOpen = XHR.prototype.open
  const originalSend = XHR.prototype.send
  const send = visible({ innerText: '', ariaLabel: 'プロンプトを送信', click() {
    if (api === 'fetch') {
      window.fetch(url, {method:'POST', body})
      window.fetch(url, {method:'GET'})
    } else {
      if (modelURL) {
        const setup = new XMLHttpRequest()
        setup.open('POST',modelURL)
        setup.send('count=0')
      }
      const xhr = new XMLHttpRequest()
      xhr.open('POST', url + '?VER=8')
      try { xhr.send(body) } catch {
        if (late) {
          const observation = new XMLHttpRequest()
          observation.open('GET', url)
          setTimeout(() => observation.send(), 850)
        }
        return
      }
      if (followup) {
        const second = new XMLHttpRequest()
        second.open('POST', url + '?VER=8')
        try { second.send(followup) } catch { return }
      }
      const down = new XMLHttpRequest()
      down.open('GET', url)
      down.send()
    }
  }})
  const editor = { innerText: app + ' ' + prompt, querySelector: () => ({innerText: app}) }
  const doc = {
    querySelectorAll: () => [visible({innerText: 'Task', ariaPressed:'true'}), send,
      ...(late && Date.now() - started < 850 ? [visible({ariaLabel:'回答を停止',innerText:''})] : [])],
    querySelector: s => s.includes('textbox') ? editor : {innerText: 'answer'},
  }
  const started = Date.now()
  Object.assign(globalThis, {window: {fetch}, XMLHttpRequest: XHR, document: doc,
    location: new URL('https://gemini.google.com/app/fixture')})
  t.after(() => {
    assert.equal(XHR.prototype.open, originalOpen)
    assert.equal(XHR.prototype.send, originalSend)
    assert.equal(window.fetch, fetch)
    for (const key of ['window', 'XMLHttpRequest', 'document', 'location']) {
      if (globals[key]) Object.defineProperty(globalThis, key, globals[key])
      else delete globalThis[key]
    }
  })
  return sent
}

for (const api of ['fetch', 'xhr']) {
  test(api + ' sends just the selected Task effort; observes a separate response label', async t => {
    const sent = fixture(t, {api, label:'Neon High'})
    const out = await invoke(submit, query)
    assert.equal(sent.length, 1)
    const form = new URLSearchParams(sent[0])
    const config = JSON.parse(form.get('req0___data__'))[0][7][4][0]
    assert.equal(config[49], 40)
    assert.equal(config[80], 2)
    assert.deepEqual(config[9], [['custom_mcp__example', app]])
    assert.equal(JSON.parse(form.get('req1___data__'))[0][10][0], prompt)
    assert.equal(out.verification, 'matched')
    assert.equal(out.reported_model, 'Neon High')
    assert.deepEqual(out.tools, ['read_file'])
  })
}

for (const [label, verdict] of [['Neon','unknown'], ['Neon Low','mismatch'], ['Helium High','mismatch']]) {
  test('no false positive for ' + label, async t => {
    fixture(t, {label})
    const out = await invoke(submit, query)
    assert.equal(out.verification, verdict)
  })
}

for (const options of [{mode:0}, {target:'Demo Mac'}, {original:'count=2'}, {original:'req0___data__=[]'}, {original:{}}]) {
  test('no send on mismatch ' + JSON.stringify(options), async t => {
    const sent = fixture(t, options)
    const out = await invoke(submit, query)
    assert.ok(out.error)
    assert.equal(sent.length, 0)
  })
}

test('a Japanese usage page preserves both windows; account mismatch fails', async t => {
  fixture(t, {})
  document.body = {innerText:'現在の使用量\n5% 使用中\n1:18にリセット\n1 週間の上限\n1月5日の16:18にリセットされます\n12% 使用中'}
  document.querySelectorAll = s => s === 'a[href*="accounts.google.com/SignOutOptions"]'
    ? [visible({ariaLabel:'Google アカウント: Example（test@example.invalid） Pro'})]
    : [visible({innerText:'現在の使用量'})]
  const hash = await crypto.subtle.digest('SHA-256',new TextEncoder().encode('test@example.invalid'))
  const identity = Buffer.from(hash).toString('hex')
  const {usage} = await invoke(prepare, {command:'usage',identity})
  assert.equal(usage.current.used_ratio, 0.05)
  assert.equal(usage.weekly.used_ratio, 0.12)
  assert.match(usage.weekly.reset_label, /16:18/)
  assert.equal((await invoke(prepare,{command:'usage',identity:'incorrect'})).status,'not_sent')
})

for (const direct of [true, false]) {
  test('expanded sidebar and ' + (direct ? 'automatic app chip' : 'exact mention menu item'), async t => {
    fixture(t, {})
    const email = 'test@example.invalid'
    const identity = Buffer.from(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(email))).toString('hex')
    const choose = () => { editor.chip = true; editor.innerText = '\ufeff' + app + '\ufeff ' }
    const editor = visible({innerText:'', focus(){},
      querySelector: () => editor.chip ? {innerText:app} : null,
      querySelectorAll: () => editor.chip ? [app] : [],
      dispatchEvent(event) {editor.innerText += event.clipboardData.data},
    })
    const task = visible({innerText:'Task', ariaPressed:'true'})
    const menu = visible({innerText:'Neon',ariaLabel:'現在のモデル: Neon',ariaExpanded:'false',
      click() {this.ariaExpanded = this.ariaExpanded === 'false' ? 'true' : 'false'}})
    const models = [visible({innerText:'詳しい分析\nNeon', ariaChecked:'true', querySelector:()=>null})]
    const account = visible({innerText:'Example\ntest@example.invalid'})
    const items = [visible({ariaLabel:'Demo Mac',click(){assert.fail('wrong app')}}),visible({ariaLabel:app,click:choose})]
    const map = {
      'a[href*="accounts.google.com/SignOutOptions"]':[account],
      'button':[task,visible({innerText:'', ariaLabel:'プロンプトを送信'})],
      'button[aria-label]':[menu],
      '[role=menuitemradio]':models,
      '[role=textbox][contenteditable=true]':[editor],
      '[id^="at-mentions-v2-item-"][role=menuitem]':direct ? [] : items,
    }
    document.querySelectorAll = s => map[s] || []
    document.querySelector = () => null
    document.execCommand = () => { if (direct) choose() }
    window.getSelection = () => ({selectAllChildren(){},collapseToEnd(){}})
    globalThis.DataTransfer = class {setData(_,data){this.data=data}}
    globalThis.ClipboardEvent = class {constructor(_,data){Object.assign(this,data)}}
    t.after(()=>{delete globalThis.DataTransfer;delete globalThis.ClipboardEvent})
    assert.deepEqual(await invoke(prepare,{...query,identity,command:'run'}),{status:'prepared'})
  })
}

function proto(fields) {
  function integer(v) {
    return v >= 128 ? [(v & 127) | 128,...integer(Math.floor(v/128))] : [v]
  }
  return Buffer.concat(fields.map(([tag, value]) => {
    if (typeof value === 'number') return Buffer.from([...integer(tag*8),...integer(value)])
    const payload = Buffer.from(value)
    return Buffer.concat([Buffer.from([...integer(tag*8+2), ...integer(payload.length)]), payload])
  }))
}
const envelope = (ids,data) => ids.reduceRight((v,id)=>proto([[id,v]]),data)
const appId = 'custom_mcp__test'
const appMessage = name => proto([[1,appId],[2,name]])
const configMessage = (v,name=app)=>envelope([1,8,5,1],proto([[1,'X'.repeat(150)],[10,appMessage(name)],[50,40],[81,v],[84,1]]))
const labelMessage = label => envelope([2,7,4,4],proto([[43,label],[25,envelope([1],appMessage('read_file'))]])).toString('base64')
const inputMessage = envelope([1,11,1],prompt).toString('base64')
const chromeForm = (config,together) => new URLSearchParams({
  count:together?'2':'1',ofs:'0',req0___data__:config.toString('base64'),
  ...(together?{req1___data__:inputMessage}:{})
}).toString()

for (const together of [true,false]) {
  test('binary WebChannel config; separate input: ' + !together,async t=>{
    const header = v => proto([[1,1],[5,'fixture-model'],[15,3],[16,v],[17,'fixture-id']]).toString('base64')
    const form = v => url + '?CVER=22&%24httpHeaders=before%0D%0Ax-goog-ext-525001261-bin%3A' + encodeURIComponent(header(v)) + '%0D%0Aafter&x=1'
    const followup = together ? undefined : new URLSearchParams({count:'1',ofs:'1',req0___data__:inputMessage}).toString()
    const sent = fixture(t,{original:chromeForm(configMessage(1),together),binaryReply:[labelMessage('Neon High')],followup,modelURL:form(1)})
    const out = await invoke(submit,query)
    assert.equal(out.status,'completed',out.error)
    assert.equal(sent.handshake, form(2))
    assert.equal(sent[0],'count=0')
    assert.equal(sent[1],chromeForm(configMessage(2),together))
    if (!together) assert.equal(sent[2],followup)
    assert.equal(out.verification,'matched')
    assert.equal(out.sent_effort,'high')
    assert.deepEqual(out.tools,['read_file'])
  })
}

test('binary WebChannel refuses a different connector before sending',async t=>{
  const sent = fixture(t,{original:chromeForm(configMessage(1,'Other'),true)})
  const out=await invoke(submit,query)
  assert.equal(sent.length,0)
  assert.equal(out.status,'outcome_unknown')
  assert.match(out.error,/connector/)
})

for (const together of [true,false]) {
  test('refuses extra instructions in the actual input, combined: ' + together,async t=>{
    const data = new URLSearchParams(chromeForm(configMessage(1),together))
    const unexpected = envelope([1,11,1],'other instruction: ' + prompt).toString('base64')
    if (together) data.set('req1___data__',unexpected)
    const followup = together ? undefined : new URLSearchParams({count:'1',ofs:'1',req0___data__:unexpected}).toString()
    const sent = fixture(t,{original:data.toString(),followup})
    const out=await invoke(submit,query)
    assert.equal(sent.length,together ? 0 : 1)
    assert.match(out.error,/prompt/)
  })
}

for (const [kind,wrap] of [
  ['direct', payload => payload],
  ['wrapped', payload => envelope([1],payload)],
  ['Chrome field 2', payload => envelope([2],payload)]
]) {
  test('binary '+kind+' typed messages use the same Task and input checks', async t=>{
    const make = v => wrap(proto([[1,1],[8,envelope([5,1],proto([[10,appMessage(app)],[50,40],[81,v],[84,1]]))]]))
    const body = new URLSearchParams(chromeForm(make(1),true))
    body.set('req1___data__',wrap(envelope([11,1],prompt)).toString('base64'))
    const sent=fixture(t,{original:body.toString(),binaryReply:[labelMessage('Neon High')]})
    const out=await invoke(submit,query)
    assert.equal(out.verification,'matched',out.error)
    body.set('req0___data__',make(2).toString('base64'))
    assert.equal(sent[0],body.toString())
  })
}

test('ambiguous binary config is rejected without logging content', async t=>{
  const config = configMessage(1)
  const sent = fixture(t,{original:chromeForm(Buffer.concat([config,config]),true)})
  const out=await invoke(submit,query)
  assert.equal(sent.length,0)
  assert.equal(out.status,'outcome_unknown')
  assert.match(out.error,/envelope/)
  assert.ok(!out.error.includes(appId) && !out.error.includes(prompt))
})

for (const tag of [3,999]) test('unrecognized wrapper '+tag+' cannot dispatch a task', async t => {
  const nested = envelope([tag,8,5,1],proto([[10,appMessage(app)],[50,40],[81,1],[84,1]]))
  const sent=fixture(t,{original:chromeForm(nested,true)})
  const out=await invoke(submit,query)
  assert.equal(sent.length,0)
  assert.equal(out.status,'outcome_unknown')
  assert.match(out.error,/envelope/)
})

test('observed field 2 envelope still requires a verified Task and exact app', async t => {
  const nested = envelope([2,8,5,1],proto([[10,appMessage('Other')],[50,40],[81,1],[84,1]]))
  const sent = fixture(t,{original:chromeForm(nested,true)})
  const out = await invoke(submit,query)
  assert.equal(sent.length,0)
  assert.equal(out.status,'outcome_unknown')
  assert.match(out.error,/connector/)
})

const browserConfig = (level,name=app) => envelope([2],proto([[1,1],[9,envelope([5,1],
  proto([[10,appMessage(name)],[50,40],[81,level],[84,1]]))]]))

test('Chrome 2 / 1:0,9:2 envelope updates only the verified Task',async t=>{
  const sent=fixture(t,{original:chromeForm(browserConfig(1),true),binaryReply:[labelMessage('Neon High')]})
  const out=await invoke(submit,query)
  assert.equal(out.status,'completed',out.error)
  assert.deepEqual(sent,[chromeForm(browserConfig(2),true)])
  assert.equal(out.verification,'matched')
})

test('Chrome 2/9 envelope refuses a different app',async t=>{
  const sent=fixture(t,{original:chromeForm(browserConfig(1,'Other'),true)})
  const out=await invoke(submit,query)
  assert.equal(sent.length,0)
  assert.match(out.error,/connector/)
})

test('a late page response is retained after an unrecognized 2/9/1 packet without claiming High', async t=>{
  const control = envelope([2],proto([[1,1],[9,envelope([1],'opaque')]]))
  const original = new URLSearchParams({count:'1',ofs:'0',req0___data__:control.toString('base64')}).toString()
  const sent = fixture(t,{original,label:'Neon High',late:true})
  const out = await invoke(submit,query)
  assert.equal(sent.length,0)
  assert.equal(out.status,'outcome_unknown')
  assert.equal(out.reported_model,'Neon High')
  assert.equal(out.verification,'unknown')
  assert.equal(out.text,'answer')
  assert.equal(out.url,'https://gemini.google.com/app/fixture')
  assert.equal(out.sent_effort,undefined)
  assert.ok(!JSON.stringify(out).includes('opaque'))
})
