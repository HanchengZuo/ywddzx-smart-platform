import axios from 'axios'

export async function downloadStandardFile(config, fallbackName) {
  try {
    const { data, headers } = await axios({ ...config, responseType: 'blob' })
    const disposition = headers['content-disposition'] || ''
    const utf8 = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1]
    let filename = disposition.match(/filename="?([^";]+)/i)?.[1]
    if (utf8) {
      try { filename = decodeURIComponent(utf8) } catch { /* Keep the ASCII fallback. */ }
    }
    const link = document.createElement('a')
    link.download = filename || fallbackName || `巡检规范库.${config.params?.format || 'xlsx'}`
    link.href = URL.createObjectURL(data)
    document.body.appendChild(link)
    link.click()
    link.remove()
    setTimeout(() => URL.revokeObjectURL(link.href), 30000)
    return headers
  } catch (error) {
    const body = error.response?.data
    const detail = body instanceof Blob ? await body.text().then(JSON.parse).catch(() => null) : body
    throw new Error(detail?.error || '导出失败，请稍后重试。')
  }
}
