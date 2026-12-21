<template>
  <button class="btn today-filter-btn" type="button">
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <rect x="3" y="5" width="18" height="16" rx="3" />
      <path d="M7 3v4m10-4v4M3 10h18m-12 5 2 2 4-4" />
    </svg>
    <slot />
  </button>
</template>

<style scoped>
.btn.today-filter-btn {
  gap: 8px;
  color: #92400e;
  border-color: #efc57b;
  background: #fffbeb;
  font-weight: 700;
}
.btn.today-filter-btn:hover { background: #fef3c7; border-color: #d99c39; }
.btn.today-filter-btn:focus-visible { outline: 2px solid #b45309; outline-offset: 2px; }
svg { width: 18px; height: 18px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
</style>
