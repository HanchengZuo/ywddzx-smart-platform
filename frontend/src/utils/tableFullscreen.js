import { lockPhotoPreviewScroll } from './photoPreview.js'

// Shared by the issue list and review queue; no business data or permissions here.
export function createTableFullscreen({ active, zoom, target, minWidth, nextTick, window, document }) {
  let rememberedZoom = null
  let mutationGuard = false
  let mutationTimer = null
  let releaseScroll = null
  let disposed = false
  let operation = 0

  const lockBody = () => {
    if (!releaseScroll) releaseScroll = lockPhotoPreviewScroll(document.body)
  }
  const unlockBody = () => {
    releaseScroll?.()
    releaseScroll = null
  }
  const clearGuard = () => {
    mutationGuard = false
    window.clearTimeout(mutationTimer)
    mutationTimer = null
  }
  const autoZoom = () => Number(Math.min(1, Math.max(0.2,
    (Math.max(window.innerWidth || minWidth.value, 320) - (active.value ? 64 : 40)) / minWidth.value,
  )).toFixed(2))
  const fit = () => { zoom.value = autoZoom() }
  const restoreZoom = () => { zoom.value = rememberedZoom ?? autoZoom() }
  const rememberZoom = () => { rememberedZoom = zoom.value }

  async function enter() {
    if (disposed) return
    const ticket = ++operation
    const element = target.value
    try {
      if (element?.requestFullscreen && !document.fullscreenElement) await element.requestFullscreen()
    } catch { /* Native fullscreen is optional; keep the in-page fallback. */ }
    if (disposed || ticket !== operation) {
      if (element && document.fullscreenElement === element) {
        try { await document.exitFullscreen() } catch { /* The browser may have exited already. */ }
      }
      return
    }
    active.value = true
    lockBody()
    await nextTick()
    if (!disposed && ticket === operation && active.value) restoreZoom()
  }

  async function exit() {
    operation++
    if (active.value) rememberZoom()
    clearGuard()
    active.value = false
    zoom.value = 1
    unlockBody()
    if (target.value && document.fullscreenElement === target.value) {
      try { await document.exitFullscreen() } catch { /* Restore page state even if the API fails. */ }
    }
  }
  const toggle = () => active.value || (target.value && document.fullscreenElement === target.value) ? exit() : enter()
  function change() {
    if (disposed) return
    if (target.value && document.fullscreenElement === target.value) {
      active.value = true
      lockBody()
      restoreZoom()
    } else if (!document.fullscreenElement && active.value) {
      if (mutationGuard) return
      rememberZoom()
      active.value = false
      zoom.value = 1
      unlockBody()
    }
  }
  function beginPreservation() {
    if (!active.value) return false
    clearGuard()
    mutationGuard = true
    return operation + 1
  }
  async function finishPreservation(ticket) {
    if (!ticket || ticket !== operation + 1 || disposed || !active.value) return
    await nextTick()
    if (disposed || !active.value || ticket !== operation + 1) return
    lockBody()
    restoreZoom()
    const element = target.value
    if (!document.fullscreenElement && element?.requestFullscreen) {
      try { await element.requestFullscreen() } catch { /* An async refresh can lose user activation. */ }
    }
    if (disposed || !active.value) {
      if (element && document.fullscreenElement === element) {
        try { await document.exitFullscreen() } catch { /* A pending restore may finish after unmount. */ }
      }
      return
    }
    if (ticket !== operation + 1) return
    await nextTick()
    if (disposed || !active.value || ticket !== operation + 1) return
    restoreZoom()
    window.clearTimeout(mutationTimer)
    mutationTimer = window.setTimeout(() => { mutationGuard = false; mutationTimer = null }, 450)
  }
  function dispose() {
    disposed = true
    return exit()
  }
  return { enter, exit, toggle, change, fit, restoreZoom, rememberZoom, beginPreservation, finishPreservation, dispose }
}
