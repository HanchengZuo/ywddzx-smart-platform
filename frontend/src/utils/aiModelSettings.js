// Keep the stored module and filter value stable across the menu rename.
export const aiModuleDisplayName = (label) =>
  (label || '').replace(/^运营系统(?=$| · )/, '智能运营系统')

export const aiModelDisplayName = (model) =>
  ['deepseek-flash', 'deepseek-v4-flash', 'deepseek-v4-flash-vision-exp', 'DeepSeek-V4-Flash'].includes(model)
    ? 'DeepSeek-Flash'
    : model || ''

export const routingKey = (config) => JSON.stringify([
  config.default_model,
  Object.entries(config.overrides || {})
    .sort(([a], [b]) => a.localeCompare(b))
])

export const groupAiScenes = (scenarios, keyword = '') => {
  const groups = new Map()
  for (const scene of scenarios) {
    const group = aiModuleDisplayName(scene.group)
    if (keyword && !`${group}${scene.name}${scene.description}`.includes(keyword)) continue
    if (!groups.has(group)) groups.set(group, [])
    groups.get(group).push(scene)
  }
  return [...groups].map(([name, items]) => ({ name, items }))
}
