
const scenes = {
  env:{
    name:"🗺️ 1 · 认识三层环境",
    steps:[
      {title:"① 先看 Windows 笔记本",text:"这是你手上这台电脑。它其实不算真正的“实验机”，只干两件事：用命令远程操控、用远程桌面看画面。就像你坐在控制室里按按钮。",tip:"记住：笔记本本身不编译、不跑虚拟机，它只是遥控器和显示器。",focus:["win"]},
      {title:"② 真正的机房：Linux 宿主机",text:"这是一台远程的 Linux 电脑，才是全天真正干活的主力。编译系统、搭建网络、运行两台虚拟机、装应用，全都发生在它里面。你要 SSH 登录进去，进到 ~/eduoh 目录工作。",tip:"SSH = 一条加密的“远程控制线”，让你在自己的笔记本上操作远处那台机器。",focus:["host"]},
      {title:"③ 机房里“变”出的两台电脑",text:"OpenHarmony 虚拟机不是两台真机器，而是宿主机用 QEMU 软件“变”出来的两台虚拟电脑。它们各自跑着 OH 系统，传花 App 就装在它们里面。每层有独立的 IP：.11 和 .12。",tip:"QEMU = 能在电脑里“模拟出另一台电脑”的软件，虚拟机就是它造出来的。",focus:["vm"]},
      {title:"④ 三层的关系，连起来看",text:"关系就一句话：你的笔记本 ——（SSH 远程）—— 宿主机 ——（虚拟出来）—— 两台 OH 虚拟机。你隔着一层在操控它们，所以才容易绕晕。后面几幕专门讲中间那层网络怎么搭。",tip:"先分清“谁在哪一层”，后面看数据流就不乱了。",focus:["win","host","vm"]}
    ]
  },
  net:{
    name:"🔌 2 · 网桥是怎么搭起来的",
    steps:[
      {title:"① 一开始：两个密封的小房间",text:"想象两个完全隔开的小房间（Network Namespace），每个房间里只有自己的“回环口 lo”。它们互相看不见、也联系不上，就像两间隔音房。",tip:"Namespace = 隔离出来的独立小环境，网络上是互不相干的。",focus:["roomA","roomB"]},
      {title:"② 先用一根网线直连",text:"拖一根网线（veth）一头插 A、一头插 B，两边就能说话了。veth 是一对“连体网线”：从这头进，必从那头出。但缺点很明显——只能连两台，加第三台就没辙了。",tip:"veth = 一对虚拟网线，永远成对出现。",focus:["veth"]},
      {title:"③ 换成“插线板”：网桥登场",text:"网桥就像家里用的多孔插线板（专业叫交换机）。谁想联网，就把自己的网线插到它上面，它负责把数据准确转到目标设备。这样想插几台插几台，解决了直连的局限。",tip:"这是全场最重要的比喻：网桥 = 插线板/交换机，专门把多台设备连到一起。",focus:["bridge","link"]},
      {title:"④ 换成真虚拟机，网线口叫 TAP",text:"真正实验时，把“小房间”换成两台 OH 虚拟机，插在网桥上的网线口叫 TAP。虚拟机觉得自己有一张真网卡（eth0），其实这张网卡的“另一头”就插在网桥上——它并不知道自己活在电脑里。",tip:"TAP = 虚拟机插到网桥上的那根“网线口”。",focus:["vm","tap"]},
      {title:"⑤ 发门牌号的保安：dnsmasq",text:"光插上还不够，得有地址才能送快递。dnsmasq 像门口的保安，谁插上来就给它发一个固定门牌号：A 是 10.77.0.11，B 是 10.77.0.12。这样大家才知道数据该往哪儿送。",tip:" dhcp = 自动发 IP 地址的服务；这里把 IP 和设备的 MAC 地址绑死，保证每次都是同一个号。",focus:["dhcp"]},
      {title:"⑥ 搭好了！",text:"现在两台虚拟机各有门牌号、又都插在同一个网桥上，就像插在同一个插线板上的两台电脑——可以互相通信了。下一幕看一个数据包具体怎么“走过去”。",tip:"一句话总结：网桥把设备连起来，dnsmasq 给设备发地址。",focus:["vm","bridge","dhcp"]}
    ]
  },
  ping:{
    name:"📦 3 · 一个数据包的旅行",
    steps:[
      {title:"① 出发前：先查通讯录",text:"A 想给 B 发消息，得先知道 B 的具体地址。它翻自己的“通讯录”（ARP 表），查出 B 的 IP 对应的物理地址（MAC）。就像寄快递前先查收件人的详细地址。",tip:"ARP = 用 IP 查 MAC 的“通讯录”；MAC 是设备网卡的出厂编号。",focus:["a","arp"]},
      {title:"② 数据包从 A 出发，钻进网线",text:"数据打包好，从 A 的 eth0 网卡送出，钻进 TAP-A 这根“网线”，朝着网桥前进（红色小球就是它在移动）。",tip:"eth0 = 虚拟机里的网卡；TAP 是它连到外界的那根线。",focus:["a","tap","flowout"]},
      {title:"③ 网桥查登记表，决定往哪送",text:"数据包到了网桥。网桥翻自己的“登记表”（FDB），看这个收件人 MAC 在哪根线上，于是决定：从 TAP-B 那个口送出去。网桥只认 MAC，不关心 IP。",tip:"网桥干的活就叫“二层转发”——照着 MAC 地址表，把数据从正确的口丢出去。",focus:["bridge","fdb","flowout"]},
      {title:"④ 到达 B！",text:"数据从 TAP-B 出来，被 B 的网卡收到——B 收到啦！这时候 B 屏幕上就看到了 A 发来的 ping 回显。一个数据包从 A 到 B 的单向旅程走完了。",tip:"看动画里小红球从 A 一路滚到 B，这就是数据真实走的路。",focus:["b","flowout"]},
      {title:"⑤ 别忘了回程：双向都通才算通",text:"B 还要回一个包给 A（绿色小球），一去一回都成功，才叫真正“网络互通”。所以实验里要求你在两台设备上互相 ping 对方——只测一边不算数。",tip:"只看到 DHCP 分了 IP 不代表能通信；双向 ping 通才是硬证据。",focus:["flowback","a","b"]}
    ]
  },
  remote:{
    name:"🖥️ 4 · 你怎么看和操控",
    steps:[
      {title:"① 先开一条 SSH 加密管道",text:"你在笔记本上敲 ssh 命令，等于开了一条加密管道，把远程宿主机的命令行“搬”到自己面前。之后你敲的每一条命令，其实都在远处那台 Linux 上执行。",tip:"这条管道要一直开着，后面的画面转发都依赖它。",focus:["win","host","ssh"]},
      {title:"② 把虚拟机的画面“搬”到本地",text:"两台虚拟机的画面在宿主机的 5901、5902 端口上。SSH 管道把这俩端口转发到你笔记本本地，于是你本机的 127.0.0.1:5901 就“等于”了远方的虚拟机画面。",tip:"端口转发 = 把远端的门牌，映射成你本地的门牌。",focus:["ssh","vnc","vm"]},
      {title:"③ 用 Royal TS 看两块屏幕",text:"Royal TS 是个远程桌面工具，连上 5901/5902 就能同时看到两台虚拟机的桌面。就像隔着玻璃看机房里的两块屏幕，你可以在里面点按钮、解锁、开计算器。",tip:"它内置 VNC 功能，不用额外装插件。",focus:["royal","vm"]},
      {title:"④ 装应用走的是另一条道：HDC",text:"看画面用 VNC，装应用则用 HDC 工具，它走的是 IP:55555 这个“后门”，能把 HAP 安装包直接塞进虚拟机并启动 App。所以它跟画面那套完全不是一回事。",tip:"HDC = 华为设备连接工具，专门给 OH 设备装应用、传文件、看日志。",focus:["hdc","host","vm"]},
      {title:"⑤ 三个端口千万别搞混",text:"最后记牢三个互不相关的端口：590x 是看画面的 VNC，55555 是装应用的 HDC，700x 是看启动日志的串口。它们各管各的，串台了就会连不上。",tip:"这就是课件里最容易踩的坑之一：把 VNC 端口当 HDC 端口用。",focus:["ports","host"]}
    ]
  },
  flower:{
    name:"🌸 5 · 击鼓传花的数据流",
    steps:[
      {title:"① 先认识“裁判”：传花服务",text:"宿主机上跑着一个 Python 服务，它像裁判，手里拿一本账本，记着四样东西：有哪些设备、现在花在谁手上、传到第几轮、这是哪一局。所有设备都听它的。",tip:"状态只存在这个服务里——所以服务一重启，就是新的一局。",focus:["server"]},
      {title:"② 设备不停问：花在谁手上？",text:"每台客户端定时（约每秒）问裁判一句：“现在花在谁手上？”（GET /state）。裁判回一张小纸条，上面写着持花人、轮次、局号。设备拿到纸条才知道自己该干嘛。",tip:"这叫“轮询”——隔一小会儿就去问一次，刷新状态。",focus:["get","ca","cb","server"]},
      {title:"③ 按纸条决定显示什么",text:"设备看纸条：如果“持花人”是我，就显示🌸并允许点击；否则显示“等待接收”，按钮变灰。所以两台设备装的是同一个 App，界面却不一样——因为各自收到的“我”不同。",tip:"“我”= 请求来源的 IP。裁判靠 IP 认出你是谁。",focus:["flowerA","waitB"]},
      {title:"④ 你一点，就通知裁判",text:"你点“传花”，设备就发一个 POST /pass 给裁判，附带“局号”和“轮次”。带上这两个数是防止你手滑连点两次——裁判发现轮次过期就会拒绝旧请求。",tip:"请求里带 session + round，就是课件反复强调的“防重复点击”。",focus:["post","ca"]},
      {title:"⑤ 裁判改账本，轮到下一台",text:"裁判核对：确实是你、轮次也对，于是把花记到下一台名下，轮次加 1。等设备下次再来问，就看到新结果——轮到 B 持花，A 变回等待。花朵就这样一台台传下去。",tip:"传到名单最后一台会自动回到第一台，形成循环。",focus:["server","cb","next"]},
      {title:"⑥ 注意：它跟软总线不是一回事",text:"重点来了：击鼓传花走的是普通 HTTP 请求，靠 IP 认设备；而之前那个“分布式计算器”走的是系统原生的分布式软总线、要配对信任。两条完全不同的技术路线，别混为一谈。",tip:"这也是课件第 46 页和第 68 页的对比点。",focus:["note","server","ca","cb"]}
    ]
  }
};

let current="env", idx=0, timers={};
const tabs=document.getElementById("tabs");
Object.keys(scenes).forEach(k=>{
  const b=document.createElement("button");
  b.className="tab";b.textContent=scenes[k].name;b.dataset.k=k;
  b.onclick=()=>switchScene(k);tabs.appendChild(b);
});

function switchScene(k){
  current=k;idx=0;stopAuto();
  document.querySelectorAll(".scene").forEach(s=>s.classList.remove("on"));
  document.getElementById("scene-"+k).classList.add("on");
  document.querySelectorAll(".tab").forEach(t=>t.classList.toggle("on",t.dataset.k===k));
  render();
}
function render(){
  const s=scenes[current], step=s.steps[idx], sec=document.getElementById("scene-"+current);
  const f=step.focus||[];
  // 统一处理：可见性 + 高亮，避免淡入与变暗互相覆盖
  const all=new Set();
  sec.querySelectorAll("[data-node]").forEach(n=>all.add(n));
  sec.querySelectorAll("[data-from]").forEach(n=>all.add(n));
  all.forEach(n=>{
    const from = n.hasAttribute("data-from") ? +n.dataset.from : 0;
    const visible = idx>=from;
    const node = n.dataset.node || "";
    const isFlow = ["flowout","flowback","post"].includes(node);
    const focused = f.includes(node);
    let op;
    if(isFlow) op = (visible && focused) ? 1 : 0;
    else if(!visible) op = 0;
    else if(node && f.length>0 && !focused) op = 0.28;
    else op = 1;
    n.style.opacity = op;
    if(node) n.classList.toggle("active", visible && focused);
  });
  // 粒子
  sec.querySelectorAll(".packet").forEach(p=>{
    p.style.display = (+p.dataset.step===idx) ? "" : "none";
  });
  // 文字
  document.getElementById(current+"-no").textContent=`第 ${idx+1} / ${s.steps.length} 步`;
  document.getElementById(current+"-title").textContent=step.title;
  document.getElementById(current+"-text").textContent=step.text;
  document.getElementById(current+"-tip").textContent="💡 "+step.tip;
  // 圆点
  const dots=document.getElementById(current+"-dots");
  dots.innerHTML="";
  s.steps.forEach((_,i)=>{
    const d=document.createElement("div");d.className="dot"+(i===idx?" on":"");dots.appendChild(d);
  });
  // 按钮
  document.getElementById(current+"-prev").disabled=idx===0;
  const nb=document.getElementById(current+"-next");
  nb.textContent=idx===s.steps.length-1?"↻ 重播":"下一步 →";
}
Object.keys(scenes).forEach(k=>{
  document.getElementById(k+"-prev").onclick=()=>{if(idx>0){idx--;render();}};
  document.getElementById(k+"-next").onclick=()=>{
    if(idx<scenes[k].steps.length-1) idx++; else idx=0; render();
  };
  document.getElementById(k+"-auto").onclick=()=>toggleAuto(k);
});
function stopAuto(){Object.keys(timers).forEach(k=>{clearInterval(timers[k]);delete timers[k];});
  Object.keys(scenes).forEach(k=>document.getElementById(k+"-auto").textContent="▶ 自动播放");}
function toggleAuto(k){
  if(timers[k]){stopAuto();return;}
  stopAuto();
  document.getElementById(k+"-auto").textContent="⏸ 暂停";
  timers[k]=setInterval(()=>{
    if(current!==k){stopAuto();return;}
    idx = idx<scenes[k].steps.length-1 ? idx+1 : 0; render();
  },2600);
}
switchScene("env");
