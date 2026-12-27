'use strict'
const $ = id => document.getElementById(id)
const paths = {
  camera:'M3 6h12v12H3z M15 10l6-3v10l-6-3',
  lens:'M3 8V4h5m8 0h5v4m0 8v4h-5M8 20H3v-4 M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0',
  branch:'M6 7v10m2-5h4q6 0 6-5 M4 5a2 2 0 1 1 4 0 2 2 0 1 1-4 0 M16 5a2 2 0 1 1 4 0 2 2 0 1 1-4 0 M4 19a2 2 0 1 1 4 0 2 2 0 1 1-4 0',
  wave:'M2 12h4l3-9 5 18 3-9h5',
  plan:'M3 3h5v5H3z M16 16h5v5h-5z M8 5h9a3.5 3.5 0 0 1 0 7H7a3 3 0 0 0 0 6h9',
  review:'M8 5H4v16h16V5h-4M8 3h8v4H8z M8 14l3 3 5-6'
}
function icon(node, key, size) {
  node.innerHTML = `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[key]}"/></svg>`
}
document.querySelectorAll('i').forEach(i => icon(i, i.dataset.icon, i.dataset.icon==='lens'?36:21))
function add(parent, tag, text='', className='') {
  const node = document.createElement(tag)
  node.textContent = text
  node.className = className
  parent.append(node)
  return node
}
function placeholder(parent, key, title, hint) {
  const node = add(parent,'div','','empty')
  icon(add(node,'i'),key,32)
  add(node,'strong',title)
  add(node,'span',hint)
}
function put(id, value) { $(id).textContent = value ?? '—' }
const sec = n => Number.isFinite(n) ? n.toFixed(1)+' s' : '—'
const pct = n => Number.isFinite(n) ? Math.round(n*100)+'%' : '—'
const labels = {
  brake:'保持位置', reacquire:'重新确认', hold_course:'持续跟随', approach_target:'接近目标', scan_yaw:'转向搜索',
  accept:'通过', redo:'重做', modify_stage:'修改阶段', modify_plan:'修改计划', abort:'终止',
  plan:'规划', review:'审核', summary:'总结', stage_start:'开始阶段', stage_end:'结束阶段',
  qwen_request:'发起请求', qwen_result:'模型回复', qwen_usage:'模型用量', decision:'决策', task_aborted:'任务终止', task_completed:'任务结束'
}
const label = k => labels[k] ?? k
const mode = location.pathname.slice(1)
let packet = {}, preview = {}, view = 'detection', token = '', runId
function layout(dual) {
  document.body.classList.toggle('dual',dual)
  document.querySelectorAll('nav a').forEach(a => a.toggleAttribute('aria-current',a.pathname===(dual?'/dual':'/small')))
  put('chapter',dual?'4.3　双循环  /  任务编排':'4.2　小循环  /  视觉决策')
  put('historyTitle',dual?'执行与审核记录':'决策记录')
  document.title = (dual?'4.3 双循环':'4.2 小循环')+' · OHUAV'
  $('events').dataset.empty = dual?'任务开始后，在这里回看阶段切换与审核结果':'等待第一步决策'
}
function renderCamera() {
  const detection = preview.detection
  const image = view==='detection' ? detection?.image || preview.rgb : preview[view]
  $('photo').hidden = !image
  $('waiting').hidden = !!image
  put('waitText', view==='depth'?'等待深度图':view==='rgb'?'等待相机原图':'等待相机画面')
  if (image) $('photo').src = 'data:image/png;base64,'+image
  else $('photo').removeAttribute('src')
  const svg = $('boxes')
  svg.replaceChildren()
  const boxes = detection?.detections || []
  const best = boxes.filter(d=>d.accepted!==false).sort((a,b)=>b.score-a.score)[0]
  put('target',best?.label ?? (detection?'未检出':null))
  put('score',pct(best?.score))
  if (!image || view!=='detection' || !detection?.width || !detection.height) return
  svg.setAttribute('viewBox',`0 0 ${detection.width} ${detection.height}`)
  function shape(name, attrs) {
    const elem = document.createElementNS(svg.namespaceURI,name)
    for (const [key,value] of Object.entries(attrs)) elem.setAttribute(key,value)
    svg.append(elem)
    return elem
  }
  for (const d of boxes) {
    if (!Array.isArray(d.box_xyxy)) continue
    const [x,y,right,bottom] = d.box_xyxy
    const color = d.accepted===false?'#ffb454':'#49ffcb'
    const font = detection.width/38
    shape('rect',{x,y,width:right-x,height:bottom-y,stroke:color,'stroke-width':font/7,fill:color,'fill-opacity':.14})
    shape('text',{x,y:Math.max(font,y-5),fill:color,stroke:'#152637','stroke-width':font/5,'paint-order':'stroke','font-size':font})
      .textContent = [d.label,pct(d.score),d.rejection_reason].filter(Boolean).join(' ')
  }
}
function select(next) {
  view = next
  document.querySelectorAll('[data-view]').forEach(b => b.setAttribute('aria-pressed',b.dataset.view===view))
  renderCamera()
}
document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>select(b.dataset.view))
function renderStep(r) {
  const j = r.judgment?.source==='jev' ? r.judgment : {}
  put('jev',r.jev_pending?'Jev · 推理中':'Jev')
  put('suggest',label(j.maneuver))
  put('execute',j.source==='jev' && !j.stale ? label(j.effective_maneuver) : null)
  put('latency',sec(j.latency_s))
  $('choices').replaceChildren()
  const group = j.choice_groups?.find(g=>g.key==='maneuver')
  const options = group?.options || Object.keys(j.probabilities || {}).map(key=>({key}))
  if (r.judgment?.source==='error') {
    placeholder($('choices'),'branch','决策出错',r.judgment.error_message || r.judgment.error_type)
    return
  }
  if (!options.length) placeholder($('choices'),'branch','等待 Jev 决策','收到回答后显示各动作的概率')
  for (const option of options) {
    const row = add($('choices'),'div','','choice')
    const prob = option.probability ?? j.probabilities?.[option.key]
    row.title = option.description || option.key
    add(row,'span',pct(prob))
    add(row,option.key===j.maneuver?'strong':'div',label(option.key))
    if (Number.isFinite(prob)) add(row,'meter').value = prob
  }
}
function renderPlan(s,r,l) {
  const stages = s.plan?.stages || []
  const events = [...(packet.events || [])].reverse()
  const review = events.find(e=>e.event==='qwen_result' && e.purpose==='review')
  const decision = s.last_decision?.action ? s.last_decision : review?.result || {}
  $('stages').replaceChildren()
  if (!stages.length) placeholder($('stages'),'plan','等待 DeepSeek 规划','计划生成后，逐阶段跟踪进度')
  for (const [index, stage] of stages.entries()) {
    const done = s.accepted?.some(a=>a.stage?.id===stage.id)
    const active = index===s.current_index && !s.finalized
    const step = add($('stages'),'div','',active?'step current':'step')
    step.dataset.number = index+1
    add(step,'strong',stage.id+' · '+(done?'已通过':active?'当前阶段':s.finalized?'未通过':'待执行'))
    add(step,'p',stage.goal)
  }
  put('revision',s.revision?'计划 v'+s.revision:'DeepSeek')
  put('activity',s.qwen_activity?'DeepSeek · '+label(s.qwen_activity):'DeepSeek')
  put('action',label(decision.action) || '等待阶段报告')
  put('assessment',decision.assessment || decision.summary || '阶段结束后，在这里查看审核理由和下一步。')
  put('budget',l.qwen_budget!=null ? (l.qwen_execution_calls??'—')+' / '+l.qwen_budget:null)
  put('remaining',sec(l.remaining_timeout_s))
  put('attempt',r.tag?.attempt ?? events.find(e=>e.attempt)?.attempt)
}
function usageDetail(event) {
  const {prompt_tokens: input, completion_tokens: output, total_tokens: total} = event.usage || {}
  const tokens = [['输入', input], ['输出', output], ['合计', total]]
    .filter(([, count]) => Number.isFinite(count))
    .map(([name, count]) => name + ' ' + count)
  const parts = [label(event.purpose), tokens.length ? tokens.join(' / ') + ' Token' : '未返回 Token 用量']
  if (Number.isFinite(event.http_elapsed_s)) parts.push('请求耗时 ' + event.http_elapsed_s.toFixed(3) + ' s')
  return parts.filter(Boolean).join(' · ')
}
function render(data) {
  const dual = (mode || data.loop)==='dual'
  layout(dual)
  packet = mode && data.loop && mode!==data.loop ? {} : data
  const s = packet.state || {}, r = s.runtime || {}, l = s.ledger || {}
  const ended = packet.exit_code!=null || s.finalized || packet.terminal || packet.summary
  const stale = packet.now-s.updated_monotonic > 8
  const live = packet.run && !ended && !stale
  $('status').classList.toggle('live',!!live)
  put('status',!packet.run?'等待任务':ended?(packet.exit_code || packet.terminal?.outcome==='failed'?'任务停止':'任务结束'):stale?'更新延迟':'运行中')
  renderStep(r)
  if (dual) renderPlan(s,r,l)
  put('clock','已用时间　'+sec(l.elapsed_s))
  $('events').replaceChildren()
  for (const e of [...(packet.events || [])].reverse()) {
    const row = add($('events'),'div','','event')
    add(row,'time',sec(e.elapsed_s))
    add(row,'strong',label(e.event))
    if (e.event === 'qwen_usage') {
      add(row, 'span', usageDetail(e))
      continue
    }
    const detail = e.maneuver ? [label(e.maneuver),'→',label(e.effective_maneuver),e.reason]
      : [e.stage_id,label(e.purpose),e.result?.action ? label(e.result.action)+' ('+e.result.action+')' : '',e.result?.assessment,e.status,e.reason]
    add(row,'span',detail.filter(Boolean).join(' '))
  }
  if (runId!==packet.run_id) {
    runId = packet.run_id
    preview = {}
    token = ''
    renderCamera()
  }
}
$('inspect').onclick = () => {
  document.querySelector('pre').textContent = packet.run ? JSON.stringify(packet,null,2) : '暂无任务数据'
  document.querySelector('dialog').showModal()
}
async function update() {
  try {
    const state = await fetch('/api/state')
    if (!state.ok) throw Error()
    render(await state.json())
    if (!runId) return
    const response = await fetch('/api/preview',{headers:token?{'If-None-Match':token}:{}})
    if (response.status===304) return
    const data = await response.json()
    if (data.run_id===runId) {
      token = response.headers.get('etag')
      preview = data.preview || {}
      renderCamera()
    }
  } catch {
    $('status').classList.remove('live')
    put('status','连接中断')
  } finally {
    setTimeout(update,900)
  }
}
render({})
select(view)
update()
