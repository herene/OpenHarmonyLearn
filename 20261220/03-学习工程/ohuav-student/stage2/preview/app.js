const $ = id => document.getElementById(id);
let current, previous, paused=matchMedia('(prefers-reduced-motion: reduce)').matches;
// Positions describe individual ports only. Every path comes from a saved declaration.
const layout = {
  control: [12,14,512, {goal_in:82,command_in:124,status_out:166,odom_out:256,cloud_in:300,goal_out:450,pos_cmd_in:492}],
  mission: [426,14,207, {goal_out:77,command_out:115,status_in:153,odom_in:191}],
  lidar: [426,232,119, {odom_in:289,cloud_out:325}],
  planner: [426,362,164, {odom_in:412,cloud_in:442,goal_in:472,pos_cmd_out:502}]
};
const width=262;
const point=(role,port)=>[role==='control'?274:426,layout[role][3][port]];
function card(n){
  const [x,y,h,ports]=layout[n.id];
  const left=n.id==='control';
  const rows=Object.entries(ports).map(([port,py])=>{
    const [label,type]=n.ports[port], out=port.endsWith('_out');
    return `<g class="port" data-port="${n.id}.${port}" role="button" tabindex="0">
      <title>${n.id}.${port} · ${type}</title>
      <rect x="${x+2}" y="${py-14}" width="258" height="28" rx="6"/>
      <text x="${x+(left?17:245)}" y="${py+5}" text-anchor="${left?'start':'end'}">${label}</text>
      <text class="code" x="${x+(left?244:18)}" y="${py+5}" text-anchor="${left?'end':'start'}">${port}</text>
      <circle cx="${left?274:426}" cy="${py}" r="5.6" stroke="#165bcd" stroke-width="2" fill="${out?'#165bcd':'white'}"/>
    </g>`;
  }).join('');
  return `<rect x="${x}" y="${y}" width="${width}" height="${h}" rx="12" fill="white" stroke="#a6bddd" stroke-width="1.5"/>
    <g role="button" tabindex="0" class="head" data-node="${n.id}">
      <title>${n.name}</title><rect x="${x+5}" y="${y+5}" width="252" height="34" rx="7" fill="#eaf2ff"/>
      <text x="${x+16}" y="${y+28}" font-size="18" font-weight="700">${n.label}</text>
      <text x="${x+246}" y="${y+28}" text-anchor="end" class="code">${n.id}</text>
    </g>${rows}`;
}
function wire(e,i){
  const [x,y]=point(e.source,e.output), [u,v]=point(e.target,e.port);
  const start=x===274?1:-1, end=u===274?1:-1;
  const span=x===u?Math.min(146,50+Math.abs(y-v)*.36):72;
  const d=`M${x+start*6},${y} C${x+start*span},${y} ${u+end*span},${v} ${u+end*9},${v}`;
  return `<g class="wire" data-wire="${i}" tabindex="0" role="button"><title>第 ${e.line} 行 · ${e.source}.${e.output} → ${e.target}.${e.port}</title>
    <path d="${d}" stroke="transparent" stroke-width="14"/>
    <path d="${d}" stroke="white" stroke-width="5"/>
    <path class="stroke" d="${d}" stroke-width="2.5" marker-end="url(#arrow)"/>
    <circle class="packet" r="4"><animateMotion path="${d}" dur="2.1s" repeatCount="indefinite" begin="-${i*.27}s"/></circle></g>`;
}
function render(data) {
  current=data;
  $('count').textContent='已声明 '+data.links.length+' 条连接';
  $('draft').innerHTML=`<svg class="graph" viewBox="0 0 700 540">
    <defs><marker id="arrow" viewBox="0 0 10 10" markerWidth="4" markerHeight="4" orient="auto" refX="9" refY="5"><path fill="#165bcd" d="M0 0L10 5L0 10Z"/></marker></defs>
    ${data.links.map(wire).join('')}${data.nodes.map(card).join('')}</svg>`;
  $('details').innerHTML=`<div class="bar sub"><h2>节点接口</h2><span>点击节点名查看内部处理过程</span></div>
    <table><thead><tr><th>节点</th><th>端口</th><th>方向</th><th>内容</th><th>消息类型</th><th>发布话题</th></tr></thead><tbody>
    ${data.nodes.map(n=>Object.entries(n.ports).map(([p,[label,type,topic]])=>`<tr data-port="${n.id}.${p}" tabindex="0">
      <td>${n.label}</td><td><code>${n.id}.${p}</code></td><td>${topic?'输出':'输入'}</td><td>${label}</td><td><code>${type}</code></td><td><code>${topic||'由接线指定'}</code></td></tr>`).join('')).join('')}</tbody></table>`;
  motion();
}
function motion(){
  const svg=document.querySelector('.graph');
  if(svg)paused?svg.pauseAnimations():svg.unpauseAnimations();
  document.body.classList.toggle('paused',paused);
  $('motion').textContent=paused?'播放动效':'暂停动效';
}
function plannerFlow(){
  const block = (x,y,w,name,desc,style='') => `<g transform="translate(${x} ${y})" class="${style}">
    <rect width="${w}" height="68" rx="10"/>
    <text x="${w/2}" y="27">${name}</text>
    <text class="desc" x="${w/2}" y="51">${desc}</text></g>`;
  const arrow = (d,optional=false) => `<path class="route ${optional?'optional':''}" d="${d}"/>`;
  return `<svg class="flow" viewBox="0 0 650 410" role="img" aria-label="SUPER 典型规划流程，按需生成备用轨迹">
    <defs><marker id="end" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path fill="#386197" d="M0 0L10 5L0 10Z"/></marker></defs>
    ${block(5,5,294,'ROG-Map · 建图','配准点云与里程计更新地图','input')}
    ${block(351,5,294,'FSM · 规划状态机','接收目标并安排重规划','input')}
    ${arrow('M80 73V146')}${arrow('M498 73V108H130V146')}
    ${block(5,148,186,'引导路径','按需用 A* 搜索')}
    ${arrow('M191 182H230')}
    ${block(232,148,186,'走廊生成','约束可飞行空间')}
    ${arrow('M418 182H457')}
    ${block(459,148,186,'主轨迹优化','位置与偏航')}
    ${arrow('M495 216V261H273V334')}
    ${arrow('M603 216V292',true)}
    ${block(409,294,236,'备用轨迹 · 按需生成','结合主轨迹确定执行轨迹','optional')}
    ${arrow('M409 328H365V370H301',true)}
    ${block(5,336,294,'轨迹采样','向控制桥发送位置指令','input')}
  </svg>`;
}

function inspect(role,port){
  const n=current?.nodes.find(v=>v.id===role);
  if(!n)return;
  const detail={mission:'接收任务请求与航点，根据状态和位置推进任务。',control:'处理飞控状态与目标，将规划指令转换成飞控设定值。',lidar:'按雷达采集时刻插值位姿，把点云变换到统一坐标系。'};
  $('modal').querySelector('h2').textContent=n.label+' · '+role;
  $('modal').dataset.key=role;
  if(port){
    const [label,type,topic]=n.ports[port];
    $('modules').innerHTML=`<code>${role}.${port}</code><h3>${label} · ${topic?'发布':'订阅'}</h3>
       <p>消息类型　<code>${type}</code></p><p>${topic?'发布话题　<code>'+topic+'</code>':'接收话题由你连接的输出端口决定。'}</p>`;
  }else{
    $('modules').innerHTML='<code>'+n.name+'</code><h3>节点内部的处理过程</h3>'+(role==='planner'?plannerFlow():detail[role]);
  }
  $('modal').showModal();
}
function highlight(el){
  const port=el?.dataset.port;
  document.querySelectorAll('.wire').forEach((g,i)=>{
    const l=current.links[i];
    const active=g===el || (port && [l.source+'.'+l.output,l.target+'.'+l.port].includes(port));
    g.classList.toggle('active',!!active);
    g.classList.toggle('dim',!!(el && !active));
  });
}
$('close').onclick=()=>$('modal').close();
$('inside').onclick=()=>inspect('planner');
$('motion').onclick=()=>{paused=!paused;motion()};
document.addEventListener('pointerover',e=>highlight(e.target.closest('.wire,[data-port]')));
document.addEventListener('click',e=>{
  const el=e.target.closest('[data-node],.port,.wire');
  if(!el)return;
  if(el.dataset.node)inspect(el.dataset.node);
  else if(el.dataset.port)inspect(...el.dataset.port.split('.'));
  else {
    const l=current.links[el.dataset.wire];
    $('modal').dataset.key='wire';
    $('modal').querySelector('h2').textContent='manage.py · 第 '+l.line+' 行';
    $('modules').textContent=l.source+'.'+l.output+' → '+l.target+'.'+l.port;
    $('modal').showModal();
  }
});
document.addEventListener('keydown',e=>{
  if(e.target.matches('.head,.port,.wire') && ['Enter',' '].includes(e.key)){
    e.preventDefault();e.target.dispatchEvent(new MouseEvent('click',{bubbles:true}));
  }
});
const views = document.querySelectorAll('.switch button');
for (const button of views) {
  button.onclick = () => {
    $('panes').dataset.view = button.getAttribute('aria-controls');
    views.forEach(item => item.setAttribute('aria-pressed', String(item===button)));
    highlight();
  };
}

let busy=false;
async function refresh() {
  if(busy)return;
  busy=true;
  try{
    const response=await fetch('api/graph',{cache:'no-store'});
    if(!response.ok)throw Error();
    const data=await response.json();
    const raw=JSON.stringify(data);
    if(raw!==previous) {
      if(data.nodes && data.links)render(data);
      $('notice').textContent=data.error||'';
      $('notice').hidden=!data.error;
      previous=raw;
    }
    const syncText=data.error?'manage.py 待检查':'manage.py · 自动同步';
    if ($('sync').textContent!==syncText) $('sync').textContent=syncText;
    $('sync').classList.toggle('warn',Boolean(data.error));
  }catch{
    $('sync').textContent='同步中断 · 检查预览服务';
    $('sync').classList.add('warn');
  }finally{busy=false}
}
$('refresh').onclick=refresh;
motion();
refresh();
setInterval(refresh,850);
