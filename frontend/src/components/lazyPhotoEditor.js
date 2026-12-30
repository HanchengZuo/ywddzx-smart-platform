import { defineAsyncComponent, h } from 'vue'

export default defineAsyncComponent({
  loader: () => import('./PhotoEditor.vue'),
  errorComponent: {
    emits: ['close'],
    setup(_, { emit }) {
      return () => h('button', { type: 'button', onClick: () => emit('close') }, '编辑器加载失败，点击关闭后重试')
    },
  },
})
