import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createTableFullscreen } from '../src/utils/tableFullscreen.js'
import { lockPhotoPreviewScroll } from '../src/utils/photoPreview.js'

function setup(native = true) {
  const active={value:false}, zoom={value:1}, minWidth={value:3000}, timers=new Map()
  const document={body:{style:{overflow:'scroll'}},fullscreenElement:null}
  const window={innerWidth:1440,setTimeout:callback=>{const id=Symbol();timers.set(id,callback);return id},clearTimeout:id=>timers.delete(id)}
  const target={value:{}}
  let requests=0, exits=0
  const controller=createTableFullscreen({active,zoom,target,minWidth,nextTick:()=>Promise.resolve(),window,document})
  target.value.requestFullscreen=async()=>{
    requests++
    if(!native) throw new Error('denied')
    document.fullscreenElement=target.value
    controller.change()
  }
  document.exitFullscreen=async()=>{exits++;document.fullscreenElement=null;controller.change()}
  return {active,zoom,minWidth,document,window,target,controller,timers,requests:()=>requests,exits:()=>exits}
}
for(const native of [true,false]) test(`native=${native}: fit, manual zoom, re-entry, columns, resize and cleanup`,async()=>{
  const s=setup(native)
  await s.controller.enter()
  assert.equal(s.active.value,true)
  assert.equal(s.zoom.value,0.46)
  assert.equal(s.document.body.style.overflow,'hidden')
  s.zoom.value=0.72;s.controller.rememberZoom()
  await s.controller.exit()
  assert.equal(s.active.value,false);assert.equal(s.zoom.value,1)
  assert.equal(s.document.body.style.overflow,'scroll')
  await s.controller.toggle()
  assert.equal(s.zoom.value,0.72)
  s.minWidth.value=2000;s.controller.fit();assert.equal(s.zoom.value,0.69)
  s.window.innerWidth=800;s.controller.restoreZoom();assert.equal(s.zoom.value,0.72)
  await s.controller.dispose()
  assert.equal(s.document.body.style.overflow,'scroll');assert.equal(s.timers.size,0)
})
test('zoom bounds match the issue list on very wide or very narrow tables',async()=>{
  const s=setup(false);await s.controller.enter()
  s.minWidth.value=100;s.controller.fit();assert.equal(s.zoom.value,1)
  s.minWidth.value=10000;s.controller.fit();assert.equal(s.zoom.value,0.2)
  await s.controller.dispose()
})
test('browser Escape restores the page; exiting never closes another fullscreen element',async()=>{
  const s=setup();await s.controller.enter()
  s.document.fullscreenElement=null;s.controller.change()
  assert.equal(s.active.value,false);assert.equal(s.zoom.value,1)
  assert.equal(s.document.body.style.overflow,'scroll')
  const other={};s.document.fullscreenElement=other
  await s.controller.exit()
  assert.equal(s.document.fullscreenElement,other);assert.equal(s.exits(),0)
})
test('async DOM changes preserve fullscreen and zoom, but an explicit exit cancels restoration',async()=>{
  const s=setup();await s.controller.enter()
  s.zoom.value=0.66;s.controller.rememberZoom()
  const ticket=s.controller.beginPreservation()
  s.document.fullscreenElement=null;s.controller.change()
  assert.equal(s.active.value,true)
  await s.controller.finishPreservation(ticket)
  assert.equal(s.document.fullscreenElement,s.target.value)
  assert.equal(s.zoom.value,0.66)
  for(const callback of s.timers.values()) callback()
  const next=s.controller.beginPreservation()
  await s.controller.exit()
  const requests=s.requests()
  await s.controller.finishPreservation(next)
  assert.equal(s.requests(),requests);assert.equal(s.active.value,false)
})
test('failed native restoration after a refresh keeps the in-page fullscreen',async()=>{
  const s=setup();await s.controller.enter()
  const ticket=s.controller.beginPreservation()
  s.document.fullscreenElement=null;s.controller.change()
  s.target.value.requestFullscreen=async()=>{throw new Error('activation expired')}
  await s.controller.finishPreservation(ticket)
  assert.equal(s.active.value,true);assert.equal(s.document.body.style.overflow,'hidden')
  await s.controller.dispose();assert.equal(s.timers.size,0)
})
test('photo overlays and fullscreen share a scroll lock, released safely in either order',async()=>{
  for(const photoFirst of [true,false]) {
    const s=setup(false);await s.controller.enter()
    const releasePhoto=lockPhotoPreviewScroll(s.document.body)
    if(photoFirst) {releasePhoto();await s.controller.exit()}
    else {await s.controller.exit();assert.equal(s.document.body.style.overflow,'hidden');releasePhoto()}
    assert.equal(s.document.body.style.overflow,'scroll')
  }
})
test('unmount during a pending native request cannot re-open or leave scrolling locked',async()=>{
  const s=setup();let finish
  s.target.value.requestFullscreen=()=>new Promise(resolve=>{finish=()=>{s.document.fullscreenElement=s.target.value;resolve()}})
  const pending=s.controller.enter();await s.controller.dispose();finish();await pending
  assert.equal(s.active.value,false);assert.equal(s.document.fullscreenElement,null)
  assert.equal(s.document.body.style.overflow,'scroll')
})
test('unmount while restoring native fullscreen also cancels the pending restore',async()=>{
  const s=setup();await s.controller.enter()
  const ticket=s.controller.beginPreservation()
  s.document.fullscreenElement=null;s.controller.change()
  let finish
  s.target.value.requestFullscreen=()=>new Promise(resolve=>{finish=()=>{s.document.fullscreenElement=s.target.value;resolve()}})
  const pending=s.controller.finishPreservation(ticket)
  await Promise.resolve()
  await s.controller.dispose();finish();await pending
  assert.equal(s.active.value,false);assert.equal(s.document.fullscreenElement,null)
  assert.equal(s.document.body.style.overflow,'scroll');assert.equal(s.timers.size,0)
})
test('both pages use the same controller, styles and zoom range; review pagination remains outside the scroller',()=>{
  for(const file of ['IssuesView.vue','MyIssuesView.vue']) {
    const source=readFileSync(new URL('../src/views/inspection/'+file,import.meta.url),'utf8')
    assert.match(source,/createTableFullscreen\(/)
    assert.match(source,/<style scoped src="\.\.\/\.\.\/styles\/tableFullscreen.css">/)
    assert.match(source,/type="range" min="0.2" max="1" step="0.02"/)
    assert.match(source,/fullscreenController.dispose\(\)/)
  }
})
