import { computed, proxyRefs, ref, toValue, watch } from 'vue'
import { functionalUpdate, getCoreRowModel, getSortedRowModel, getPaginationRowModel, useVueTable } from '@tanstack/vue-table'

const collator = new Intl.Collator('zh-CN', { numeric: true, sensitivity: 'base' })
const compare = (a, b, key) => {
  const x = a.getValue(key), y = b.getValue(key)
  return typeof x === 'number' && typeof y === 'number' ? x - y : collator.compare(x ?? '', y ?? '')
}

function preferences(key) {
  try {
    const uid = localStorage.getItem('user_id')
    if (uid && key) {
      const name = 'ywddzx:grid:1:' + uid + ':' + key
      return { name, saved: JSON.parse(localStorage.getItem(name)) || {} }
    }
  } catch { /* Storage may be disabled in private browsing. */ }
  return { saved: {} }
}

// Permission filtering happens before the column model. Never restore a column from storage.
export function useDataGrid(options) {
  const { saved, name } = preferences(options.key)
  const density = ref(saved.density === 'compact' ? 'compact' : 'normal')
  const order = ref(Array.isArray(saved.order) ? saved.order.filter(id => typeof id === 'string') : [])
  const pinned = ref(typeof saved.pin === 'string' ? saved.pin : options.pin || '')
  const widths = ref(Object.fromEntries(Object.entries(saved.widths || {}).filter(([, n]) => Number.isFinite(n))))
  const sorting = ref([])
  const remote = Boolean(options.remote)
  const fields = computed(() => toValue(options.fields).map(field => {
    const [key, label, width, accessor] = Array.isArray(field) ? field : []
    return key ? { key, label, width, accessor } : field
  }))
  const definitions = computed(() => fields.value.map(field => ({
    id: field.key, header: field.label, meta: field, size: field.width || 150,
    minSize: field.min || Math.min(field.width || 150, 104), maxSize: 640,
    accessorFn: typeof field.accessor === 'function' ? field.accessor : row => row[field.key] ?? undefined,
    enableSorting: field.accessor !== false && field.sortable !== false,
    sortingFn: compare, sortUndefined: 'last', sortDescFirst: false,
  })))
  const pin = computed(() => fields.value.some(f => f.key === pinned.value) ? pinned.value : '')
  // TanStack invalidates its row cache on array replacement. Some editors splice in place.
  const data = computed(() => (toValue(options.items) || []).slice())
  const pagination = computed(() => ({
    pageIndex: Math.max(0, (toValue(options.page) || 1) - 1),
    pageSize: toValue(options.size) || Math.max(data.value.length, 1)
  }))
  const table = useVueTable({
    get data() { return data.value },
    get columns() { return definitions.value },
    state: {
      get sorting() { return sorting.value },
      get columnOrder() { return order.value },
      get columnSizing() { return widths.value },
      get columnPinning() { return { left: pin.value ? [pin.value] : [], right: [] } },
      get pagination() { return pagination.value }
    },
    getCoreRowModel: getCoreRowModel(), getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    manualPagination: remote || !options.size, manualSorting: remote,
    enableMultiSort: false, autoResetAll: false,
    onSortingChange(next) {
      sorting.value = functionalUpdate(next, sorting.value)
      options.onSort?.()
    },
    onColumnSizingChange(next) { widths.value = functionalUpdate(next, widths.value) },
    onColumnOrderChange(next) { order.value = functionalUpdate(next, order.value) },
    onColumnPinningChange(next) { pinned.value = functionalUpdate(next, table.getState().columnPinning).left[0] || '' },
  })
  const sort = computed(() => sorting.value[0])
  const query = computed(() => sort.value ? { sort_by: sort.value.id, sort_dir: sort.value.desc ? 'desc' : 'asc' } : {})
  const columns = computed(() => [...table.getLeftVisibleLeafColumns(), ...table.getCenterVisibleLeafColumns()])
  const layout = computed(() => columns.value.map(col => col.columnDef.meta))
  const totalWidth = computed(() => columns.value.reduce((sum, column) => sum + column.getSize(), 0))
  const rows = computed(() => table.getRowModel().rows.map(row => row.original))
  const attrs = computed(() => ({
    class: 'business-grid',
    'data-pinned': pin.value || null, 'data-density': density.value,
    style: { '--grid-width': totalWidth.value + 'px' }
  }))
  watch(fields, next => {
    if (sort.value && !next.some(f => f.key === sort.value.id && f.sortable !== false && f.accessor !== false)) table.setSorting([])
  })
  watch([density, order, pinned, widths], () => {
    if (!name) return
    try {
      localStorage.setItem(name, JSON.stringify({
        density: density.value, order: order.value, pin: pinned.value, widths: widths.value
      }))
    } catch { /* Layout changes remain usable for this visit. */ }
  })
  function resize(column, pixels) {
    const { minSize, maxSize } = column.columnDef
    table.setColumnSizing(old => ({ ...old, [column.id]: Math.round(Math.min(maxSize, Math.max(minSize, pixels))) }))
  }
  function move(from, to) {
    const keys = table.getAllLeafColumns().map(c => c.id)
    if (from === to || !keys.includes(from) || !keys.includes(to) || from === pin.value || to === pin.value) return
    const target = keys.indexOf(to)
    keys.splice(keys.indexOf(from), 1)
    keys.splice(target, 0, from)
    // Preserve positions of temporarily hidden columns.
    let index = 0
    const all = [...new Set([...order.value, ...keys])]
    table.setColumnOrder(all.map(id => keys.includes(id) ? keys[index++] : id))
  }
  const setDensity = value => { density.value = value }
  function reset() {
    density.value = 'normal'
    table.setColumnSizing({})
    table.setColumnOrder([])
    pinned.value = options.pin || ''
    if (sort.value) table.setSorting([])
  }
  const ariaSort = id => sort.value?.id === id ? (sort.value.desc ? 'descending' : 'ascending') : undefined
  const setPin = id => table.setColumnPinning({ left: id ? [id] : [], right: [] })
  function syncSort({ sort_by, sort_dir }) {
    sorting.value = sort_by && table.getColumn(sort_by)?.getCanSort()
      ? [{ id: sort_by, desc: sort_dir === 'desc' }] : []
  }
  const setSort = (id, desc = false) => table.setSorting(id ? [{ id, desc }] : [])
  return proxyRefs({ columns, layout, rows, attrs, ariaSort, pin, density, query, sort, totalWidth, move, resize, setPin, setDensity, setSort, syncSort, reset })
}
