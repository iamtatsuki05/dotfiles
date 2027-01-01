// Serialized by chrome.scripting. It runs only for the prepared Task, never on a user's existing tab.
export async function submit(q) {
  const channel = "https://geminiweb-pa.clients6.google.com/v1/processSession"
  const matches = url => typeof url === "string" && url.split("?",1)[0] === channel
  const level = {low: 1, medium: 4, high: 2}[q.effort]
  const clean = s => s.replace(/[\s\uFEFF]+/gu," ").trim()
  const buttons = () => [...document.querySelectorAll("button")].filter(b => b.getClientRects().length)
  const task = buttons().find(b => /^(Task|タスク)$/.test(b.innerText.trim()) && b.ariaPressed === "true")
  const send = buttons().find(b => /^(プロンプトを送信|Send message|Submit)$/i.test(b.ariaLabel) && !b.disabled)
  const editor = document.querySelector('[role=textbox][contenteditable=true]')
  if (!task || !send || !editor || ![1,2,4].includes(level) || !q.prompt ||
      clean(editor.innerText) !== clean(q.app+" "+q.prompt) ||
      editor.querySelector(".inline-chip-label")?.innerText.trim() !== q.app)
    return {status:"not_sent", error:"Check the Task, app and prompt in Gemini"}

  const result = {app:q.app, status:"outcome_unknown", verification:"unknown", tools:[]}
  let failure, sent = false
  const xhr = XMLHttpRequest.prototype
  const open = xhr.open, transmit = xhr.send, fetch = window.fetch
  const requests = new WeakMap()

  // Web2API uses JSPB arrays; Chrome uses the corresponding binary field numbers (+1).
  // Keep all other fields byte-for-byte, including fields unknown to this client.
  function reject(stage) {
    failure ||= "Cannot verify " + stage + ". No automatic retry."
    throw Error(failure)
  }
  function decode(value) {
    return atob(value.replaceAll("-", "+").replaceAll("_", "/").replace(/\.+$/, ""))
  }
  function encode(bytes, sample) {
    let data = btoa(bytes)
    if (/[-_.]/.test(sample)) data = data.replaceAll("+","-").replaceAll("/","_")
    if (sample.endsWith(".")) return data.replaceAll("=",".")
    return sample.endsWith("=") ? data : data.replace(/=+$/,"")
  }
  const text = bytes => new TextDecoder().decode(Uint8Array.from(bytes, c => c.charCodeAt(0)))
  const pack = n => String.fromCharCode(n < 128 ? n : (n & 127) | 128) +
    (n < 128 ? "" : pack(Math.floor(n/128)))
  function fields(bytes) {
    let offset = 0
    function integer() {
      let value = 0
      for (let n = 0; n < 10 && offset < bytes.length; n++) {
        const b = bytes.charCodeAt(offset++)
        value += (b & 127) * 128 ** n
        if (b < 128) return value
      }
      throw Error("Invalid integer")
    }
    const items = []
    while (offset < bytes.length) {
      const tag = integer(), id = Math.floor(tag/8), type = tag % 8
      const start = offset
      if (!id || id > 0x1fffffff) throw Error("Invalid field")
      if (type === 0) {
        const value = integer()
        items.push({id,type,start,end:offset,value})
      } else {
        const length = type === 2 ? integer() : type === 1 ? 8 : type === 5 ? 4 : -1
        if (length < 0 || length > bytes.length - offset) throw Error("Invalid size")
        const value = bytes.slice(offset,offset+length)
        offset += length
        items.push({id,type,start,end:offset,value})
      }
    }
    return items
  }
  function field(bytes,id,type=2) {
    const entries = fields(bytes).filter(v => v.id === id)
    if (entries.length !== 1 || entries[0].type !== type) throw Error("field " + id)
    return entries[0]
  }
  const at = (bytes, ...path) => path.reduce((data,id)=>field(data,id).value,bytes)
  function edit(bytes, path, change) {
    if (!path.length) return change(bytes)
    const item = field(bytes,path[0])
    const changed = edit(item.value,path.slice(1),change)
    return bytes.slice(0,item.start) + pack(changed.length) + changed + bytes.slice(item.end)
  }
  function setLevel(bytes,id) {
    const item = field(bytes,id,0)
    if (![1,2,4].includes(item.value)) reject("thinking level")
    return bytes.slice(0,item.start) + pack(level) + bytes.slice(item.end)
  }

  // Match just the model field in the WebChannel handshake. Never decode the header block.
  function modelURL(url) {
    if (!matches(url) || !/[?&]CVER=/.test(url)) return url
    return url.replace(/(x-goog-ext-525001261-bin%3a(?:%20)?)([^&]*?)(?=%0d|%0a|&|$)/i, (_,prefix,value) => {
      try {
        const original = decodeURIComponent(value)
        return prefix + encodeURIComponent(encode(setLevel(decode(original),16),original))
      } catch { reject("model settings") }
    })
  }

  // Identify a single typed message, not an arbitrary occurrence inside user text.
  function envelope(bytes, tag) {
    const outer = fields(bytes)
    function shape(entries) {
      return entries.slice(0,12).map(f=>f.id+":"+f.type).join(",")
    }
    const direct = outer.filter(f=>f.id === tag)
    if (direct.length === 1 && direct[0].type === 2) return []
    // Chrome's binary WebChannel can use field 2 for the outer message.
    if (!direct.length && outer.length === 1 && [1,2].includes(outer[0].id) && outer[0].type === 2) {
      const inner = fields(outer[0].value)
      if (inner.filter(f=>f.id === tag && f.type === 2).length === 1) return [outer[0].id]
      reject("envelope " + tag + " (" + shape(outer) + " / " + shape(inner) + ")")
    }
    reject("envelope " + tag + " (" + shape(outer) + ")")
  }
  // A 2/9/1 packet alone is not evidence of a generation request.
  function settingsPath(bytes) {
    const outer = fields(bytes)
    if (outer.length === 1 && outer[0].id === 2 && outer[0].type === 2) {
      const inner = fields(outer[0].value)
      if (inner.length === 2 && inner[0].id === 1 && inner[0].type === 0 &&
          inner[1].id === 9 && inner[1].type === 2) {
        const payload = fields(inner[1].value)
        if (payload.length === 1 && payload[0].id === 1 && payload[0].type === 2)
          reject("Task settings in 2/9/1")
        if (inner[0].value !== 1) reject("2/9 discriminator")
        return [2,9,5,1]
      }
    }
    const path = [...envelope(bytes,8),8,5]
    const block = at(bytes,...path)
    if (!fields(block).some(f=>f.id === 50)) path.push(1)
    return path
  }
  function binaryConfig(raw) {
    const bytes = decode(raw)
    const path = settingsPath(bytes)
    const updated = edit(bytes, path, config => {
      if (field(config,50,0).value !== 40 || field(config,84,0).value !== 1) reject("Task mode")
      const linked = at(config,10)
      const name = fields(linked).map(f => f.id+":"+f.type).slice(0,8).join(",")
      try {
        if (!at(linked,1).startsWith("custom_mcp__") || text(at(linked,2)) !== q.app) reject("MCP connector")
      } catch { reject("MCP connector fields (" + name + ")") }
      return setLevel(config,81)
    })
    return encode(updated,raw)
  }
  // Only emit field numbers and wire types for unsupported packets.
  function layout(raw) {
    const rows = []
    function visit(data,path) {
      if (rows.length >= 16 || path.length > 6) return
      let entries
      try { entries = fields(data) } catch { return }
      if (!entries.length) return
      rows.push([path.join("."),entries.slice(0,24).map(f=>f.id+":"+f.type).join(",")])
      if (entries.some(f=>f.id === 50)) return
      for (const f of entries) {
        if (f.type === 2 && f.id <= 16) visit(f.value,[...path,f.id])
      }
    }
    try { visit(decode(raw),[]) } catch { return [] }
    return rows
  }
  function checkInput(raw) {
    let value
    try {
      if (raw.startsWith("[")) value = JSON.parse(raw)?.[0]?.[10]?.[0]
      else {
        const bytes = decode(raw)
        value = text(at(bytes,...envelope(bytes,11),11,1))
      }
    } catch { reject("prompt format") }
    const normalize = s => s.replace(/\r\n?/g, "\n").trim()
    if (typeof value !== "string") reject("prompt format")
    const actual = normalize(value)
    const expected = normalize(q.prompt)
    const mention = "@" + q.app + " "
    if (actual !== expected && !(actual.startsWith(mention) &&
        normalize(actual.slice(mention.length)) === expected)) reject("prompt text")
  }
  let awaitingInput = false
  function bodyForTask(body) {
    if (failure || (typeof body !== "string" && !(body instanceof URLSearchParams))) reject("request format")
    const data = new URLSearchParams(body)
    if (data.toString() === "count=0") return body
    if (data.getAll("req0___data__").length !== 1) reject("request envelope")
    const raw = data.get("req0___data__")
    const count = data.get("count")
    const json = raw.startsWith("[")
    if (sent && count === "1") {
      try {
        const end = json ? raw === "[null,null,null,[1]]" : decode(raw) === "\x22\x02\x08\x01"
        if (end) return body
        if (awaitingInput && data.get("ofs") === "1") {
          checkInput(raw)
          awaitingInput = false
          return body
        }
      } catch { reject("follow-up frame") }
    }
    if (sent || !["1","2"].includes(count) || data.getAll("req1___data__").length !== Number(count)-1)
      reject("request count")
    const diagnostics = () => {
      result.layout = [raw, data.get("req1___data__")].filter(Boolean).map(layout)
    }
    try {
      if (json) {
        const message = JSON.parse(raw)
        const config = message?.[0]?.[7]?.[4]?.[0]
        if (!Array.isArray(config) || config[49] !== 40 || config[83] !== 1) reject("Task mode")
        const app = config[9]?.[0]
        if (config[9]?.length !== 1 || typeof app?.[0] !== "string" ||
            !app[0].startsWith("custom_mcp__") || app[1] !== q.app) reject("MCP connector")
        config[80] = level
        data.set("req0___data__", JSON.stringify(message))
      } else {
        data.set("req0___data__", binaryConfig(raw))
      }
      if (count === "2") checkInput(data.get("req1___data__"))
    } catch (error) {
      if (!json) diagnostics()
      const fieldNumber = /^field \d+$/.test(error.message) ? " " + error.message : ""
      reject((json ? "JSON settings" : "binary settings") + fieldNumber)
    }
    awaitingInput = count === "1"
    sent = true
    result.task = true
    result.sent_effort = q.effort
    return data.toString()
  }

  function binaryResponse(raw) {
    try {
      const envelope = at(decode(raw),2)
      for (const entry of fields(envelope).filter(x=>x.id === 7 && x.type === 2)) {
        const root = at(entry.value,4,4)
        const values = []
        for (const f of fields(root)) {
          if (f.id === 43 && f.type === 2) values[42] = text(f.value)
          if (f.id === 25 && f.type === 2) {
            try { values[24] = [[null,text(at(f.value,1,2))]] } catch { /* Optional tool progress. */ }
          }
        }
        note(values)
      }
    } catch { /* Heartbeats and incomplete frames provide no model evidence. */ }
  }

  function note(root) {
    if (!Array.isArray(root)) return
    const tail = root.at(-1)
    const prop = i => root[i] ?? (!Array.isArray(tail) && tail?.[i+1])
    const name = prop(42)
    if (typeof name === "string" && name.length < 100) {
      const model = name.toLowerCase().replace(/^(?:gemini )?(?:4 )?/,"").trim()
      const match = model === q.model + " " + q.effort ? "matched" :
        model === q.model ? "unknown" : "mismatch"
      if (result.verification !== "mismatch" && (match !== "unknown" || !result.reported_model)) {
        result.reported_model = name
        result.verification = match
      }
    }
    const tool = prop(24)?.[0]?.[1] || prop(6)?.[12]?.[0]?.[7]?.[0]?.[1]
    if (typeof tool === "string" && /^[\w.-]{1,100}$/.test(tool) && !result.tools.includes(tool))
      result.tools.push(tool)
  }

  function observe(response) {
    if (typeof response !== "string") return
    for (const line of response.split("\n")) {
      if (!line.startsWith("[[")) continue
      let packets
      try { packets = JSON.parse(line) } catch { continue }
      for (const row of packets) {
        const data = row?.[1]
        const raw = typeof data === "string" ? data : data?.[0] ?? data?.__data__
        if (typeof raw === "string") binaryResponse(raw)
        const items = row?.[1]?.[0]?.[1]?.[6]
        if (Array.isArray(items)) for (const item of items) note(item?.[3]?.[3])
      }
    }
  }

  xhr.open = function(method,url,...other) {
    if (matches(url)) requests.set(this,method.toUpperCase())
    else requests.delete(this)
    return open.call(this,method,modelURL(url),...other)
  }
  xhr.send = function(body) {
    const method = requests.get(this)
    if (method === "GET") {
      const check = () => { if (!this.responseType || this.responseType === "text") observe(this.responseText) }
      this.addEventListener("progress", check)
      this.addEventListener("load", check)
    }
    return transmit.call(this,method === "POST" ? bodyForTask(body) : body)
  }
  window.fetch = async function(input,init) {
    const url = typeof input === "string" ? input : input?.url ?? input?.href
    if (!matches(url)) return fetch.call(this,input,init)
    const method = (init?.method || input.method || "GET").toUpperCase()
    if (method === "POST") {
      const body = init?.body ?? (input instanceof Request ? await input.clone().text() : null)
      init = {...init, body:bodyForTask(body)}
    }
    const dest = modelURL(url)
    if (dest !== url) {
      if (input instanceof Request) reject("model request type")
      input = dest
    }
    const response = await fetch.call(this,input,init)
    if (method === "GET") response.clone().text().then(observe).catch(() => {})
    return response
  }

  try {
    const started = Date.now()
    send.click()
    while (Date.now()-started < 1800000) {
      await new Promise(done => setTimeout(done,750))
      const controls = buttons()
      const running = controls.some(b => /回答を停止|Stop response|Stop generating/i.test(b.ariaLabel))
      const text = document.querySelector("model-response message-content")?.innerText.trim()
      // Gemini can complete independently of a rejected WebChannel packet.
      // Keep the tab and account slot until the page has finished responding.
      if (failure && !running && (text || Date.now()-started > 30000)) {
        const evidence = text ? {text, url:location.origin + location.pathname} : {}
        return {...result, ...evidence, verification:"unknown",
          error:failure + " Check Gemini history before retrying."}
      }
      if (text && !running) {
        if (!sent) return {...result,verification:"unknown",error:"Task request could not be verified. Check Gemini Web."}
        if (result.verification === "mismatch")
          return {...result, status:"mismatch",error:"The response differs from the requested model or effort"}
        return {...result, status:"completed", text, url:location.origin + location.pathname}
      }
      if (!running && Date.now()-started > 30000)
        return {...result, error:"No answer received. Check Gemini before retrying."}
    }
    return {...result, verification:"unknown", error:"Timeout. Check the task on Gemini Web before retrying."}
  } finally {
    xhr.open = open
    xhr.send = transmit
    window.fetch = fetch
  }
}
