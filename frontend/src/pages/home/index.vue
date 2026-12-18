<script setup>
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import {
  LayoutDashboard,
  CalendarRange,
  CarFront,
  UsersRound,
  Bell,
  LogOut,
  KeyRound,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Plus,
  Search,
  X,
  MapPin,
  CalendarDays,
  RefreshCw,
  ClipboardList,
  Eye,
  EyeOff,
  ImagePlus,
  Inbox,
  Settings2,
  UserRound,
} from 'lucide-vue-next'
import { Btn, Field, Pic, FormBox, request, date, epoch, names, tags, pending } from '../../controls'
const state = ref(null),
  waiting = ref(true),
  busy = ref(false),
  msg = ref(''),
  error = ref(''),
  login = ref({}),
  showPwd = ref(false)
const page = ref('home'),
  q = ref(''),
  filter = ref('全部'),
  limit = ref(20),
  offset = ref(0),
  people = ref([])
const modal = ref(''),
  book = ref(null),
  car = ref(null),
  form = ref({}),
  files = ref([]),
  thumbs = ref([]),
  photo = ref(''),
  available = ref(null)
const me = computed(() => state.value?.me),
  admin = computed(() => me.value?.role === 'admin')
const all = computed(() => state.value?.bookings || []),
  cars = computed(() => state.value?.cars || [])
const notices = computed(() => state.value?.notices || []),
  unread = computed(() => notices.value.filter((n) => !n.seen).length)
const waitingUnit = (u) => ['assigned', 'redispatch'].includes(u.state)
const unitLabel = (u, b) =>
  u.latePickup
    ? names.latePickup
    : u.state === 'out' && b.stage === 'overdue'
      ? names.overdue
      : names[u.state]
function mix(b) {
  const groups = {}
  for (const u of b.units) {
    const key = unitLabel(u, b)
    groups[key] = (groups[key] || 0) + 1
  }
  return Object.keys(groups).length > 1
    ? Object.entries(groups)
        .map(([name, n]) => name + ' ' + n)
        .join(' · ')
    : ''
}
const needsCar = (b) => b.units.some((u) => u.state === 'redispatch')
const late = (b) => b.units.some((u) => u.latePickup)
const isTask = (b) =>
  admin.value
    ? b.stage === 'pending' ||
      needsCar(b) ||
      late(b) ||
      pending(b) ||
      b.units.some((u) => u.state === 'checking') ||
      b.stage === 'overdue'
    : b.units.some(waitingUnit) ||
      ['revision', 'out', 'assigned', 'overdue'].includes(b.stage) ||
      b.units.some((u) => u.state === 'out')
const tasks = computed(() => all.value.filter(isTask).sort((a, b) => a.end - b.end))
const nav = computed(() => [
  ['home', admin.value ? '调度工作台' : '用车首页', LayoutDashboard],
  ['orders', admin.value ? '用车预约' : '我的预约', ClipboardList, tasks.value.length],
  ...(admin.value
    ? [
        ['cars', '车辆台账', CarFront],
        ['accounts', '账号管理', UsersRound],
      ]
    : []),
  ['news', '消息中心', Bell, unread.value],
  ['profile', '我的账号', UserRound],
])
const today = computed(() => date(state.value.now, 'day'))
const todayText = computed(() => {
  const d = new Date(today.value + 'T00:00:00Z')
  return d.getUTCMonth() + 1 + '月' + d.getUTCDate() + '日  星期' + '日一二三四五六'[d.getUTCDay()]
})
const schedule = computed(() => {
  const a = epoch(today.value + 'T00:00') + offset.value * 86400
  const rows = []
  for (const b of all.value)
    if (b.state === 'allocated' && b.start < a + 86400 && b.end > a) {
      for (const u of b.units) {
        if (
          !['assigned', 'out', 'checking', 'returned'].includes(u.state) ||
          (u.start || b.start) >= a + 86400
        )
          continue
        const s = Math.max(0, ((u.start || b.start) - a) / 864),
          end = Math.min(100, (b.end - a) / 864)
        rows.push({ plate: u.plate, b, u, left: s + '%', width: end - s + '%' })
      }
    }
  return { a, rows: rows.sort((x, y) => x.b.start - y.b.start) }
})
const count = (k) =>
  all.value.filter((b) =>
    k === 'assigned'
      ? b.units.some((u) => u.state === 'assigned')
      : k === '延期'
        ? pending(b)
        : k === 'checking'
          ? b.units.some((u) => u.state === 'checking')
          : b.stage === k,
  ).length
const status = (c) => (c.condition === '正常' ? c.busy?.reason || '可派' : c.condition)
const match = (...parts) => parts.join(' ').toLowerCase().includes(q.value.toLowerCase().trim())
const orders = computed(() =>
  all.value.filter(
    (b) =>
      (filter.value === '全部' ||
        (filter.value === '待办' && isTask(b)) ||
        names[b.stage] === filter.value ||
        (filter.value === '待补派' && needsCar(b)) ||
        (filter.value === '超时未取' && late(b)) ||
        (filter.value === '待取车' && b.units.some((u) => u.state === 'assigned')) ||
        (filter.value === '待验收' && b.units.some((u) => u.state === 'checking')) ||
        (filter.value === '待批延期' && pending(b))) &&
      match(b.code, b.dest, b.name, b.dept, b.purpose, ...b.units.map((u) => u.plate)),
  ),
)
const vehicles = computed(() =>
  cars.value.filter(
    (c) =>
      (filter.value === '全部' || filter.value === status(c)) && match(c.model, c.plate, c.owner, c.place),
  ),
)
const members = computed(() => people.value.filter((u) => match(u.staff, u.dept, u.name)))
const opNames = {
  detail: '预约详情',
  submit: '申请用车',
  resubmit: '修改预约',
  dispatch: '安排车辆',
  reject: '打回修改',
  give: '确认交车',
  withdraw: '撤回派车',
  cancel: '取消整单',
  cancel_unit: '取消该车预约',
  unassign: '取消派车',
  reassign: '重新派车',
  extend: '申请延期',
  approve: '同意延期',
  deny: '拒绝延期',
  return: '提交还车',
  inspect: '验收车辆',
  create: '新增车辆',
  edit: '车辆档案',
  remove: '移除车辆',
  add: '添加账号',
  reset: '重置密码',
  disable: '停用账号',
  enable: '启用账号',
  password: '修改密码',
}
const apply = computed(() => ['submit', 'resubmit'].includes(modal.value))
const allAssigned = computed(() => book.value?.units.every((u) => u.state === 'assigned'))
const canCancelAll = computed(
  () =>
    book.value?.state === 'allocated' &&
    book.value.units.every((u) => waitingUnit(u) || u.state === 'cancelled') &&
    book.value.units.filter(waitingUnit).length > 1,
)
const canExtend = computed(() => book.value?.units.some((u) => u.state === 'out') && !pending(book.value))
const first = computed(() => me.value?.rotate)
let refreshId = 0,
  timer,
  toastTimer,
  lookup = 0,
  lookupTimer
function toast(s) {
  msg.value = s
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => (msg.value = ''), 2700)
}
function clearImages() {
  thumbs.value.forEach(URL.revokeObjectURL)
  thumbs.value = []
  files.value = []
}
function close() {
  if (first.value) return
  clearImages()
  modal.value = ''
  error.value = ''
  photo.value = ''
  lookup++
  available.value = null
}
function reset() {
  refreshId++
  state.value = null
  people.value = []
  login.value = {}
  showPwd.value = false
  page.value = 'home'
  close()
  book.value = null
  car.value = null
  form.value = {}
  q.value = ''
  filter.value = '全部'
  offset.value = 0
}
function fail(e) {
  if (e.status === 401 && me.value) reset()
  const m = e.message === 'Failed to fetch' ? '连接中断，请刷新确认提交结果' : e.message
  if (modal.value || !me.value) error.value = m
  else toast(m)
}
async function run(task) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await task()
  } catch (e) {
    fail(e)
  } finally {
    busy.value = false
  }
}
async function refresh() {
  const id = ++refreshId
  const data = await request('state')
  if (id !== refreshId) return
  state.value = data
  if (data.me.rotate) {
    if (modal.value !== 'password') open('password')
    return
  }
  if (page.value === 'accounts' && admin.value) {
    const r = await request('accounts')
    if (id === refreshId && page.value === 'accounts') people.value = r.people
  }
}
function filterOrders(label) {
  filter.value = label
  limit.value = 20
}
function go(to, f = '全部') {
  if (first.value) return
  page.value = to
  q.value = ''
  filter.value = f
  limit.value = 20
  offset.value = 0
  close()
  people.value = []
  window.scrollTo(0, 0)
  if (to === 'accounts') run(refresh)
}
function signIn() {
  run(async () => {
    await request('login', login.value)
    login.value = {}
    await refresh()
  })
}
function logout() {
  run(async () => {
    await request('logout', {})
    reset()
  })
}
function detail(b) {
  book.value = b
  open('detail')
}
function open(key, extra = {}) {
  clearImages()
  error.value = ''
  available.value = null
  lookup++
  let b = book.value
  const t = Math.ceil((Date.now() / 1000 + 600) / 900) * 900
  const data = { op: key, ...extra }
  if (['submit', 'resubmit'].includes(key)) {
    Object.assign(data, {
      origin: '公司总部',
      count: 1,
      people: 1,
      start: date(t, 'input'),
      end: date(t + 10800, 'input'),
    })
    if (key === 'resubmit') {
      for (const k of ['origin', 'dest', 'purpose', 'need', 'count', 'people', 'km']) data[k] = b[k]
      data.start = date(b.start, 'input')
      data.end = date(b.end, 'input')
    }
  } else if (key === 'dispatch')
    Object.assign(data, { cars: [], pickup: date(b.start, 'input'), point: b.origin })
  else if (key === 'unassign') data.condition = '保持原状态'
  else if (key === 'reassign') data.pickup = date(Math.max(b.pickup, state.value.now), 'input')
  else if (key === 'extend') data.until = date(b.end + 3600, 'input')
  else if (key === 'return') data.answers = state.value.items.map(() => null)
  else if (key === 'inspect') data.condition = '正常'
  else if (key === 'create') Object.assign(data, { kind: '轿车', condition: '正常' })
  else if (key === 'edit') {
    car.value = extra
    for (const k of ['id', 'plate', 'owner', 'place', 'model', 'kind', 'condition', 'version'])
      data[k] = extra[k]
    delete data.history
    delete data.busy
  } else if (key === 'add') data.role = 'user'
  form.value = data
  modal.value = key
}
watch(
  () => [modal.value, form.value.start, form.value.end, form.value.pickup],
  () => {
    const id = ++lookup
    clearTimeout(lookupTimer)
    if (!apply.value && !['dispatch', 'reassign'].includes(modal.value)) return
    available.value = null
    const f = form.value,
      b = book.value,
      dispatch = ['dispatch', 'reassign'].includes(modal.value)
    const a =
        modal.value === 'reassign'
          ? Math.max(state.value.now, Math.min(b.start, epoch(f.pickup)))
          : dispatch
            ? Math.min(b.start, epoch(f.pickup))
            : epoch(f.start),
      z = dispatch ? b.end : epoch(f.end)
    if (dispatch) f.cars = []
    if (modal.value === 'reassign') f.car = ''
    if (!(z > a)) return
    lookupTimer = setTimeout(async () => {
      try {
        const d = await request('state?start=' + a + '&end=' + z)
        if (id === lookup) available.value = d
      } catch (e) {
        if (id === lookup) fail(e)
      }
    }, 170)
  },
)
function choose(id) {
  if (modal.value === 'reassign') {
    form.value.car = id
    return
  }
  const list = form.value.cars
  if (list.includes(id)) list.splice(list.indexOf(id), 1)
  else if (list.length < book.value.count) list.push(id)
  else toast('已选足申请数量')
}
function upload(e) {
  const list = [...files.value, ...e.target.files]
  e.target.value = ''
  if (list.length > 3 || list.some((f) => f.size > 8 * 1024 * 1024)) {
    error.value = '最多 3 张，每张不超过 8 MB'
    return
  }
  error.value = ''
  clearImages()
  files.value = list
  thumbs.value = list.map((f) => URL.createObjectURL(f))
}
function drop(i) {
  URL.revokeObjectURL(thumbs.value[i])
  thumbs.value.splice(i, 1)
  files.value.splice(i, 1)
}
function send() {
  run(async () => {
    const f = form.value,
      op = f.op,
      b = book.value
    if (['add', 'reset', 'disable', 'enable', 'password'].includes(op)) {
      await request('accounts', f)
      if (op === 'password') {
        reset()
        toast('密码已更新，请重新登录')
        return
      }
    } else {
      const d = { ...f }
      if (!['submit', 'create', 'edit', 'remove'].includes(op)) {
        d.id = b.id
        d.version = b.version
      }
      for (const key of ['start', 'end', 'pickup', 'until']) if (d[key]) d[key] = epoch(d[key])
      if (apply.value && !available.value) throw Error('请检查起止时间，等待查询可用车辆')
      if (op === 'dispatch' && d.cars.length !== b.count) throw Error('请选足 ' + b.count + ' 辆车')
      if (op === 'reassign' && !d.car) throw Error('请选择一辆可用车辆')
      let payload = d
      if (op === 'return') {
        if (d.answers.includes(null)) throw Error('请逐项确认车况')
        if (!files.value.length) throw Error('请上传还车照片')
        payload = new FormData()
        payload.append('data', JSON.stringify(d))
        files.value.forEach((f) => payload.append('photos', f))
      }
      await request('action', payload)
    }
    close()
    toast(opNames[op] + '成功')
    await refresh()
  })
}
function read(list, openItem = false) {
  run(async () => {
    const ids = list.filter((n) => !n.seen).map((n) => n.id)
    if (ids.length) {
      for (let j = 0; j < ids.length; j += 200)
        await request('action', { op: 'read', ids: ids.slice(j, j + 200) })
      await refresh()
    }
    if (openItem) {
      const b = all.value.find((b) => b.id === list[0].booking)
      if (b) detail(b)
    }
  })
}
function esc(e) {
  if (e.key === 'Escape' && !busy.value) {
    if (photo.value) photo.value = ''
    else close()
  }
}
onMounted(async () => {
  document.addEventListener('keydown', esc)
  try {
    await refresh()
  } catch (e) {
    if (e.status !== 401) fail(e)
  } finally {
    waiting.value = false
  }
  timer = setInterval(() => {
    if (me.value && !busy.value && !modal.value && !document.hidden) refresh().catch(fail)
  }, 25000)
})
onUnmounted(() => {
  clearInterval(timer)
  clearTimeout(lookupTimer)
  clearTimeout(toastTimer)
  clearImages()
  document.removeEventListener('keydown', esc)
})
</script>
<template>
  <view class="app">
    <view v-if="waiting" class="loading">正在打开行序车务…</view>
    <view v-else-if="!me" class="login">
      <view class="picture">
        <view class="brand"><Pic src="/static/logo.svg" alt="" />行序车务</view>
        <h1>企业用车管理</h1>
        <p>用车预约、车辆调度与归还验收</p>
      </view>
      <view class="loginPanel">
        <FormBox @submit.prevent="signIn">
          <view class="brand"><Pic src="/static/logo.svg" alt="" />行序车务</view>
          <h2>账号登录</h2>
          <p>使用公司分配的工号和密码登录</p>
          <Field
            v-model="login.staff"
            title="工号"
            name="staff"
            placeholder="请输入工号"
            autocomplete="username"
            maxlength="32"
          />
          <view class="pass"
            ><Field
              v-model="login.password"
              title="密码"
              name="password"
              :type="showPwd ? 'text' : 'password'"
              placeholder="请输入密码"
              autocomplete="current-password"
              maxlength="128" />
            <Btn class="icon" aria-label="切换密码显示" @click="showPwd = !showPwd"
              ><EyeOff v-if="showPwd" /><Eye v-else /></Btn
          ></view>
          <p v-if="error" class="error">{{ error }}</p>
          <Btn class="primary" type="submit" :disabled="busy"
            >{{ busy ? '登录中…' : '登录' }} <ArrowRight
          /></Btn>
          <small>忘记密码或需要开通账号，请联系车辆管理员</small>
        </FormBox>
      </view>
    </view>
    <template v-else-if="!first">
      <aside>
        <view class="brand"><Pic src="/static/logo.svg" alt="" />行序车务</view>
        <nav>
          <Btn v-for="n in nav" :key="n[0]" :class="{ active: page === n[0] }" @click="go(n[0])">
            <component :is="n[2]" /><span>{{ n[1] }}</span
            ><i v-if="n[3]">{{ n[3] }}</i>
          </Btn>
        </nav>
        <Btn class="identity" @click="go('profile')"
          ><b class="avatar">{{ me.name.slice(-1) }}</b>
          <view
            ><strong>{{ me.name }}</strong
            ><small>{{ me.dept }}</small></view
          ><Settings2 />
        </Btn>
      </aside>
      <main>
        <header>
          <view
            ><h1>{{ nav.find((n) => n[0] === page)?.[1] }}</h1>
            <p>{{ todayText }}　{{ me.dept }} · {{ me.name }}</p></view
          >
          <view class="row">
            <Btn class="icon" aria-label="刷新" @click="run(refresh)" :disabled="busy"><RefreshCw /></Btn>
            <Btn class="icon dot" aria-label="消息中心" @click="go('news')"
              ><Bell /><i v-if="unread"
            /></Btn>
            <Btn v-if="!admin && page !== 'profile'" class="primary" @click="open('submit')"
              ><Plus />申请用车</Btn
            >
            <Btn v-if="admin && page === 'cars'" class="primary" @click="open('create')"
              ><Plus />新增车辆</Btn
            >
            <Btn v-if="admin && page === 'accounts'" class="primary" @click="open('add')"
              ><Plus />添加账号</Btn
            >
          </view>
        </header>
        <template v-if="page === 'home'">
          <view class="overview">
            <section class="hero">
              <view class="sub"><CarFront /> 当前可派车辆</view>
              <view class="figure"
                >{{ state.count }} <span>辆{{ admin ? ' / 共 ' + cars.length + ' 辆' : '' }}</span></view
              >
              <Btn v-if="admin" @click="go('cars', '可派')">查看可派车辆 <ArrowRight /></Btn>
              <Btn v-else @click="open('submit')">预约车辆 <ArrowRight /></Btn>
            </section>
            <section class="panel tally">
              <h2>{{ admin ? '调度待办' : '预约进度' }}</h2>
              <view>
                <Btn
                  v-for="item in admin
                    ? [
                        ['pending', '待派车'],
                        ['checking', '待验收'],
                        ['延期', '待批延期'],
                        ['overdue', '逾期未还'],
                      ]
                    : [
                        ['pending', '待派车'],
                        ['assigned', '待取车'],
                        ['out', '用车中'],
                        ['revision', '已打回'],
                      ]"
                  :key="item[0]"
                  @click="go('orders', item[1])"
                >
                  <span>{{ item[1] }}<ChevronRight /></span
                  ><b :class="item[0]">{{ count(item[0]) }}</b></Btn
                >
              </view>
            </section>
          </view>
        </template>
        <section v-if="page === 'orders' || page === 'home'" class="panel">
          <view v-if="page === 'home'" class="split"
            ><h2>{{ admin ? '待处理预约' : '最近预约' }}</h2>
            <Btn class="link" @click="go('orders')">全部预约 <ArrowRight /></Btn
          ></view>
          <template v-else>
            <view class="search"
              ><Search /><Field
                v-model="q"
                :optional="true"
                :placeholder="admin ? '搜索预约号、姓名、部门、目的地或车牌' : '搜索预约号、目的地或事由'"
            /></view>
            <view class="tabs"
              ><Btn
                v-for="k in [
                  '全部',
                  '待办',
                  '待派车',
                  '已打回',
                  '待补派',
                  '待取车',
                  '超时未取',
                  '已过期',
                  '用车中',
                  '待批延期',
                  '待验收',
                  '逾期未还',
                  '已完成',
                  '已取消',
                ]"
                :key="k"
                :class="{ on: k === filter }"
                @click="filterOrders(k)"
                >{{ k }}</Btn
              ></view
            >
          </template>
          <view class="records">
            <view class="record title"
              ><span>用车行程</span><span>计划用车时间</span><span>{{ admin ? '申请人' : '事由' }}</span
              ><span>数量</span><span>状态</span><span
            /></view>
            <Btn
              v-for="b in page === 'home' ? (admin ? tasks : all).slice(0, 5) : orders.slice(0, limit)"
              :key="b.id"
              class="record"
              @click="detail(b)"
            >
              <view
                ><strong>{{ b.dest }}</strong
                ><small>{{ b.code }} · {{ b.origin }}出发</small
                ><small v-if="mix(b)" class="mix">{{ mix(b) }}</small></view
              >
              <view class="dates">{{ date(b.plan || b.start) }} <em>至</em> {{ date(b.end) }}</view>
              <view class="applicant"
                >{{ admin ? b.name : b.purpose }}<small v-if="admin">{{ b.dept }}</small></view
              >
              <span class="qty">{{ b.count }} 辆</span>
              <span class="tag" :class="pending(b) ? 'pending' : b.stage">{{ tags(b) }}</span
              ><ChevronRight />
            </Btn>
          </view>
          <view class="empty" v-if="!(page === 'home' ? (admin ? tasks : all) : orders).length"
            ><Inbox />{{ page === 'home' && admin ? '当前没有待处理预约' : '没有符合条件的预约' }}</view
          >
          <Btn v-if="page === 'orders' && orders.length > limit" class="more" @click="limit += 20"
            >加载更多</Btn
          >
        </section>
        <section class="panel" v-if="page === 'home' && admin">
          <view class="split"
            ><h2>车辆排期</h2>
            <view class="row">
              <Btn class="icon" aria-label="前一天" @click="offset--"><ChevronLeft /></Btn>
              <Btn class="link" @click="offset = 0">{{
                offset === 0 ? '今天' : date(schedule.a).slice(0, 5)
              }}</Btn>
              <Btn class="icon" aria-label="后一天" @click="offset++"><ChevronRight /></Btn></view
          ></view>
          <view v-if="schedule.rows.length" class="timeline">
            <view class="line"
              ><small>车牌</small
              ><view class="split"
                ><small v-for="k in ['00', '04', '08', '12', '16', '20', '24']" :key="k">{{
                  k
                }}</small></view
              ></view
            >
            <Btn class="line" v-for="r in schedule.rows" :key="r.b.id + r.u.no" @click="detail(r.b)">
              <strong>{{ r.plate }}</strong
              ><view class="track">
                <span :class="r.u.state" :style="{ left: r.left, width: r.width }">{{ r.b.dest }}</span>
              </view>
            </Btn>
          </view>
          <view v-else class="empty"><CalendarDays />当天暂无车辆安排</view>
        </section>
        <section v-if="page === 'cars'" class="panel">
          <view class="search"
            ><Search /><Field v-model="q" :optional="true" placeholder="搜索车牌、车型、管理人或停车位置"
          /></view>
          <view class="tabs"
            ><Btn
              v-for="s in [
                '全部',
                '可派',
                '已安排',
                '使用中',
                '待验收',
                '逾期未还',
                '待检查',
                '维修中',
                '停用',
              ]"
              :key="s"
              :class="{ on: s === filter }"
              @click="filter = s"
              >{{ s }}</Btn
            ></view
          >
          <view class="tiles">
            <Btn v-for="c in vehicles" :key="c.id" class="tile" @click="open('edit', c)">
              <view class="split"
                ><b>{{ c.plate }}</b
                ><span class="tag" :class="status(c) === '可派' ? 'out' : 'pending'">{{
                  status(c)
                }}</span></view
              >
              <strong>{{ c.model }} · {{ c.kind }}</strong>
              <small><UserRound />{{ c.owner || '未指定管理人' }}</small>
              <small><MapPin />{{ c.place || '未填写停放地点' }}</small>
              <small v-if="c.busy">{{ c.busy.code }} · {{ c.busy.department }}</small>
            </Btn>
          </view>
          <view v-if="!vehicles.length" class="empty"><CarFront />暂无符合条件的车辆</view>
        </section>
        <section v-if="page === 'accounts'" class="panel">
          <view class="search"
            ><Search /><Field v-model="q" :optional="true" placeholder="搜索工号、姓名或部门"
          /></view>
          <view v-for="u in members" :key="u.id" class="person split">
            <view
              ><strong>{{ u.name }}　{{ u.staff }}</strong
              ><small
                >{{ u.dept }} · {{ u.role === 'admin' ? '管理员' : '用车人' }} ·
                {{ u.active ? (u.rotate ? '待改密' : '正常') : '已停用' }}</small
              ></view
            >
            <view v-if="u.id !== me.id" class="row">
              <Btn class="link" @click="open('reset', { id: u.id, name: u.name })">重置密码</Btn>
              <Btn
                :class="u.active ? 'danger' : 'link'"
                @click="open(u.active ? 'disable' : 'enable', { id: u.id, name: u.name })"
                >{{ u.active ? '停用' : '启用' }}</Btn
              > </view
            ><small v-else>当前账号</small>
          </view>
          <view v-if="!members.length" class="empty">暂无匹配账号</view>
        </section>
        <section v-if="page === 'news'" class="panel">
          <view class="split"
            ><h2>未读 {{ unread }}</h2>
            <Btn
              class="link"
              :disabled="!notices.slice(0, limit).some((n) => !n.seen)"
              @click="read(notices.slice(0, limit))"
              >当前列表标为已读</Btn
            ></view
          >
          <Btn v-for="n in notices.slice(0, limit)" :key="n.id" class="notice" @click="read([n], true)">
            <i v-if="!n.seen" /><span
              >{{ n.text }}<small>{{ date(n.at) }}</small></span
            ><ChevronRight
          /></Btn>
          <Btn v-if="notices.length > limit" class="more" @click="limit += 20">加载更多</Btn>
          <view v-if="!notices.length" class="empty"><Inbox />暂无消息</view>
        </section>
        <section v-if="page === 'profile'" class="panel">
          <view class="person row"
            ><b class="avatar">{{ me.name.slice(-1) }}</b
            ><view
              ><strong>{{ me.name }}　{{ me.staff }}</strong
              ><small>{{ me.dept }} · {{ admin ? '车辆管理员' : '用车人' }}</small></view
            ></view
          >
          <Btn class="notice" @click="open('password')"><KeyRound />修改密码<ChevronRight /></Btn>
          <Btn class="notice danger" @click="logout"><LogOut />退出登录</Btn>
        </section>
      </main>
    </template>
    <view v-if="modal" class="overlay" @click.self="!busy && close()">
      <view role="dialog" aria-modal="true" class="dialog" :key="modal">
        <view class="split modalHead">
          <h2>{{ first ? '首次登录，请修改密码' : opNames[modal] }}</h2>
          <Btn v-if="!first" class="icon" aria-label="关闭" :disabled="busy" @click="close"><X /></Btn>
          <Btn v-else class="link" @click="logout">退出登录</Btn>
        </view>
        <template v-if="modal === 'detail'">
          <view class="inner">
            <view class="route"
              ><view class="split"
                ><span>{{ book.code }}</span
                ><span class="tag" :class="book.stage">{{ tags(book) }}</span></view
              >
              <h3>{{ book.origin }} <ArrowRight /> {{ book.dest }}</h3>
              {{ date(book.plan || book.start) }} 至 {{ date(book.end) }}
            </view>
            <view class="facts">
              <span>申请人</span><strong>{{ book.name }} · {{ book.dept }}</strong> <span>用车需求</span
              ><strong>{{ book.count }} 辆 · {{ book.people }} 人 · {{ book.km }} 公里</strong>
              <span>事由</span><strong>{{ book.purpose }}</strong>
              <template v-if="book.need"
                ><span>用车条件</span><strong>{{ book.need }}</strong></template
              >
              <template v-if="book.point"
                ><span>取车安排</span
                ><strong
                  >{{ book.units.some((u) => u.pickup) ? '时间见各车安排' : date(book.pickup) }} ·
                  {{ book.point }} {{ book.handoff }}</strong
                ></template
              >
            </view>
            <p v-if="mix(book)" class="hint">{{ mix(book) }}</p>
            <p v-if="book.reason" class="warn">打回原因　{{ book.reason }}</p>
            <view v-if="book.extension" class="warn"
              >延期至 {{ date(book.extension.until) }} ·
              {{
                { pending: '待审批', approved: '已通过', denied: '未通过', ended: '已结束' }[
                  book.extension.state
                ]
              }}
              <p>{{ book.extension.reason }} {{ book.extension.reply }}</p>
              <view class="row" v-if="pending(book) && admin"
                ><Btn class="secondary" @click="open('deny')">拒绝延期</Btn
                ><Btn class="primary" @click="open('approve')">同意延期</Btn></view
              >
            </view>
            <view v-for="u in book.units" :key="u.no" class="unit">
              <view class="split"
                ><strong>{{ u.no }} 号车　{{ u.plate }}</strong
                ><span class="tag" :class="u.latePickup ? 'latePickup' : u.state">{{
                  unitLabel(u, book)
                }}</span></view
              >
              <p v-if="u.state === 'assigned'">
                取车时间　{{ date(u.pickup || book.pickup) }} · {{ book.point }}
              </p>
              <p v-if="u.state === 'expired'">到期未取，已解除占用 · {{ date(u.expiredAt) }}</p>
              <p v-if="u.state === 'cancelled'">用车人已取消 · {{ date(u.cancelledAt) }}</p>
              <p v-if="u.state === 'redispatch'">等待管理员重新分配车辆</p>
              <template v-if="admin"
                ><p v-for="(change, i) in u.changes" :key="i">
                  {{ date(change.at) }} · {{ change.actor }} 撤下 {{ change.plate }} ·
                  {{ change.condition }} · {{ change.reason }}
                </p></template
              >
              <p v-if="u.taken">{{ date(u.taken) }} 已交车 · {{ u.givenBy }}</p>
              <template v-if="u.photos">
                <p>停车位置　{{ u.parking }}</p>
                <p>
                  车况　{{ state.items.filter((_, i) => u.answers[i] === '有').join('、') || '无异常' }}
                  {{ u.details }}
                </p>
                <view class="thumbs"
                  ><Btn v-for="id in u.photos" :key="id" @click="photo = '/api/photo/' + id"
                    ><Pic :src="'/api/photo/' + id" alt="还车照片" /></Btn
                ></view>
              </template>
              <p v-if="u.result">{{ date(u.returned) }} 验收 · {{ u.result }} {{ u.note }}</p>
              <Btn
                v-if="!admin && waitingUnit(u)"
                class="danger unitAction"
                @click="open('cancel_unit', { no: u.no })"
                >取消该车预约</Btn
              >
              <Btn
                v-if="admin && u.state === 'redispatch'"
                class="primary"
                @click="open('reassign', { no: u.no })"
                >重新派车</Btn
              >
              <Btn
                v-if="admin && u.state === 'assigned'"
                class="secondary unitAction"
                @click="open('unassign', { no: u.no })"
                >取消派车</Btn
              >
              <Btn
                v-if="admin && u.state === 'assigned'"
                class="primary"
                @click="open('give', { no: u.no })"
                >确认交车</Btn
              >
              <Btn v-if="!admin && u.state === 'out'" class="primary" @click="open('return', { no: u.no })"
                >办理还车</Btn
              >
              <Btn
                v-if="admin && u.state === 'checking'"
                class="primary"
                @click="open('inspect', { no: u.no })"
                >验收车辆</Btn
              >
            </view>
            <h4>操作记录</h4>
            <p v-for="(l, i) in book.log" :key="i" class="history">
              {{ date(l.at) }}　{{ l.actor }}　{{ l.text }}
            </p>
          </view>
          <view class="actions">
            <template v-if="admin">
              <template v-if="book.state === 'pending'">
                <Btn class="secondary" @click="open('reject')">打回修改</Btn
                ><Btn class="primary" @click="open('dispatch')">安排车辆</Btn>
              </template>
              <Btn v-if="book.state === 'allocated' && allAssigned" class="danger" @click="open('withdraw')"
                >撤回派车</Btn
              >
            </template>
            <template v-else>
              <Btn
                v-if="['pending', 'revision'].includes(book.state) || canCancelAll"
                class="danger"
                @click="open('cancel')"
                >取消整单</Btn
              >
              <Btn v-if="book.state === 'revision'" class="primary" @click="open('resubmit')">修改预约</Btn>
              <Btn v-if="canExtend" class="primary" @click="open('extend')">申请延期</Btn>
            </template>
            <Btn class="secondary" @click="close">关闭</Btn>
          </view>
        </template>
        <FormBox v-else @submit.prevent="send">
          <view class="inner grid">
            <template v-if="apply">
              <Field v-model="form.start" name="start" title="出发时间" type="datetime-local" />
              <Field v-model="form.end" name="end" title="返回时间" type="datetime-local" />
              <view class="wide hint"
                >北京时间 ·
                {{ available ? '该时段可派 ' + available.count + ' 辆' : '请确认时间，正在查询余量' }}</view
              >
              <Field v-model="form.origin" name="origin" title="出发地点" maxlength="100" />
              <Field v-model="form.dest" name="dest" title="目的地" maxlength="100" />
              <Field v-model="form.count" name="count" title="车辆数量" type="number" min="1" max="9999" />
              <Field
                v-model="form.people"
                name="people"
                title="乘车人数"
                type="number"
                min="1"
                max="9999"
              />
              <Field v-model="form.km" name="km" title="预计公里数" type="number" min="1" max="1000000" />
              <Field v-model="form.need" title="用车条件（选填）" :optional="true" maxlength="200" />
              <Field
                v-model="form.purpose"
                name="purpose"
                title="用车事由"
                type="textarea"
                :wide="true"
                maxlength="300"
              />
              <Field
                v-if="available && available.count < Number(form.count)"
                v-model="form.wait"
                title="当前余量不足，仍提交并等待调度"
                type="checkbox"
                :wide="true"
              />
              <Field
                v-model="form.consent"
                title="我已确认用车信息，并承担用车期间的车辆保管责任"
                name="consent"
                type="checkbox"
                :wide="true"
              />
            </template>
            <template v-else-if="modal === 'cancel_unit'">
              <strong class="wide">确认取消 {{ book.code }} 的 {{ form.no }} 号车预约？</strong>
              <p class="wide">这辆车将不再为你保留，无需归还。其他车辆的安排不受影响，管理员会收到通知。</p>
            </template>
            <template v-else-if="modal === 'unassign'">
              <strong class="wide"
                >{{ book.code }} · {{ form.no }} 号车 ·
                {{ book.units.find((u) => u.no === form.no).plate }}</strong
              >
              <p class="wide">取消后保留用车需求，可单独重新派车。若原车故障，请同时标记待检查或维修中。</p>
              <Field
                v-model="form.condition"
                title="原车辆状态"
                :choices="['保持原状态', '待检查', '维修中']"
                :wide="true"
              />
              <Field
                v-model="form.reason"
                name="reason"
                title="取消派车原因"
                type="textarea"
                maxlength="300"
                :wide="true"
              />
            </template>
            <template v-else-if="['dispatch', 'reassign'].includes(modal)">
              <view class="hint wide"
                >{{ book.name }} · {{ book.dest }}　{{ date(book.start) }} 至 {{ date(book.end) }}</view
              >
              <Field v-model="form.pickup" title="取车时间" type="datetime-local" />
              <p v-if="modal === 'reassign'" class="wide">
                {{ form.no }} 号车 · 取车地点沿用 {{ book.point }}
              </p>
              <template v-if="modal === 'dispatch'">
                <Field v-model="form.point" title="取车地点" maxlength="100" />
                <Field
                  v-model="form.handoff"
                  title="交接说明（选填）"
                  :wide="true"
                  :optional="true"
                  maxlength="200"
                />
                <strong class="wide"
                  >按交车顺序选择　{{ form.cars.length }} / {{ book.count }} 辆</strong
                > </template
              ><strong class="wide" v-else>请选择一辆替换车辆</strong>
              <view class="wide vehicles">
                <Btn
                  v-for="c in cars.filter((c) => available?.free?.includes(c.id))"
                  :key="c.id"
                  :class="{ selected: modal === 'reassign' ? form.car === c.id : form.cars.includes(c.id) }"
                  @click="choose(c.id)"
                >
                  <view
                    ><strong>{{ c.plate }} · {{ c.model }}</strong
                    ><small>{{ c.place }}　{{ c.owner }}</small></view
                  ><b>{{
                    modal === 'reassign'
                      ? form.car === c.id
                        ? '已选'
                        : '＋'
                      : form.cars.includes(c.id)
                        ? form.cars.indexOf(c.id) + 1
                        : '＋'
                  }}</b>
                </Btn>
                <p v-if="!available || !available.count">
                  {{ available ? '暂无可用车辆，请稍后再试' : '查询中，请确认取车时间早于还车时间' }}
                </p>
              </view>
            </template>
            <template v-else-if="['reject', 'deny', 'withdraw', 'extend'].includes(modal)">
              <Field
                v-if="modal === 'extend'"
                v-model="form.until"
                title="延期至"
                type="datetime-local"
                :wide="true"
              />
              <Field
                v-model="form.reason"
                title="原因"
                name="reason"
                type="textarea"
                maxlength="300"
                :wide="true"
              />
            </template>
            <template v-else-if="modal === 'return'">
              <strong class="wide">{{ book.code }} · {{ form.no }} 号车</strong>
              <view class="wide checks"
                ><view class="split" v-for="(item, i) in state.items" :key="item"
                  >{{ item }}
                  <view class="row"
                    ><Btn
                      v-for="v in ['无', '有']"
                      :key="v"
                      :class="{ selected: form.answers[i] === v }"
                      @click="form.answers[i] = v"
                      >{{ v }}</Btn
                    ></view
                  >
                </view></view
              >
              <Field v-model="form.parking" title="停车位置" name="parking" :wide="true" maxlength="100" />
              <Field
                v-model="form.details"
                :title="'异常经过及处理情况' + (form.answers.includes('有') ? '' : '（选填）')"
                type="textarea"
                :optional="!form.answers.includes('有')"
                :wide="true"
                maxlength="600"
              />
              <view class="wide"
                ><strong>还车照片</strong>
                <p>1 至 3 张，支持 JPG、PNG、WebP，每张最多 8 MB</p>
                <view class="thumbs"
                  ><Btn v-for="(src, i) in thumbs" :key="src" @click="drop(i)"
                    ><Pic :src="src" alt="移除照片" /><X
                  /></Btn>
                  <view class="upload" v-if="files.length < 3"
                    ><ImagePlus />添加照片<Field
                      title="添加照片"
                      type="file"
                      accept="image/jpeg,image/png,image/webp"
                      multiple
                      :optional="true"
                      @change="upload"
                  /></view>
                </view>
              </view>
            </template>
            <template v-else-if="modal === 'inspect'">
              <strong class="wide"
                >{{ book.code }} · {{ form.no }} 号车 ·
                {{ book.units.find((u) => u.no === form.no).plate }}</strong
              >
              <Field
                v-model="form.condition"
                title="验收结果"
                :choices="state.conditions.slice(0, 3)"
                :wide="true"
              />
              <Field
                v-model="form.note"
                :title="'验收说明' + (form.condition === '正常' ? '（选填）' : '')"
                type="textarea"
                :optional="form.condition === '正常'"
                :wide="true"
                maxlength="400"
              />
            </template>
            <template v-else-if="['edit', 'create'].includes(modal)">
              <Field v-model="form.plate" title="车牌" name="plate" maxlength="14" />
              <Field v-model="form.model" title="车辆型号" name="model" maxlength="40" />
              <Field v-model="form.kind" title="类型" :choices="state.kinds" />
              <Field v-model="form.condition" title="车辆状态" :choices="state.conditions" />
              <Field v-model="form.owner" title="管理人（选填）" :optional="true" maxlength="32" />
              <Field v-model="form.place" title="停放位置（选填）" :optional="true" maxlength="90" />
              <Field
                v-model="form.note"
                title="维护说明（选填）"
                :wide="true"
                :optional="true"
                type="textarea"
                maxlength="400"
              />
              <view class="wide" v-if="modal === 'edit' && car.history.length"
                ><h4>维护记录</h4>
                <p class="history" v-for="(l, i) in car.history" :key="i">
                  {{ date(l.at) }}　{{ l.actor }}　{{ l.text }}
                </p></view
              >
            </template>
            <template v-else-if="['add', 'reset', 'password'].includes(modal)">
              <template v-if="modal === 'add'">
                <Field v-model="form.staff" name="staff" title="工号" maxlength="32" autocomplete="off" />
                <Field v-model="form.name" name="name" title="姓名" maxlength="40" />
                <Field v-model="form.dept" name="dept" title="部门" maxlength="60" />
                <Field
                  v-model="form.role"
                  title="角色"
                  :choices="[
                    { key: 'user', name: '用车人' },
                    { key: 'admin', name: '车辆管理员' },
                  ]"
                />
              </template>
              <strong class="wide" v-if="modal === 'reset'">为 {{ form.name }} 设置临时密码</strong>
              <Field
                v-if="modal === 'password'"
                v-model="form.old"
                name="old"
                title="当前密码"
                type="password"
                :wide="true"
                autocomplete="current-password"
              />
              <Field
                v-model="form.password"
                name="password"
                :title="modal === 'password' ? '新密码' : '临时密码'"
                type="password"
                :wide="true"
                minlength="12"
                maxlength="128"
                autocomplete="new-password"
              />
              <p class="wide">
                密码需 12 至 128 位，不能为纯数字。{{
                  modal === 'password' ? '修改后需重新登录。' : '首次登录时必须修改。'
                }}
              </p>
            </template>
            <strong class="wide" v-else
              >确认{{ opNames[modal] }}？　{{ form.name || form.plate || book?.code }}
              {{ form.no ? form.no + ' 号车' : '' }}
              {{ modal === 'approve' ? '至 ' + date(book.extension.until) : '' }}</strong
            >
          </view>
          <p v-if="error" class="error">{{ error }}</p>
          <view class="actions">
            <Btn
              class="danger"
              v-if="modal === 'edit'"
              @click="open('remove', { id: car.id, plate: car.plate, version: car.version })"
              >移除车辆</Btn
            >
            <Btn v-if="!first" class="secondary" @click="close" :disabled="busy">返回</Btn>
            <Btn type="submit" class="primary" :disabled="busy">{{
              busy
                ? '提交中…'
                : modal === 'edit'
                  ? '保存修改'
                  : modal === 'dispatch'
                    ? '确认派车'
                    : modal === 'inspect'
                      ? '确认验收'
                      : opNames[modal]
            }}</Btn>
          </view>
        </FormBox>
      </view>
    </view>
    <view v-if="photo" class="overlay preview" @click="photo = ''"
      ><Pic :src="photo" alt="还车照片" /><X
    /></view>
    <view v-if="msg" class="toast" role="status">{{ msg }}</view>
  </view>
</template>
