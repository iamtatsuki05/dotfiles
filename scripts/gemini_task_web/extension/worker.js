import {prepare} from "./page.mjs"
import {submit} from "./task.mjs"

const base = "https://gemini.google.com"
let port

async function openPage(user, path) {
  const url = base + (user ? "/u/" + user : "") + path
  const tab = await chrome.tabs.create({url, active:false})
  try {
    for (let i=0; i<100; i++) {
      const state = await chrome.tabs.get(tab.id)
      if (state.status === "complete" && state.url === url) return tab.id
      await new Promise(done => setTimeout(done,200))
    }
    throw Error("Open Gemini in the linked Chrome account and sign in first")
  } catch (error) {
    await chrome.tabs.remove(tab.id).catch(() => {})
    throw error
  }
}

async function inject(tabId, func, data, world="ISOLATED") {
  const [entry] = await chrome.scripting.executeScript({target:{tabId},world,func,args:[data]})
  if (!entry?.result) throw Error("No result from the dedicated Gemini tab")
  return entry.result
}

async function handle(request, confirmSend) {
  if (request.command === "status") return {extension_version:chrome.runtime.getManifest().version}
  let tabId, submitting = false
  try {
    const {command,user,app,identity,model,effort,prompt,dry_run,endpoint} = request
    if (!["login","models","usage","run"].includes(command) || !Number.isSafeInteger(user) || user<0 ||
        !app || (command !== "login" && !identity)) throw Error("Invalid Chrome profile or command")
    if (command === "login" || command === "run") {
      tabId = await openPage(user,"/customize/connectors")
      const link = await inject(tabId,prepare,{command:command==="login"?"login":"check",app,endpoint,identity})
      if (link.error || command === "login") return link
      await chrome.tabs.remove(tabId)
      tabId = null
    }
    tabId = await openPage(user, command === "usage" ? "/usage" : "/app")
    const state = await inject(tabId,prepare,{command,identity,model,effort,prompt,app,dry_run})
    if (state.status !== "prepared" || command !== "run" || dry_run) return state
    if (!await confirmSend()) throw Error("CLI disconnected before submission")
    submitting = true
    return await inject(tabId,submit,{model,effort,app,prompt},"MAIN")
  } catch (e) {
    return {status:submitting?"outcome_unknown":"not_sent",error:e.message}
  } finally {
    if (tabId != null) await chrome.tabs.remove(tabId).catch(() => {})
  }
}

function connect() {
  if (port) return
  const active = chrome.runtime.connectNative("io.dotfiles.gemini_task")
  const ready = new Map()
  port = active
  chrome.action.setBadgeText({text:""})
  active.onMessage.addListener(async ({id,request,proceed}) => {
    if (proceed !== undefined) {
      ready.get(id)?.(proceed === true)
      ready.delete(id)
      return
    }
    const result = await handle(request, () => new Promise(resolve => {
      if (port !== active) return resolve(false)
      ready.set(id,resolve)
      active.postMessage({id,ready:true})
    }))
    if (port !== active) return
    try {
      active.postMessage({id,result})
    } catch {
      active.postMessage({id,result:{status:"outcome_unknown",error:"Check Gemini Web for the result"}})
    }
  })
  active.onDisconnect.addListener(() => {
    void chrome.runtime.lastError
    for (const resolve of ready.values()) resolve(false)
    ready.clear()
    port = null
    chrome.action.setBadgeText({text:"OFF"})
  })
}

chrome.runtime.onInstalled.addListener(connect)
chrome.runtime.onStartup.addListener(connect)
chrome.action.onClicked.addListener(connect)
connect()
