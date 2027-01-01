// Runs in Chrome's isolated world, only in a new tab created by this extension.
export async function prepare(q) {
  const all = s => Array.from(document.querySelectorAll(s)).filter(e => e.getClientRects().length)
  const one = (items, kind) => {
    if (items.length > 1) throw Error("Ambiguous " + kind)
    return items[0]
  }
  const wait = async (match, kind) => {
    const deadline = Date.now() + 12000
    do {
      const result = match()
      if (result) return result
      await new Promise(done => setTimeout(done, 150))
    } while (Date.now() < deadline)
    throw Error("Cannot find " + kind)
  }
  const button = name => one(all("button").filter(b => b.innerText.trim() === name), name)
  const picker = () => one(all('button[aria-label]').filter(b =>
    /現在のモデル|current model/i.test(b.ariaLabel)), "model picker")
  const simple = s => s.replace(/[\s\uFEFF]+/gu, " ").trim()
  const email = () => {
    const identities = all('a[href*="accounts.google.com/SignOutOptions"]')
      .map(a => (a.ariaLabel || a.innerText).match(/[^\s（(：:]+@[^\s）)]+/u)?.[0].toLowerCase())
      .filter(Boolean)
    return one([...new Set(identities)], "signed-in account")
  }
  const id = async () => Array.from(new Uint8Array(await crypto.subtle.digest(
    "SHA-256", new TextEncoder().encode(await wait(email, "signed-in Google account"))
  )), b => b.toString(16).padStart(2, "0")).join("")
  try {
    if (location.origin !== "https://gemini.google.com") throw Error("Open Gemini in Chrome first")
    const identity = await id()
    if (q.command !== "login" && q.identity !== identity) throw Error("Google account changed; check the Chrome profile")
    if (q.command === "login" || q.command === "check") {
      const card = await wait(() => one(all("button").filter(b => b.ariaLabel === q.app), "app"), "linked app")
      card.click()
      await wait(() => all("button").some(b =>
        [q.app + " の接続を解除", "Disconnect " + q.app].includes(b.ariaLabel)), "connected app status")
      await wait(() => document.body.innerText.split(/\s+/).includes(q.endpoint), "this Mac's exact MCP URL")
      return { status: "ok", identity }
    }
    if (q.command === "usage") {
      const section = await wait(() => all("strong,h2").find(e =>
        /^(現在の使用量|Current usage)$/i.test(e.innerText.trim())), "usage")
      const text = simple(document.body.innerText).split(section.innerText.trim()).pop()
      const [current, weekly] = text.split(/1\s*週間の上限|Weekly limit/i)
      const read = chunk => {
        const pct = chunk?.match(/(\d{1,3})\s*%\s*(?:使用中|used)/i)
        if (!pct) return null
        const reset = chunk.match(/(?:(?:\d+月\d+日の)?\d+:\d+にリセット(?:されます)?|Resets? [^%]{1,32})/i)
        return { used_ratio: Number(pct[1]) / 100, reset_label: reset?.[0] || null }
      }
      const usage = {current: read(current), weekly: read(weekly), fetched_at: new Date().toISOString()}
      if (!usage.current && !usage.weekly) throw Error("Unrecognized usage page")
      return {status: "ok", usage}
    }
    const task = await wait(() => button("Task") || button("タスク"), "Task mode")
    if (task.ariaPressed !== "true") task.click()
    await wait(() => task.ariaPressed === "true", "selected Task mode")
    const menu = await wait(picker, "model picker")
    menu.click()
    const options = await wait(() => {
      const items = all('[role=menuitemradio]')
      return items.length ? items : null
    }, "Task model options")
    const name = el => el?.innerText.match(/\b(Neon|Helium|Carbon)\b/i)?.[1].toLowerCase()
    const unlocked = options.filter(el => name(el) && !el.querySelector('[fonticon="lock"],[data-mat-icon-name="lock"]') &&
      el.ariaDisabled !== "true" && !el.disabled)
    if (q.command === "models") {
      return {status: "ok", models: unlocked.map(name), efforts: ["low", "medium", "high"], experimental: true}
    }
    const choice = one(unlocked.filter(el => name(el) === q.model), "model")
    if (!choice) throw Error("Task model unavailable or locked")
    if (choice.ariaChecked === "true") menu.click()
    else choice.click()
    await wait(() => name(picker()) === q.model && picker().ariaExpanded !== "true", "selected model")
    const editor = await wait(() => one(all('[role=textbox][contenteditable=true]'), "composer"), "prompt editor")
    if (simple(editor.innerText) || editor.querySelector(".inline-chip") || document.querySelector("user-query"))
      throw Error("The new Gemini tab contains a draft or conversation. Clear the draft yourself before running.")
    if (q.dry_run) return {status: "ready", app:q.app, task:true, verification:"not_sent"}
    editor.focus()
    document.execCommand("insertText", false, "@" + q.app)
    // A full-name insertion can create the chip immediately without showing a menu.
    const selected = () => editor.querySelector(".inline-chip-label")?.innerText.trim() === q.app
    const mention = await wait(() => selected() || one(all('[id^="at-mentions-v2-item-"][role=menuitem]')
      .filter(e => e.ariaLabel === q.app), "app mention"), "exact app name")
    if (mention !== true && !selected()) mention.click()
    await wait(selected, "selected app")
    editor.focus()
    const selection = window.getSelection()
    selection.selectAllChildren(editor)
    selection.collapseToEnd()
    const clipboardData = new DataTransfer()
    clipboardData.setData("text/plain", " " + q.prompt)
    editor.dispatchEvent(new ClipboardEvent("paste", {bubbles:true, cancelable:true, clipboardData}))
    await wait(() => simple(editor.innerText) === simple(q.app+" "+q.prompt), "complete prompt")
    await wait(() => all("button").some(b => /^(プロンプトを送信|Send message|Submit)$/i.test(b.ariaLabel) && !b.disabled), "Send")
    if (await id() !== identity || editor.querySelectorAll(".inline-chip").length !== 1 ||
        name(picker()) !== q.model || task.ariaPressed !== "true") throw Error("Composer changed before send")
    return {status: "prepared"}
  } catch (error) {
    return {status:"not_sent", error:error.message}
  }
}
