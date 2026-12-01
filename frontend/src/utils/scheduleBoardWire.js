export const scheduleBoardWire = 'shared-v1'

export function unpackScheduleBoard(board) {
  if (!board?.wire) return board
  const { wire, ...data } = board
  const { shared, reference_fields: references, cell_defaults: defaults } = wire
  if (wire.format !== scheduleBoardWire || !Array.isArray(shared) ||
      !Array.isArray(references) || !defaults || !Array.isArray(data.columns) || !Array.isArray(data.rows)) {
    throw new Error('不支持的排班数据格式，请刷新页面后重试。')
  }
  return {
    ...data,
    rows: data.rows.map(row => {
      if (!Array.isArray(row.cells) || row.cells.length !== data.columns.length)
        throw new Error('排班数据不完整，请重试。')
      const cells = {}
      data.columns.forEach(({ key }, i) => {
        const packed = row.cells[i]
        if (!packed || typeof packed !== 'object' || Array.isArray(packed))
          throw new Error('排班数据不完整，请重试。')
        const cell = { ...defaults, row_locked: !!row.locked, ...packed }
        for (const field of references) {
          if (!Object.hasOwn(packed, field)) continue
          const index = packed[field]
          if (!Number.isInteger(index) || index < 0 || index >= shared.length)
            throw new Error('排班数据不完整，请重试。')
          cell[field] = shared[index]
        }
        cells[key] = cell
      })
      return { ...row, cells }
    }),
  }
}
