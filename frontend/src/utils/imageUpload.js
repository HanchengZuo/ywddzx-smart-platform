const MAX_UPLOAD_BYTES = 500 * 1024
const ACCEPTED_IMAGE_TYPES = [
    'image/jpeg',
    'image/jpg',
    'image/png',
    'image/webp',
    'image/heic',
    'image/heif'
]

export const IMAGE_UPLOAD_TYPE_ERROR_MESSAGE = '仅支持上传 JPG、JPEG、PNG、WEBP、HEIC、HEIF 格式图片。'
export const IMAGE_UPLOAD_PROCESS_ERROR_MESSAGE = '图片处理失败，请更换图片后重试。'

export class ImageUploadError extends Error {
    constructor(message, code = 'IMAGE_UPLOAD_ERROR') {
        super(message)
        this.name = 'ImageUploadError'
        this.code = code
    }
}

export const getAcceptedImageTypes = () => [...ACCEPTED_IMAGE_TYPES]

export const loadImageFromFile = (file) => {
    return new Promise((resolve, reject) => {
        const url = URL.createObjectURL(file)
        const img = new Image()
        img.onload = () => { URL.revokeObjectURL(url); resolve(img) }
        img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('图片读取失败。')) }
        img.src = url
    })
}

export const canvasToBlob = (canvas, quality = 0.82) => {
    return new Promise((resolve, reject) => {
        canvas.toBlob((blob) => {
            if (!blob) {
                reject(new Error('图片压缩失败。'))
                return
            }
            resolve(blob)
        }, 'image/jpeg', quality)
    })
}

let resizer
async function drawSource(img, canvas, file, highQuality) {
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('浏览器不支持图片处理。')
    if (highQuality && img.width > canvas.width && file.type === 'image/jpeg') {
        try {
            const { default: pica } = await import('pica')
            resizer ||= pica({ concurrency: 2 })
            await resizer.resize(img, canvas, { filter: 'mks2013' })
            return
        } catch {
            // Older WebViews may not support worker/canvas transfers.
        }
    }
    ctx.imageSmoothingQuality = 'high'
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
    if (file.type !== 'image/jpeg') {
        ctx.globalCompositeOperation = 'destination-over'
        ctx.fillStyle = '#ffffff'
        ctx.fillRect(0, 0, canvas.width, canvas.height)
    }
}

export const compressImageFile = async (file, options = {}) => {
    const maxUploadBytes = options.maxUploadBytes || MAX_UPLOAD_BYTES
    const maxWidth = options.maxWidth || 1600

    const img = await loadImageFromFile(file)

    const ratio = Math.min(1, maxWidth / img.width, (options.maxHeight || Infinity) / img.height,
        Math.sqrt((options.maxPixels || Infinity) / (img.width * img.height)))
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(img.width * ratio))
    canvas.height = Math.max(1, Math.round(img.height * ratio))
    try {
        await drawSource(img, canvas, file, options.highQuality)
        return await compressImageCanvas(canvas, file.name, maxUploadBytes, options.highQuality ? 0.92 : 0.82)
    } finally {
        canvas.width = 0
        img.removeAttribute('src')
    }
}

export const compressImageCanvas = async (canvas, filename, maxUploadBytes = MAX_UPLOAD_BYTES, quality = 0.82) => {
    const floor = quality > 0.82 ? 0.76 : 0.46
    let blob = await canvasToBlob(canvas, quality)

    while (blob.size > maxUploadBytes && quality > floor) {
        quality = Math.max(floor, quality - 0.08)
        blob = await canvasToBlob(canvas, quality)
    }

    // Always downscale from the original pixels, not a succession of smaller JPEGs.
    if (blob.size > maxUploadBytes) {
        const temp = document.createElement('canvas')
        let scale = 1
        try {
            while (blob.size > maxUploadBytes && Math.max(canvas.width, canvas.height) * scale > 960) {
                scale *= Math.min(0.9, Math.sqrt(maxUploadBytes / blob.size))
                temp.width = Math.max(1, Math.round(canvas.width * scale))
                temp.height = Math.max(1, Math.round(canvas.height * scale))
                const ctx = temp.getContext('2d')
                if (!ctx) throw new Error('浏览器不支持图片处理。')
                ctx.imageSmoothingQuality = 'high'
                ctx.drawImage(canvas, 0, 0, temp.width, temp.height)
                blob = await canvasToBlob(temp, Math.max(floor, 0.7))
            }
        } finally {
            temp.width = 0
        }
    }

    const outputName = `${(filename || 'upload').replace(/\.[^.]+$/, '') || 'upload'}.jpg`

    return new File([blob], outputName, {
        type: 'image/jpeg'
    })
}

export const validateImageType = (file) => {
    if (!file) return false
    if (!file.type) return true
    return ACCEPTED_IMAGE_TYPES.includes(file.type)
}

export const isImageFile = (file) => {
    if (!file) return false
    if (!file.type) return true
    return file.type.startsWith('image/')
}

export const isDesktopImageDropEnabled = () => {
    if (typeof window === 'undefined') return false
    return Boolean(window.matchMedia?.('(min-width: 901px) and (pointer: fine)').matches)
}

export const getImageFileFromFileList = (files = []) => {
    return Array.from(files || []).find(isImageFile) || null
}

export const getImageFilesFromFileList = (files = []) => {
    return Array.from(files || []).filter(isImageFile)
}

export const hasImageInDataTransfer = (dataTransfer) => {
    const items = Array.from(dataTransfer?.items || [])
    if (items.length) {
        return items.some((item) => item.kind === 'file' && item.type?.startsWith('image/'))
    }
    return Array.from(dataTransfer?.files || []).some(isImageFile)
}

export const getImageFileFromDataTransfer = (dataTransfer) => {
    return getImageFilesFromDataTransfer(dataTransfer)[0] || null
}

export const getImageFilesFromDataTransfer = (dataTransfer) => {
    const items = Array.from(dataTransfer?.items || [])
    const itemFiles = []
    for (const item of items) {
        if (item.kind === 'file' && item.type?.startsWith('image/')) {
            const file = item.getAsFile?.()
            if (file) itemFiles.push(file)
        }
    }
    return itemFiles.length ? itemFiles : getImageFilesFromFileList(dataTransfer?.files || [])
}

export const getImageFileFromClipboardEvent = (event) => {
    return getImageFileFromDataTransfer(event?.clipboardData)
}

export const getImageFilesFromClipboardEvent = (event) => {
    return getImageFilesFromDataTransfer(event?.clipboardData)
}

export const scrollImageUploadIntoView = (target, options = {}) => {
    const element = target?.$el || target
    if (!element || typeof element.getBoundingClientRect !== 'function' || typeof element.scrollIntoView !== 'function') {
        return
    }

    const viewportHeight = window.innerHeight || document.documentElement.clientHeight || 0
    const topOffset = Number.isFinite(options.topOffset) ? options.topOffset : 96
    const bottomOffset = Number.isFinite(options.bottomOffset) ? options.bottomOffset : 32
    const rect = element.getBoundingClientRect()
    const isComfortablyVisible = rect.top >= topOffset && rect.bottom <= viewportHeight - bottomOffset

    if (!isComfortablyVisible) {
        element.scrollIntoView({
            behavior: options.behavior || 'smooth',
            block: options.block || 'start',
            inline: 'nearest'
        })
    }
}

export const clearFileInput = (target) => {
    const input = target?.target || target
    if (input && typeof input.value !== 'undefined') {
        input.value = ''
    }
}

export const clearFileInputsById = (ids = []) => {
    ids.forEach((id) => {
        const input = document.getElementById(id)
        clearFileInput(input)
    })
}

export const revokeObjectUrl = (url) => {
    if (typeof url === 'string' && url.startsWith('blob:')) {
        URL.revokeObjectURL(url)
    }
}

export const revokePreviewList = (previews = [], urlKey = 'url') => {
    previews.forEach((item) => {
        const url = typeof item === 'string' ? item : item?.[urlKey]
        revokeObjectUrl(url)
    })
}

export const prepareImageFile = async (file, options = {}) => {
    if (!file) {
        throw new ImageUploadError('未选择图片。', 'EMPTY_FILE')
    }
    if (!validateImageType(file)) {
        throw new ImageUploadError(IMAGE_UPLOAD_TYPE_ERROR_MESSAGE, 'UNSUPPORTED_TYPE')
    }

    try {
        return await compressImageFile(file, options)
    } catch (error) {
        if (error instanceof ImageUploadError) {
            throw error
        }
        throw new ImageUploadError(error?.message || IMAGE_UPLOAD_PROCESS_ERROR_MESSAGE, 'PROCESS_FAILED')
    }
}

export const prepareImagePreview = async (file, options = {}) => {
    const preparedFile = await prepareImageFile(file, options)
    return {
        file: preparedFile,
        previewUrl: URL.createObjectURL(preparedFile)
    }
}

export const prepareImagePreviewList = async (files = [], options = {}) => {
    const list = Array.from(files || [])
    const limit = Number.isFinite(options.limit) ? options.limit : list.length
    const existingCount = Number.isFinite(options.existingCount) ? options.existingCount : 0
    const remainingCount = Math.max(0, limit - existingCount)
    const filesToProcess = list.slice(0, remainingCount)
    const preparedFiles = []
    const previews = []
    const errors = []

    if (remainingCount <= 0) {
        return {
            files: preparedFiles,
            previews,
            errors,
            failedCount: 0,
            truncated: list.length > 0,
            remainingCount,
            processedCount: 0
        }
    }

    for (const file of filesToProcess) {
        try {
            const prepared = await prepareImagePreview(file, options)
            preparedFiles.push(prepared.file)
            previews.push({
                file: prepared.file,
                url: prepared.previewUrl
            })
        } catch (error) {
            errors.push(error)
        }
    }

    return {
        files: preparedFiles,
        previews,
        errors,
        failedCount: errors.length,
        truncated: list.length > remainingCount,
        remainingCount,
        processedCount: filesToProcess.length
    }
}
