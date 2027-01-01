import { computed, nextTick, onScopeDispose, ref } from 'vue'
import axios from 'axios'
import { inspectionPageSizes } from '../config/inspectionPagination.js'

const endpoint = '/api/inspection-page-sizes'
const mobileSizes = [5, 10, 20]
let pendingSave = Promise.resolve()

export function useInspectionPageSize(list, compact) {
  const sizes = ref({})
  const ready = ref(false)
  const key = computed(() => compact?.value ? list + '-mobile' : list)
  const pageSizeOptions = computed(() => compact?.value ? mobileSizes : inspectionPageSizes)
  let disposed = false
  onScopeDispose(() => { disposed = true })

  const pageSize = computed({
    get() {
      const size = sizes.value[key.value]
      const options = pageSizeOptions.value
      return options.includes(size) ? size : options[0]
    },
    set(size) {
      if (!pageSizeOptions.value.includes(size)) return
      const listKey = key.value
      sizes.value[listKey] = size
      const user = localStorage.getItem('user_id')
      pendingSave = pendingSave.then(() => {
        if (user === localStorage.getItem('user_id')) {
          return axios.put(endpoint, { list_key: listKey, page_size: size }, { timeout: 4000 })
        }
      }).catch(() => console.warn('每页条数未同步到账号'))
    },
  })

  async function startWithPageSize(load) {
    try {
      await pendingSave
      if (disposed) return
      const { data } = await axios.get(endpoint, { timeout: 2500 })
      if (disposed) return
      // Keep explicit changes made while the initial request was in flight.
      sizes.value = { ...data.sizes, ...sizes.value }
      await nextTick()
    } catch {
      // Preferences must not prevent the list from opening.
    }
    if (!disposed) {
      ready.value = true
      load()
    }
  }
  return { pageSize, pageSizeOptions, startWithPageSize, pageSizeReady: ready }
}
