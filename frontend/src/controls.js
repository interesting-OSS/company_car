// H5 使用浏览器原生控件，以支持密码管理器、本地文件和日期时间选择器。
import { h, defineComponent } from 'vue'
export const Btn = defineComponent({
  inheritAttrs: false,
  setup(_, { attrs, slots }) {
    return () => h('button', { type: 'button', ...attrs }, slots.default?.())
  },
})
export const FormBox = defineComponent({
  inheritAttrs: false,
  setup(_, { attrs, slots }) {
    return () => h('form', attrs, slots.default?.())
  },
})
export const Field = defineComponent({
  inheritAttrs: false,
  props: ['modelValue', 'title', 'type', 'choices', 'optional', 'wide'],
  emits: ['update:modelValue'],
  setup(p, { attrs, emit }) {
    return () => {
      const type = p.type || 'text',
        select = !!p.choices,
        tick = type === 'checkbox'
      const props = { required: !p.optional, ...attrs }
      if (!select && type !== 'textarea') props.type = type
      if (type !== 'file')
        props[tick ? 'checked' : 'value'] = tick ? Boolean(p.modelValue) : (p.modelValue ?? '')
      const change = (e) => emit('update:modelValue', tick ? e.target.checked : e.target.value)
      if (type !== 'file') props[select || tick ? 'onChange' : 'onInput'] = change
      const el = h(
        select ? 'select' : type === 'textarea' ? 'textarea' : 'input',
        props,
        select ? p.choices.map((o) => h('option', { value: o.key ?? o }, o.name ?? o)) : null,
      )
      return h(
        'label',
        { class: ['field', tick && 'tick', p.wide && 'wide'] },
        tick ? [el, p.title] : [p.title && h('span', p.title), el],
      )
    }
  },
})
export const Pic = defineComponent({
  inheritAttrs: false,
  setup(_, { attrs }) {
    return () => h('img', attrs)
  },
})
export async function request(route, body) {
  const file = body instanceof FormData
  const res = await fetch('/api/' + route, {
    method: body ? 'POST' : 'GET',
    headers: { 'X-Fleet-Web': '1', ...(file ? {} : { 'Content-Type': 'application/json' }) },
    body: body ? (file ? body : JSON.stringify(body)) : undefined,
    credentials: 'same-origin',
    cache: 'no-store',
  })
  const data = await res.json().catch(() => null)
  if (!res.ok || !data)
    throw Object.assign(new Error(data?.error || '服务暂时无法响应，请刷新核对'), { status: res.status })
  return data
}
export function date(t, part = 'short') {
  if (!t) return '—'
  const s = new Date((t + 28800) * 1000).toISOString()
  if (part === 'input') return s.slice(0, 16)
  if (part === 'day') return s.slice(0, 10)
  if (part === 'time') return s.slice(11, 16)
  return s.slice(5, 16).replace('T', ' ').replace('-', '/')
}
export const epoch = (s) => Date.parse(s + ':00+08:00') / 1000
export const names = {
  pending: '待派车',
  revision: '已打回',
  redispatch: '待补派',
  expired: '已过期',
  latePickup: '超时未取',
  assigned: '待取车',
  out: '用车中',
  checking: '待验收',
  overdue: '逾期未还',
  closed: '已完成',
  cancelled: '已取消',
  returned: '已归还',
}
export const pending = (b) => b.extension?.state === 'pending'
export const tags = (b) => (pending(b) ? '待批延期' : names[b.stage])
