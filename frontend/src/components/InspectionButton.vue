<template>
  <button type="button" class="btn inspection-action" :class="['action-' + kind, { compact }]">
    <svg v-if="paths[kind]" aria-hidden="true" viewBox="0 0 24 24"><path :d="paths[kind]" /></svg>
    <slot />
  </button>
</template>

<script>
const paths = {
  search: 'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0ZM16 16l5 5',
  filter: 'M4 6h16M7 12h10m-7 6h4',
  reset: 'M4 4v6h6M4 10a8 8 0 1 1 1 7',
  refresh: 'M3 5v5h5M21 19v-5h-5M3 10a9 9 0 0 1 16-4M21 14a9 9 0 0 1-16 4',
  export: 'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  layout: 'M3 6h4m4 0h10M3 12h10m4 0h4M3 18h6m4 0h8M7 4h4v4H7zM13 10h4v4h-4zM9 16h4v4H9z',
  columns: 'M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2ZM9 4v16M15 4v16',
  fullscreen: 'M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6',
  restore: 'M3 9h6V3m6 0v6h6M3 15h6v6m6 0v-6h6',
  today: 'M6 5h12q3 0 3 3v10q0 3-3 3H6q-3 0-3-3V8q0-3 3-3ZM7 3v4m10-4v4M3 10h18m-12 5 2 2 4-4',
  approve: 'm5 12 4 4L19 6',
  reject: 'M6 6l12 12M6 18 18 6',
  edit: 'M14 6l4 4M4 20l4-1L20 7l-4-4L4 15z',
  delete: 'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7',
  transfer: 'M3 18c0-7 4-10 11-10V4l7 7-7 7v-4c-5 0-8 1-11 4Z',
  appeal: 'M4 4h16v13H9l-5 4ZM8 9h8m-8 4h5',
  history: 'M3 4v6h6M3 10a9 9 0 1 1 2 8M12 7v5l3 2',
  view: 'M2 12Q12-3 22 12 12 27 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z'
}
</script>

<script setup>
defineProps({
  kind: { type: String, default: 'secondary' },
  compact: Boolean
})
</script>

<style scoped>
.inspection-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  box-sizing: border-box;
  height: 40px;
  padding: 0 15px;
  white-space: nowrap;
  border: 1px solid var(--edge, #cdd9e6);
  border-radius: 10px;
  background: var(--face, #fff);
  box-shadow: 0 2px 3px #1b385609;
  color: var(--ink, #38516d);
  font-family: inherit;
  font-size: 14px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  line-height: 1.35;
  cursor: pointer;
  transition: background-color .14s, border-color .14s, box-shadow .14s;
}
svg {
  width: 17px; height: 17px; flex: none;
  fill: none; stroke: currentColor; stroke-width: 1.9;
  stroke-linecap: round; stroke-linejoin: round;
}
.inspection-action.compact { height: 34px; min-height: 34px; gap: 5px; font-size: 13px; padding: 0 11px; border-radius: 8px; }
.compact svg { width: 15px; height: 15px; }
.action-search, .action-primary, .action-refresh {
  --edge: #1d57c8; --face: #235fda; --ink: white; --hover: #194cb5;
  box-shadow: 0 3px 8px #1d4ed81c, inset 0 1px #ffffff24;
}
.action-layout, .action-export { --edge: #9dd9cf; --face: #edf9f6; --ink: #076b60; --hover: #d8f3eb; }
.action-columns, .action-edit, .action-view, .action-history, .action-filter {
  --edge: #bed4f6; --face: #f0f6ff; --ink: #2258b6; --hover: #dfecff;
}
.action-fullscreen, .action-transfer, .action-queue {
  --edge: #c5d8e6; --face: #f1f7fb; --ink: #265670; --hover: #e0eef7;
}
.action-today, .action-appeal {
  --edge: #ebce98; --face: #fff8ea; --ink: #905012; --hover: #ffefce;
}
.action-approve { --edge: #a6dbbf; --face: #ecfaf1; --ink: #146b3e; --hover: #d8f5e4; }
.action-reject, .action-danger, .action-delete {
  --edge: #efc1c1; --face: #fff3f2; --ink: #b32632; --hover: #ffe3e3;
}
.action-page { width: 34px; height: 34px; padding: 0; border-radius: 8px; font-size: 13px; flex: none; box-shadow: none; }
.action-page.active, .action-columns[aria-expanded=true], .action-filter[aria-expanded=true] {
  --edge: #1d57c8; --face: #235fda; --ink: white; --hover: #194cb5;
}
.action-restore, .action-queue[aria-pressed=true] {
  --edge: #1c516f; --face: #225c7c; --ink: white; --hover: #184863;
}
.inspection-action:hover:not(:disabled) {
  background: var(--hover, #edf3fa);
  border-color: color-mix(in srgb, var(--edge, #cdd9e6), #19354b 22%);
  box-shadow: 0 3px 7px #19354b12;
}
.inspection-action:focus-visible { outline: 3px solid #5292e5; outline-offset: 2px; }
.inspection-action:active:not(:disabled) { box-shadow: inset 0 2px 5px #132b4520; }
.inspection-action:disabled {
  cursor: not-allowed; opacity: 1; color: #79899a; border-color: #dee6ef;
  background: #f3f6f9; box-shadow: none;
}
@media (max-width: 768px) {
  .inspection-action:not(.action-page) {
    min-height: 44px; height: auto; padding: 9px 11px;
    white-space: normal; overflow-wrap: anywhere;
  }
  .inspection-action.action-page { height: 36px; width: 36px; }
}
@media (prefers-reduced-motion: reduce) {
  .inspection-action { transition: none; }
}
</style>
