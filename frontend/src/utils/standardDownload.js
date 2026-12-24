import axios from 'axios'

export async function downloadStandardFile(config) {
  try {
    const { data, headers } = await axios({ ...config, responseType: 'blob' })
    const filename = headers['content-disposition']?.match(/filename="?([^";]+)/i)?.[1]
    const link = document.createElement('a')
    link.download = filename || `巡检规范库.${config.params?.format || 'xlsx'}`
    link.href = URL.createObjectURL(data)
    document.body.appendChild(link)
    link.click()
    link.remove()
    setTimeout(() => URL.revokeObjectURL(link.href), 30000)
  } catch (error) {
    const body = error.response?.data
    const detail = body instanceof Blob ? await body.text().then(JSON.parse).catch(() => null) : body
    throw new Error(detail?.error || '导出失败，请稍后重试。')
  }
}
