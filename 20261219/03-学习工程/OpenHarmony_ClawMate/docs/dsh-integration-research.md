# DSH 0.3.0-rc.4 外部接入调研（OpenHarmony ArkTS App · 局域网）

> 调研日期：2026-12-19（Asia/Shanghai）  
> 目的：回答任务二“OH App 如何在局域网内直接调用电脑上的 DSH，发送一条任务并拿到最终结果及错误”。  
> 范围：只读调研当前安装的 DeepSeek Harness；**未修改任何 DSH profile / 配置 / 插件，未安装任何东西，未启动替换服务器，未发送真实对话任务，未读取或输出任何 token / key / cookie 的具体值**（只描述机制与推导规则）。  
> 唯一写入文件：本报告。  
> 重要：本报告的证据分为四类，正文用标签标出：**[实测]** 本次只读观察到的运行事实；**[文档]** 安装版自带的文档/README；**[源码]** 安装版源码（含打包进 ASAR 的源码/生成文件）的静态阅读结论，不等同于运行验证；**[未验证]** 需等电脑与开发板在同一 WiFi 后实测，或需真实执行一次任务才能确认。

## 0. 结论摘要（先看这里）

1. **当前 Desktop 实例不能直接提供非回环监听。** 它的 Host 子进程由 Desktop 主进程以固定参数 `--no-open --host 127.0.0.1 --port 0` 启动 **[源码] `dsh-desktop-host/lib/index.js:730-736`**，监听端口是每次启动的临时端口（本次实测为 9366），主进程还校验 Host URL 必须是 `127.0.0.1` **[源码] `app.asar/lib/main.js:17803-17810`**。因此 App 不能用 `127.0.0.1:9366`，也没有可用的 Desktop“改 host”开关。  
2. **可行的局域网入口是另起一个 `dsh web` / `--profile web` Host**：`dsh web --host <电脑局域网IP> --port <端口> --no-open`。`--host` 必须是一个具体本机 IPv4/IPv6 地址，`0.0.0.0` / `::` 会被拒绝 **[源码] `dsh-web-app/src/startup.ts:59-122`；[文档] `docs/subsystems/web-server.md:67-114`**。默认回环 + 3080；非回环且没配 TLS 时是明文 HTTP 并警告。  
3. **认证是“进程 launch token → API Cookie”**：`GET /connect?token=<launch-token>&interactions=none`（不要自动跟随 302）→ `302 Location: ./api/remote.mux` + `Set-Cookie: dsh-auth-<sha256(authority)>=v2....; HttpOnly; SameSite=Strict; Max-Age≈30天[; Secure]`。之后所有 HTTP 用 `Cookie` 头、WebSocket 用同一个 Cookie。**launch token 是进程级秘密，Host 重启即换；API Cookie 是 owner 级 bearer 凭证**（能控制电脑上的 DSH Agent，等同高风险凭证）。  
4. **最小可跑通路线是“纯 HTTP unary RPC”，不需要 WebSocket / SSE / 插件**：`session/create` → `session/prompt` → 循环 `session/wait`（长轮询，默认 30s）→ 解析 `assistant/message` 的 text block；取消用 `session/cancel`。DSH 的会话事件流走 `/api/remote.mux` WebSocket，不是 SSE；本项目最小闭环不使用 WS 即可。  
5. **没有公开稳定的 REST 契约**。`/api/session/*` 是 Typert 生成的内部 RPC，文档把它定位为 current-state reference；仅 `operator-connect` 升级指南明确承认“非页面 Client”用 `/connect` + 生成的 raw methods **[文档] `docs/upgrade-guide/v0.2.1-alpha.2/operator-connect/guide.md:12-18`**。该路径在当前 0.3.0-rc.4 可用，但升级后字段/方法要重核；不要把它当成长期稳定 REST。  
6. **路线建议**：
   - **主线推荐 A（内置 Web/HTTP RPC，仅 unary，不装插件）**：最快形成可验收闭环，且与任务一（App 内 Self-HDC / `platform/hdc/**`）完全无关。
   - **B（很薄的 DSH Host 插件 + 手机专用认证 HTTP/SSE）可行，作为加固/备选**：Host 插件可以 `inject: ['webServer','sessionController']`，直接 `ctx.sessionController.create/prompt/wait/cancel/follow`（源码确认这些是公开方法，且在 Remote 调用之外 `ctx.invocation` 为 `undefined`、权限过滤 `allows()` 默认放行）；但需要额外开发 + 安装到 profile，且依赖内部服务，必须等实现后实测。  
   - **C（官方 SDK / JSON-RPC / ACP）不适合 App 直接连**：它们是 **stdio** 上的换行 JSON-RPC，不是局域网 HTTP；需要电脑侧再加一个桥进程，且 SDK 无 cancel / 无 per-prompt 结果、协议自述为 pre-release。  
7. **最大的未决项**（详见 §8）：① ArkTS `@ohos.net.http` 是否会自动跟随 `/connect` 的 302、能否拿到 `Set-Cookie`；② `web` profile 是否能用当前机器上已登录的模型凭证实际跑通任务；③ `interactions=none` 下需要审批/提问的任务表现；④ 真实一轮任务的事件形状与“最终回答/失败”判定；⑤ Windows 防火墙 + 同 WiFi 可达性；⑥ 与 Desktop 共用 `$DSH_HOME` 时的会话 writer 冲突。

### 路径图例（后文引用）

| 记号 | 实际位置 |
|---|---|
| `$DSH` | `D:\deepseek\resources\app.asar\dsh\node_modules\@deepseek-ai\dsh`（`DSH_INSTALL_DIR`） |
| `$PKG` | `D:\deepseek\resources\app.asar\dsh\node_modules\@deepseek-ai` |
| `$APP` | `D:\deepseek\resources\app.asar`（Desktop Electron 应用） |
| `$HOME` | `C:\Users\63558\.dsh`（`DSH_HOME`） |
| `$REPO` | `F:\work\OpenHarmony\20261219\OpenHarmony_ClawMate` |

> ASAR 内路径不能直接被普通 `ls`/`cat`/`grep`/Node from PATH 读取；本调研用 Host `read` 工具或 `ELECTRON_RUN_AS_NODE=1` 的 `D:\deepseek\DeepSeek Harness.exe` 读取。`$DSH` 内文件名均相对于 `$DSH`，`$PKG` 内相对于 `$PKG`。

---

## 1. 运行现状、启动与监听

### 1.1 本次实测的运行事实

| 项 | 实测结果 | 证据 |
|---|---|---|
| 运行版本 | `0.3.0-rc.4` | `cordis_inspect(Runtime.getVersion)` = `0.3.0-rc.4` **[实测]**；`$DSH/package.json` 同名同版本 **[实测]** |
| Profile / 安装 | `DSH_PROFILE=desktop`；`DSH_INSTALL_DIR=$DSH`；`DSH_PROFILE_DIR=$HOME\profiles\desktop`；`DSH_HOME=$HOME` | 环境变量 **[实测]** |
| Desktop profile 的 bundle 配置 | `@deepseek-ai/dsh-base`、`@deepseek-ai/dsh-web-app`、`@deepseek-ai/dsh-desktop-host`，另加若干用户第三方插件（dsh-skin-market / dsh-boot-animation / dsh-session-manager / dsh-pet 等） | `$HOME\profiles\desktop\package.json:14-22` **[实测]**；`cordis.patch.yml` 只覆盖 UI/模型偏好，未覆盖 webserver/host/port **[实测]** |
| 监听 | `127.0.0.1:9366` LISTEN；属主 PID 28232，`DeepSeek Harness.exe`（`D:\deepseek\DeepSeek Harness.exe`）；另有若干回环 established 连接 | `Get-NetTCPConnection -LocalPort 9366` / `Get-Process` **[实测]** |
| `DSH_WEB_URL` | `http://127.0.0.1:9366/`，无 query / 无 fragment / 不含 token | 解析环境变量 **[实测]**；与 `[文档] dsh-web-app/README.md:93,125` “DSH_WEB_URL 不含凭证” 一致 |
| 未认证探测 | `HEAD /` → `401 text/html`；`GET /connect`（无 token）→ `401 text/plain`；`POST|GET /api/session/list`（无 Cookie）→ `401` | 本机 `HttpWebRequest`、`AllowAutoRedirect=false` **[实测]** |
| CLI | `D:\deepseek\resources\runtime\cli\bin\dsh.cmd --version` → `0.3.0-rc.4`；`--help` 明确 `dsh web` 等价 `dsh --profile web` | 直接执行 CLI **[实测]**；shim 调 `DeepSeek Harness.exe --expose-internals ... dsh-desktop-host\lib\cli.js`（见 `D:\deepseek\resources\runtime\cli\bin\dsh.cmd`） |
| 当前 WLAN | `10.157.48.182/16`，网关 `10.157.0.1`，接口 WLAN，Windows 网络类别 **Public**（采样值，DHCP 可变） | `Get-NetIPConfiguration` / `Get-NetConnectionProfile` **[实测]**；开发板是否可达需现场测 |

> 未认证的 401 探测只确认了当前监听与认证存在；没有发送 token，也没有触发任何会创建会话/任务的请求。

### 1.2 为什么当前 Desktop 实例不能直接局域网访问

- **Desktop 启动 Host 的参数是硬编码的**：`runProfile({... args: ['--no-open','--host','127.0.0.1','--port','0']})`，随后 ready URL 固定拼 `http://127.0.0.1:${port}/` **[源码] `$PKG/dsh-desktop-host/lib/index.js:709-746, 888`**。  
- **Desktop 主进程还会校验** Host 返回的 URL 必须 `http://127.0.0.1:<port>/`（且无凭证、无路径、无 query/hash），否则拒绝 **[源码] `$APP/lib/main.js:17803-17810`**；Host 子进程 stdout 被 pipe 到主进程 stdout **[源码] `$APP/lib/main.js:17958`**。  
- Desktop profile 由 `dsh` CLI 禁止 boot（`desktop` 名称保留给 Electron 所有）**[文档] `$DSH/README.md:16`**；没有“改 Desktop 监听地址”的官方开关。  
- 在 profile patch 中覆盖 `webserver` 行在理论上能改 config（行配置用 `!!js ctx.webStartup.host ?? '127.0.0.1'`），但这会与 Desktop 主进程的 `127.0.0.1` 校验和自身连接方式冲突，**不是受支持用法，本次未尝试**。  
- Desktop 窗口的认证走 Electron 主进程私有凭据 `dsh-desktop-session`（不暴露给渲染器/外部）**[文档] `$PKG/dsh-host-authentication-desktop/README.md:12,28-34,44`**；同时 web bundle 也挂载了 `host-authentication-token`（见 §2.1）。因此本机 desktop Host 的 `/connect` 存在，但拿 launch token 的路径不友好（§2.2）。  
- **结论**：不要把 Desktop 的 9366 当 App 的接入点；不要端口转发 9366（Host/Origin fence 与 token 获取都会卡住，且把 Desktop 窗口的 owner 入口暴露出去更危险）。**用独立的 `dsh web` Host 监听一个具体 LAN IP。**

### 1.3 `dsh web` / web profile 的命令行配置

启动命令（在 PC 的 PowerShell 里，自行替换 `<LAN-IP>` / 端口；先用当前 WLAN 地址或现场 `ipconfig` 确认）：

```powershell
# 1) 先确认电脑 WLAN 的 IPv4（本次采样为 10.157.48.182，可能变化）
ipconfig | Select-String -Pattern 'IPv4'

# 2) 启动独立 web profile（不要带 --profile desktop；desktop 是保留名）
#    在想要的默认工作目录里启动；会话 cwd 也可由 App 的 session/create 指定
& 'D:\deepseek\resources\runtime\cli\bin\dsh.cmd' web `
  --host 10.157.48.182 `
  --port 3080 `
  --no-open
# 等价：dsh --profile web --host ... --port ... --no-open
# 启动后会打印一行：dsh web: http://10.157.48.182:3080/?token=<launch-token>
# 这行 URL 含凭证，只复制到 App/密码管理器，不要贴到聊天、报告、日志、截图或 Git。
```

> 本次**没有实际执行**上面的 web 启动（会产生 `$HOME\profiles\web` 与运行中的 Host，超出“只读调研”范围）。首次运行会由官方模板自动初始化 `web` profile（`@deepseek-ai/dsh-official-bundles/src/bundles.ts:11-20`：`web: ['@deepseek-ai/dsh-base','@deepseek-ai/dsh-web-app']`），**不包含 Desktop 的第三方插件**。  
> 不要运行 `dsh --profile web --help` 来“确认帮助”除非接受它可能初始化 profile；本次未执行，只读了 `startup.ts` 的选项定义。

#### 选项表（`dsh --profile web` 的 app 参数）

证据：`$PKG/dsh-web-app/src/startup.ts:59-122`（选项 + 校验）、`$DSH/docs/subsystems/web-server.md:67-114`、`$PKG/dsh-web-app/README.md:73-93,228-233`、`$PKG/dsh-client-connection/README.md:49`、`$DSH/docs/user/guide/public-deployments.md:5-37`。

| 选项 | 默认 | 语义 / 注意 |
|---|---|---|
| `--host <host>` | `127.0.0.1`（composed default） | 一个具体本机 IPv4/IPv6 字面量；**通配地址（`0.0.0.0`、`::` 及其映射形式）直接拒绝**。回环（127/8、::1）只本机；非回环字面量监听该接口，除非配 TLS，否则明文 HTTP 并启动警告。 |
| `--port <port>` | `3080` | 0 表示让 OS 选临时端口。**要稳定给 App 用请固定端口**（Desktop 的 9366 不要用）。 |
| `--no-open` | 默认会打开浏览器 | 只禁止自动开浏览器；**不影响打印 `dsh web:` URL**（`printUrl` 默认 true）。 |
| `--trusted-host <authority...>` | 空 | 额外的 `/api` Host/Origin fence 可接受 authority（可重复；`host` 或 `host:port`；不带端口匹配任意端口）。**仅当 App 用主机名/额外 authority 访问时才需要**；用绑定 IP 直连时绑定 IP 本身已被接受。 |
| `--public-url <url>` | 未设置 | 只影响“广告/打印/`DSH_WEB_URL`/启动打开”的 HTTP(S) root（可带挂载前缀）；**不改变监听、不授予信任、不加密**。用 `--public-url` 配代理时还必须同时 `--trusted-host` 代理对外 authority。直连 LAN IP 时**不需要**设置。 |
| `--tls-cert <file>` + `--tls-key <file>` | 未设置（HTTP） | 必须成对；PEM 证书链 + 未加密私钥；路径相对进程 cwd；启动时读一次，失败不降级 HTTP；证书必须覆盖 App 实际访问的 IP/主机名。TLS 监听签发的 Cookie 带 `Secure`。DSH **不提供** ACME/自签证书/自动续期。 |

补充规则：

- **Host/Origin fence**（`isTrustedApiRequest`）：接受回环、**监听器自己的绑定 IP（任意端口）**、以及 `--trusted-host` 列出的 authority（`host:port` 精确，`host` 匹配任意端口）；否则 403，**即便匿名/login 路由也会 403**；跨站 `sec-fetch-site: cross-site` 拒绝。带 `Origin` 头时必须与同一 authority 匹配（按 Origin 的 scheme 解析 Host），否则拒绝。原生 App 通常不带 `Origin`，用"绑定 IP:端口"访问即可。**这层是 DNS rebinding / 跨站防护，不是身份认证** **[文档] `$PKG/dsh-client-connection/README.md:49`**。  
- **认证要求**：`/api` 的每条路由 `auth: 'required'`；`/connect` 是 `anonymous` 路由，但 handler 自己校验 launch token。`/api` 下所有业务 RPC 与 `/api/remote.mux` WS 都必须带有效登录（Token 或 Remote 的 Cookie）；没有“免认证局域网模式”。  
- **`--public-url` 与 `--trusted-host` 不保护端口本身**；文档明确说端口要由可信代理或网络限制 **[文档] `docs/user/guide/public-deployments.md:27,37`**。  
- **`--host` 非回环 + 明文 HTTP** 会把 launch token（在 URL 中）与 Cookie 暴露在链路上；文档明确警告 **[文档] `$PKG/dsh-web-app/README.md:229`、`docs/user/guide/public-deployments.md:29-37`**。  
- **默认工作目录**：`web` Host 的 `process.cwd()` 是会话默认 cwd / sandbox workspace root（`$PKG/dsh-base/cordis.patch.yml:262-269`）；建议从专用空工作目录或项目目录启动，并在 App 的 `session/create` 里显式传 `cwd`（见 §4.1）。  
- **模型凭证**：`web` profile 默认模型 `deepseek-official/deepseek-flash`（`$PKG/dsh-base/cordis.patch.yml:90-98`）；实际调用需要已配置的 DeepSeek API key / 账户凭证（`$PKG/dsh-base/cordis.patch.yml:569-576`；`$PKG/dsh-web-app/README.md:47`）。Desktop 当前 patch 用 `llm-pi-ai` 配了 `deepseek` 路由（`apiKeyEnv: DEEPSEEK_API_KEY`）并选择 `deepseek/deepseek-flash`（`$HOME\profiles\desktop\cordis.patch.yml:27-32,51-56`）。**本次检查时当前进程环境没有 `DEEPSEEK_API_KEY`**；web profile 能否复用已存的凭据或账户登录**未验证**——这是启动 web profile 前必须确认的事项（见 §7.2）。  
- **与 Desktop 共享 `$DSH_HOME`**：`session-persistence-jsonl.root = dshHomePath('sessions')`（`$PKG/dsh-base/cordis.patch.yml:142-145`），因此同一 `$DSH_HOME` 下 web profile 会看到同一 `sessions` 存储（以及共享 credentials/settings）。好处是历史/凭证可能共用；风险是**两个 Host 进程同时操作同一 Session 时可能出现 writer 锁冲突**（`session/writer-held`，见 §4.5）。给 App 用请**新建独立 Session**，不要同时让 Desktop 和 web Host 争同一会话。  
- **不修改 Desktop profile**：上面的启动只新增/使用 `$HOME\profiles\web`，不会改 `desktop` profile；若希望 App 与 Desktop 数据完全隔离，可在启动前给 web Host 设独立 `DSH_HOME`（代价：无共享会话/凭证；未实测）。

### 1.4 本节仍需实测

- [ ] `dsh.cmd web --host <LAN-IP> --port 3080 --no-open` 在 Windows 上正常启动并打印 `dsh web: http://<LAN-IP>:3080/?token=...`。  
- [ ] 绑定 LAN IP 后，本机 `http://<LAN-IP>:3080/` 可达；`127.0.0.1:3080`（因只绑 LAN IP）是否不可达（用于确认隔离）。  
- [ ] Windows 防火墙：当前 WLAN 为 **Public** 类别，入站 3080 很可能默认被拦；需要管理员放行（仅建议限定 `RemoteAddress` 为开发板 IP 或本地子网，**不要对 Any 全开**），并确保开发板与电脑同 WiFi/同可路由子网。  
- [ ] 开发板到 `<LAN-IP>:3080` 的 TCP/HTTP 可达性（由 App 或板端 HTTP 工具验证；本次未动板子）。  
- [ ] web profile 的模型凭证可用，能完成一轮真实对话（不要求真实任务时先发“只回复 OK”验证）。  

---

## 2. 认证机制

### 2.1 提供者与路由（当前 Desktop + web 共用 web-app）

`web` bundle 挂载了 `host-authentication-token`（默认 Token Provider）**[源码] `$PKG/dsh-web-app/cordis.patch.yml:265-275`；[文档] `$PKG/dsh-host-authentication-token/README.md:29-53`**。当前 Desktop 也加载了 `dsh-web-app` 和 `authentication-token`（`cordis_inspect` 的 Config 清单可见 `include:authentication-token`；对 9366 的 `GET /connect` 无 token 返回 `401 text/plain` 也与 Token 路由吻合）**[实测]**。Desktop 额外挂载 `host-authentication-desktop`（私有 `dsh-desktop-session` Cookie）**[文档] `$PKG/dsh-host-authentication-desktop/README.md:12,28-46`**。

- Token Provider 负责：根路径 `GET /?token=...` 的浏览器 Cookie 交换、`GET /connect` 的 API Cookie 交换、签名 Cookie 验证、`/api/remote.mux` 的 API peer 单 Socket 策略、登出/设备撤销台账 **[文档] `$PKG/dsh-host-authentication-token/README.md:40-53,61`；[源码] `$PKG/dsh-host-authentication-token/src/index.ts:77-202`**。  
- 对**原生 App**，请使用 **`/connect` 签发的 API Cookie**，不要用浏览器 `GET /?token=` 的 v1 Cookie（后者是给页面登录的；`/connect` 得到 `v2` API Cookie，按 `interactions=none` 的 API 调用方模型设计）。  
- 无 Cookie / Cookie 过期 / Cookie 无效 / API Peer 已释放 → **401**；Host/Origin 不匹配 → **403**；`/connect` 缺 token / 重复 `interactions` 等 → 401 / 400（见 §2.3）。

### 2.2 Launch token 从哪里来

| 事实 | 依据 |
|---|---|
| 进程启动时生成 **32 字节随机数，base64url**，绑定到根 application context；同一个 Host 进程内**可重复使用，直到 Host 重启**，没有单独过期/轮换机制 | **[源码] `$PKG/dsh-host-authentication-token/src/browser-auth.ts:114-120,333-349,383-387`**；**[文档] `$PKG/dsh-host-authentication-token/README.md:40,50`** |
| 由 `webserver/entry-url` 监听器把 token 拼到 Web 入口 URL 的 `?token=` 上；WebApp 在就绪后打印并（默认）打开浏览器 | **[源码] `$PKG/dsh-host-authentication-token/src/index.ts:200-202`；`browser-auth.ts:383-387`；[文档] `$PKG/dsh-web-app/README.md:61-66`** |
| `dsh web` 启动后终端出现 `dsh web: http://<host>:<port>/?token=<launch-token>`；`--no-open` 仍打印；`printUrl:false` 才不打印 | **[文档] `$PKG/dsh-web-app/README.md:43,66,93`**；`$PKG/dsh-web-app/cordis.patch.yml:219-226`（printUrl:true） |
| 已登录 owner 的 Web UI 里，`RemoteConnection.loginUrl()`（owner-only Remote）返回带当前进程 launch token 的链接（即 WebServer 发布的 entry URL）；Settings → Remote connection 可复制/展示该链接 | **[文档] `$DSH/docs/subsystems/web-server.md:369-373`；`$PKG/dsh-client-remote-connection/README.md:43`** |
| **Desktop 窗口不显示 Remote connection 设置区**，因此不能从 Desktop 自带 UI 复制这个链接 | **[文档] `$PKG/dsh-client-remote-connection/README.md:27`**（“The Desktop window omits this section.”） |
| Desktop Host 的 stdout 被 pipe 到 Electron 主进程 stdout；从终端启动 Desktop 时理论上会打印 `dsh web:` 行，但从开始菜单启动时不可见；本次检查了 `$HOME\profiles\desktop\logs` 与 `%APPDATA%\@deepseek-ai\dsh-desktop\logs`，**没有找到 `dsh web` / token 相关日志** | **[源码] `$APP/lib/main.js:17958`；[实测] 日志搜索（仅统计命中，不输出凭证）** |
| `DSH_WEB_URL` 与模型上下文中的 GUI URL **不含** launch token | **[文档] `$PKG/dsh-web-app/README.md:93,125`；[实测] `DSH_WEB_URL` query 为空** |
| launch token 是**全进程 owner 凭据**：持有它即可 `/connect` 铸造 owner API Cookie，进而控制电脑上的 DSH（读写文件、执行命令、读取会话）；文档要求只分享给预期用户 | **[文档] `$PKG/dsh-host-authentication-token/README.md:40,99-103`；`docs/user/guide/public-deployments.md:35`** |

**如何拿给 App**：

- **推荐（web profile）**：用户在 PC 终端启动 `dsh web` → 从输出的 `dsh web:` 行复制 launch token（或完整登录链接）→ 粘贴进 App 的“DSH 地址/Token”本地配置。App 自己用 token 调 `/connect`，不需要浏览器，也不需要用户先登录 Web UI。  
- **若用已登录浏览器**：Settings → Remote connection → 复制登录链接（含 token）；或直接复制终端里的 URL。  
- **Desktop 当前实例**：`/connect` 路由存在，但 launch token **没有可靠的 UI/日志获取路径**（见上表）；并且桌面端口每次重启变化。**不建议把 Desktop 当 App 的入口**；如果确实要，只能尝试从启动 Desktop 的终端 stdout 抓取（未实测），或在研究/调试意义上不推荐地读取进程环境/内部状态（本次未做，也不建议）。  

### 2.3 `/connect` 交换（精确行为）

证据：`$PKG/dsh-host-authentication-token/src/browser-auth.ts:484-518`；`$PKG/dsh-host-authentication-token/src/index.ts:107-124`；`$PKG/dsh-client-connection/src/connect-protocol.ts:3-7`；`$PKG/dsh-client-connection/src/api-path.ts:6`；`docs/upgrade-guide/v0.2.1-alpha.2/operator-connect/guide.md:16`。

**请求**：

```http
GET /connect?token=<launch-token>&interactions=none HTTP/1.1
Host: <LAN-IP>:<PORT>
```

- 路由常量：`CONNECT_PATH = '/connect'`；`interactions` 只允许 `answer` 或 `none`，**必须至多声明一次**；省略时默认 `none`。重复声明或非法值 → **400** `text/plain`。  
- 只接受 **GET**；需要恰好一个 `token` query 参数，且必须与当前进程 launch token 常量时间比较匹配；`Host` 必须是合法 authority。否则 **401** `text/plain`（“dsh web authentication required...”）。  
- `Host` 决定 Cookie 的 authority：HTTP 下是 `url.host`（含非默认端口，如 `10.157.48.182:3080`）；HTTPS 下是 `url.origin`（`https://host:port`）。**之后所有请求的 Host 必须一致**，否则 Cookie 验签失败或名字对不上。  
- 成功时 handler 先创建并登记一个 **API Peer**（`principal: {kind:'owner'}`，`interactions` 为声明值），然后签发 v2 Cookie。  

**响应（成功）**：

```http
HTTP/1.1 302 Found
Cache-Control: no-store
Location: ./api/remote.mux
Referrer-Policy: no-referrer
Set-Cookie: dsh-auth-<base64url(sha256(authority))>=v2.<base64url(payload)>.<base64url(hmac)>; Max-Age=<~2592000>; Path=/; Expires=<UTC>; HttpOnly; SameSite=Strict[; Secure]
```

- **Location 是相对路径 `./api/remote.mux`**（从 `/connect` 解析为 `/api/remote.mux`）。官方 `operator-connect` 指南要求 **手动处理重定向**（manual redirect handling）；不要把 `/connect` 当普通 GET 自动跟随（否则会去请求 WS 路径，拿不到你要的 Cookie）。  
- **成功响应没有 JSON body**（`res.end()`）；只靠状态码、`Location`、`Set-Cookie`。  
- `Set-Cookie` 只有 **一个** Cookie（`/connect` 不清其他 authority 的 Cookie）；属性：`Max-Age = cookieMaxAgeDays*86400`（默认 **30 天**）、`Path=/`、`HttpOnly`、`SameSite=Strict`；**TLS 监听才带 `Secure`**。  
- Cookie 值：`v2.<base64url(JSON payload)>.<base64url(HMAC-SHA256)>`；payload 含 `version:2, authority, id: PeerId, issuedAt, expiresAt`（`issuedAt`/`expiresAt` 毫秒整数）。这是 **API Cookie**；浏览器 `GET /?token=` 得到的是 `v1.` 的 Browser Cookie，两者不同。  
- **Cookie 名**：`dsh-auth-` + `base64url(SHA-256(authority))`，共 `dsh-auth-` + 43 字符。是 host-only（无 `Domain`），HTTP 下 authority 含端口，所以**同一 IP 不同端口是不同 Cookie 名/不同 audience**。App 不需要自行计算名字，直接解析并回传 `Set-Cookie` 的 `name=value` 即可。  
- Cookie 的签名密钥持久化在 Credentials 的 `client-connection/browser-session` 记录（`AUTH_RECORD_KEY`）中，签名密钥跨重启保留；但 API Peer 的 `id → PeerScope` 映射在 Token 插件的内存 `apiPeers` Map 中 **[源码] `browser-auth.ts:18,308-325`；`index.ts:50,77-87,107-124`**。  

### 2.4 之后如何使用 Cookie、过期与撤销

**传递方式**：

```http
POST /api/session/create HTTP/1.1
Host: <LAN-IP>:<PORT>
Content-Type: application/json
Cookie: dsh-auth-<hash>=v2.<...>.<...>

{"type":"client-request", ...}
```

HTTP/HTTPS 的每个 `/api` 请求都要带 `Cookie`；WebSocket 升级请求同样带 `Cookie`（`ws://<LAN-IP>:<PORT>/api/remote.mux`，TLS 下 `wss://`）。  
`HttpOnly` / `SameSite=Strict` 是给浏览器的约束，**对原生 App 不构成限制**：App 自己从 `Set-Cookie` 读取并保存 `name=value`，后续自行设置 `Cookie` 头即可；`SameSite` 在原生 HTTP 客户端中不会被浏览器强制。

**生命周期 / 失效矩阵**：

| 情况 | 结果 | 依据 |
|---|---|---|
| 新 `/connect` | 新 API Peer + 新 Cookie（`issuedAt` 现在，`expiresAt` 现在+30 天）；旧 Cookie 仍按自己的过期时间有效（不会被新 `/connect` 撤销） | **[源码] `browser-auth.ts:505-517`；[文档] `$PKG/dsh-client-connection/README.md:84`** |
| Cookie 绝对过期（默认 30 天） | 新请求 401；需重新 `/connect` | **[源码] `browser-auth.ts:578-580`；[文档] `README.md:33,44-45`** |
| 从未打开 `/api/remote.mux` WS（纯 HTTP 使用） | API Peer 一直留在内存；“Unused API Peers may remain until Host shutdown — no connect deadline or idle collection”；Cookie 仍有效直到过期或 Host 关闭 | **[文档] `$PKG/dsh-client-connection/README.md:84`；[源码] `index.ts:107-124,180-190`** |
| 打开过 `/api/remote.mux`，然后该 WS 关闭/出错 | Token 同步撤销该 API Cookie（从 `apiPeers` 删除）并 dispose Peer；**之后同一 Cookie 的 HTTP 请求被拒绝**（401）；重连必须重新 `/connect` | **[文档] `$PKG/dsh-host-authentication-token/README.md:48-50`；[源码] `index.ts:125-198`** |
| 同一 API Peer 再开第二个 `/api/remote.mux` | 第二个升级返回 **409 Conflict**（不撤销第一个）；一个 API Peer 只允许一个 WS | **[文档] `README.md:48`；[源码] `index.ts:142-151`** |
| Host 进程重启（web Host 或 Desktop） | Cookie 签名密钥还在，但 `apiPeers` 内存 Map 清空 → 请求 401；**launch token 也换成新进程的随机值**；必须重新取得 token 并 `/connect` | **[源码] `browser-auth.ts:114-120,308-325`；`index.ts:50,77-86,91-95`** |
| Token 插件卸载/重载 | 现有 API peers 被释放；浏览器 Cookie 可因签名密钥持久而仍可用，但 API Peer 需重连；`apiPeers` 清空；Token 重新激活会生成/保留 launch token（根 context 级） | **[文档] `$PKG/dsh-host-authentication-token/README.md:50,61`；[源码] `index.ts:91-95`** |
| Device Hub / 设备登出 / `browserLogout` | 源码中 API Peer 注册在独立 `apiPeers` Map，**没有进入 Token 的浏览器登录台账 / Device Hub 撤销路径**；因此**不要依赖“在 UI 里登出设备”来撤销 API Cookie**。要撤销 API 凭证：重启 Host、等过期，或（若用了 WS）关闭该 API Peer 的 mux socket。该行为以源码为准，**未实测** | **[源码] `index.ts:50,77-87,125-198`（未见 apiPeers 与 ledger/deviceHub 的撤销关联）**；**[未验证]** |
| 浏览器 Cookie（`GET /?token=` 得到的 v1） | 与 API Cookie 不同；可用于页面与 API 认证（同一 Provider），但单 Socket 策略/`interactions` 模型以 Peer 类型而定。App 不要走这条 | **[文档] `README.md:40-45,53`；[源码] `browser-auth.ts:406-475`** |

**“连接中断后恢复”的直接推论**：

- **纯 HTTP（不建 WS）**：网络中断只会让当前 HTTP/长轮询失败；**不会撤销 Cookie**，也**不会取消 Agent 执行**（HTTP 断开只 abort 本次 `wait` 的 signal；`session/wait` 的 JSDoc 明确“不取消 Agent 执行” **[源码] `state/controller.ts:50-55,105-116`；`http-bridge.ts:44-60`**）。恢复后继续用同一 Cookie 调 `session/state` / `session/wait`（带原 `sessionId`、`afterSeq`）。  
- **若使用 WS**：WS 一关闭就撤销 API Cookie；恢复顺序必须是：重新 `GET /connect?token=...` → 新 Cookie → 新 WS → 重新打开流（如 `session/follow`，拿到新的 snapshot）。这正是 `operator-connect` 指南说的 “After lifecycle-socket closure or Host restart, perform a new connect before retrying.” **[文档] `operator-connect/guide.md:16-18`**。  
- **Host 重启**：旧 token/旧 Cookie 都不可直接复用（见上）；需要用户重新提供新 launch token（或 Route B 自己的长效凭证）。  

### 2.5 原生 App 的凭证保存建议

- **适合由 App 保存**：它是标准 bearer 凭证，不依赖浏览器 cookie jar；`HttpOnly` 只是防页面 JS 读取。保存 `Set-Cookie` 的 `name=value`（不要只存 value 忘了 name），以及 base URL（必须与 authority 完全一致）。  
- **存储位置**：只放 App 私有配置/加密存储，或按任务一现有“手动输入凭据仅内存”的风格只在内存保存；**绝不写入源码、仓库、日志、截图、聊天记录、老师报告**。共享电脑上建议每次启动重新输入。  
- **不要把 launch token 当作“可长期保存的 API key”**：它随 Host 重启失效；API Cookie 到期/重连规则见 §2.4。  
- **错误识别**：`401` → 需重新 `/connect`（若 token 仍有效）或让用户更新 launch token；`403` → Host/Origin fence 不匹配（IP/主机名/端口不一致、或带了不允许的 Origin），不是 token 错；网络错误/超时 → 服务未启动/防火墙/不同 WiFi。  
- **不要**在请求 URL 里放 Cookie、不要在错误日志打印 `Set-Cookie`/`Cookie` 头；调试时只记录状态码、`rpcId`、`error.code`、`error.message`（但不记录 token）。  

---

## 3. 协议与调用链

### 3.1 稳定性定位：没有公开稳定 REST，但有可用的内部 RPC 路径

- `api-gateway.md` 明确称其为 “current-state reference for the Typert API Gateway”，面向业务包生成 Host/Client 契约；`/api` 是 Connection 的通用 RPC 通道，由 Typert Gateway 声明两段式 endpoint（`<namespace>/<method>`）**[文档] `$DSH/docs/api-gateway.md:1-5,58-60,124-134`**。  
- **唯一明确面向“非页面 Client”的官方文档**是升级指南 `Select interaction participation for non-page clients`：交换 launch token 拿 API Cookie，用于 HTTP 与返回的 302 Location 指向的 lifecycle WebSocket；“generated unary and raw stream methods remain usable” **[文档] `$DSH/docs/upgrade-guide/v0.2.1-alpha.2/operator-connect/guide.md:10-18`**。这证明用 `/connect` + 生成方法不是野路子，而是被设计的 API 调用方路径；但它**不承诺跨版本字段稳定**。  
- 当前版本实际暴露的 Client contract 在 `$PKG/dsh-api-remotes/src/client/index.ts:4-42,209-221`（挂载了 session/job/workspace/terminal/web 等一大批 namespace）；**会话相关的核心 namespace 是 `session`（`SessionController`）**。  
- 生成的描述（含参数名、codec、结果）在 `$PKG/dsh-api-session-controller/lib/typert.remote-client.js`；Host 侧在 `lib/typert.host.js`。它们由 generator 从 Host 源码生成，**是核对字段的最佳“机器可读契约”**；本报告 §3.3 的 args 字段名就是从生成描述直接提取的。  
- 所以：**做一个“当前版本可用”的 App 集成是可行的；不要宣称它是长期稳定公开 REST，也不要跨版本盲用。** 固定 DSH 0.3.0-rc.4；升级后重跑 `session/*` 的契约核对。  

### 3.2 HTTP unary RPC 的精确线格式

证据：`$PKG/dsh-client-connection/src/client/rpc.ts:31-67,138-167`；`$PKG/dsh-client-connection/src/rpc-host.ts:237-326`；`$PKG/dsh-api-gateway/src/client/index.ts:460-547`；`$PKG/dsh-api-gateway/src/index.ts:1238-1260,1613-1635`；`$DSH/docs/api-gateway.md:58-60,124-134`。

**请求**：`POST http://<authority>/api/<namespace>/<method>`，`Content-Type: application/json`，body 必须形如：

```json
{
  "type": "client-request",
  "rpcId": "<调用方生成的唯一字符串，建议 UUID>",
  "method": "session/create",
  "payload": {
    "args": {
      "request": { "cwd": "F:\\work\\OpenHarmony\\20261219\\OpenHarmony_ClawMate\\dsh-workspace" }
    }
  }
}
```

要点（源码逐条确认）：

- `method` 必须与 URL 的 `<namespace>/<method>` 完全一致，否则返回 `gateway/bad-request`（仍是 HTTP 200 的 RPC 错误）**[源码] `rpc-host.ts:265-272`**。  
- `payload` 必须是**恰好一个 plain-object 的 `args` 字段**；`args` 的 key 必须与 descriptor 的 wire 参数名**精确等于**（不能多/不能少/不能改名）**[源码] `api-gateway/src/index.ts:1251-1258,1613-1635`**。  
- `content-type` 必须是 `application/json`，否则 **415**；body 不是 JSON → **400**；路由/方法不认识 → **404** **[源码] `rpc-host.ts:245-263`**。  
- `rpcId` 由调用方生成并**原样出现在响应**；客户端必须校验 `rpcId` 匹配；App 可以自己做这个检查 **[源码] `client/rpc.ts:36-66,138-167`**。  
- **成功响应**：HTTP 200，`content-type: application/json`：

```json
{"type":"server-response","rpcId":"<same>","result":{"ok":true,"value":{ ... }}}
```

- **业务/参数/权限错误**：**HTTP 仍是 200**（`Response.json`，除非鉴权/来源/内容类型/路由问题），body 为：

```json
{"type":"server-response","rpcId":"<same>","result":{"ok":false,"error":{"code":"...","message":"...","details":{...}}}}
```

  → **不要只看 HTTP 状态码**；必须解析 `result.ok`。错误 `code` 是稳定判别字段，不要解析 message 文案 **[源码] `rpc-host.ts:305-326`；`$PKG/dsh-typert-protocol/src/remote-error.ts:6-12`**。  
- **二进制结果**（如读附件）才可能返回 `multipart/form-data`，`metadata` part 含 RPC envelope；最小文本任务不会遇到 **[文档] `$PKG/dsh-client-connection/README.md:32`；[源码] `client/rpc.ts:59-61,80-136`**。  
- **认证/来源错误**：HTTP **401**（无/坏/过期 Cookie）或 **403**（Host/Origin fence，或非 owner 被拒），通常不是 JSON envelope；`/connect` 的 401/400 是 text/plain。App 先看 HTTP 状态，再看 JSON `result.ok`。  
- `POST` 的 body 大小上限默认 **300 MiB**（`DEFAULT_MAX_REQUEST_BODY_BYTES`）；对文本任务足够；不要传超大内容 **[源码] `http-bridge.ts:11-12`；[文档] `client-connection/README.md:82`**。  
- **取消**：客户端断开 HTTP 连接会 abort 服务器 handler 的 `request.signal`。对 `session/wait` 来说只取消本次等待、不取消 Agent；要取消 Agent 用 `session/cancel`（§4.4）**[源码] `rpc-host.ts:275`；`state/controller.ts:50-55,105-109`**。  

### 3.3 会话 RPC 端点与 args 字段（从生成的 descriptor 提取）

入口包：`$PKG/dsh-api-session-controller/lib/typert.remote-client.js`；Host 方法在 `$PKG/dsh-api-session-controller/src/index.ts:213-465`；类型在 `src/types.ts`。  
**重要坑**：`session/list` 的 Host 参数叫 `_request`，生成 descriptor 的参数名也是 `_request`，所以 HTTP body 的 args 必须是 `{"_request":{}}`，**不是** `{"request":{}}`。其他方法都是 `request`。本次从生成文件逐项提取如下：

| Endpoint（`POST /api/...`） | 方式 | args 的顶层 key | 业务参数形状（`request` 的内容除非另注） |
|---|---|---|---|
| `session/list` | unary | **`_request`** | `{ cursor?: string }`；通常 `{}` |
| `session/create` | unary | `request` | `{ workspaceId?, cwd?, sessionId?, agentPreset? }`（`workspaceId` 与 `cwd` 互斥） |
| `session/prompt` | unary | `request` | `{ requestId, sessionId, mode: 'queue'|'steer', content: [{type:'text',text}], clientTimeZone? }` |
| `session/wait` | unary | `request` | `{ sessionId, timeoutMs?, afterSeq?, maxMessages? }` |
| `session/state` | unary | `request` | `{ sessionId }` |
| `session/events` | unary | `request` | `{ address: {kind:'session',sessionId}, throughSeq?, beforeSeq?, maxMessages?, turnWindow? }` |
| `session/cancel` | unary | `request` | `{ sessionId }` |
| `session/updateQueue` | unary | `request` | `{ sessionId, itemId, action }`（最小闭环不需要） |
| `session/follow` | **stream（WS）** | `request` | `{ address:{kind:'session',sessionId}, activate?, assistantStream?, maxMessages?, turnWindow? }` |
| `session/observeEvent` | **stream（WS）** | `request` | `{ address:{kind:'session',sessionId} }` |
| `session/observeState` | **stream（WS）** | `request` | `{ sessionId }` |
| `session/control` | **stream（WS）** | 无参数（`args:{}`） | — |
| `session/search` | unary | `request` | `{ query }`（最小闭环不需要） |
| `session/rename` / `fork` / `selectModel` / `projections` / `page` / `attachment` | unary | `request` | 见 `src/types.ts`（最小闭环不需要；`page` 已弃用，用 `events`） |
| `skills/list` | unary | `request` | `{ sessionId }`（另一个 service：`sessionSkillCatalog`；非必需） |

> 字段大小写、可选性均以生成文件为准：建议需要时直接读 `lib/typert.remote-client.js` 对应 `'session/xxx'` 块（每块 `parameters[].name` + `jsonSchema` + `result.jsonSchema`），不要按 TypeScript 源码猜。  
> 错误码示例：`gateway/bad-request`、`gateway/arguments-invalid`、`gateway/input-invalid`、`gateway/internal`、`gateway/method-unavailable`、`gateway/peer-disposed`、`gateway/service-unavailable`、`gateway/interactions-forbidden`、`gateway/lookup-unavailable`、`gateway/lookup-not-found`（见 `$PKG/dsh-api-gateway/src/remote-error-codes.ts`、`src/types.ts`）；会话层：`session/not-found`、`session/agent-busy`、`session/writer-held`、`session/conflict`、`session/wait-timeout`、`session/observation-ended`、`session/invalid-time-zone`、`session/model-unavailable`、`session/queue-item-not-found`、`session/migration-required`、`agent-preset/conflict`、`workspace/not-found`、`remote-access/denied`（见 `src/types.ts:126-163`、`src/agent.ts:87-201`、`commands.ts` 等）。  

### 3.4 WebSocket `/api/remote.mux`（只有需要流时才用）

证据：`$PKG/dsh-api-gateway/src/stream-protocol.ts:8-18,235-315`；`$PKG/dsh-api-gateway/src/index.ts:265-280,502-519`；`$PKG/dsh-client-connection/src/client/rpc.ts:68-76`；`[文档] $DSH/docs/api-gateway.md:58-60,164-166`；`$PKG/dsh-client-connection/README.md:34,60-66`。

- URL：`ws://<authority>/api/remote.mux`（TLS 时 `wss://`）；升级需要有效 Cookie（`auth: 'required'`）。**一个 API Peer 只能有一个该 Socket**；关闭即撤销 API Cookie（Token Provider 策略）。  
- 客户端→Host 文本帧（JSON）：

  ```json
  {"type":"open","streamId":"<非空字符串>","endpoint":"session/follow","payload":{"args":{"request":{"address":{"kind":"session","sessionId":"<sid>"}}}}}
  {"type":"item","streamId":"...","value":{...}}
  {"type":"end","streamId":"..."}
  {"type":"cancel","streamId":"..."}
  ```

- Host→客户端：

  ```json
  {"type":"item","streamId":"...","value":{...}}
  {"type":"error","streamId":"...","error":{"code":"...","message":"...","details":{}}}
  {"type":"end","streamId":"..."}
  ```

- `session/follow` 的首个 `item` 是 `{type:'snapshot', header, cursor, records, hasMore, projections, assistantStream?}`；之后是 `{type:'event', event}` 或（仅当 `assistantStream:true`）`{type:'assistant-stream', frame}` **[源码] `src/types.ts:488-500`**。`session/observeEvent` 首个 item 是 `{type:'ready'}`，之后是 `{type:'event',event}`。  
- **`interactions`**：`/connect` 默认 `none`。`none` 的非页面 Client **不能**使用 `$events`、`$on()`、`$stream()`，也不能应答转发的人类交互（`approval/request`、`user-questions/request`）；但 **generated unary 和 generated raw stream methods 仍可用** **[文档] `operator-connect/guide.md:12-18`；[源码] `api-gateway/src/index.ts:1219-1223`**。要主动应答审批/提问需要 `interactions=answer` 并自行实现 `$events` + `$events/result` 协议（本报告不建议在最小闭环做）。  
- **浏览器 Client 的自动恢复**（`ConnectionController` 重试、`$events` generation）不是给原生 App 的；原生 App 若要 WS，需自己处理单 Socket 撤销 + 重新 `/connect` + 重开流 **[文档] `operator-connect/guide.md:16-18`；`client-connection/README.md:60-66`**。  
- **本报告推荐的最小 App 流程不使用 WS。** 纯 HTTP `session/wait` 已能拿到最终结果；只有想实时显示 token 流/工具进度时才考虑 `session/follow`。  

### 3.5 SSE 与其它响应式方案

- **DSH 内置会话流不是 SSE**：`session` 的 `@Remote({mode:'stream'})` 全部通过 `/api/remote.mux` WebSocket；HTTP unary 走 `POST /api/...`。本次对 `client-connection`、`api-gateway`、`session-controller`、`web-app` 的源码搜索未发现用 `text/event-stream` 承载会话事件的路径（WebServer 只是允许自定义 handler 返回 SSE / gzip 跳过 SSE）**[源码] `$PKG/dsh-host-webserver/src/index.ts:121,322`；[文档] `$DSH/docs/subsystems/web-server.md:22,120-122`**。  
- **只有自己写 Host 插件**（路线 B）才可以用 SSE：WebServer 的 route handler 拥有完整响应生命周期，可保持连接并直接写 SSE（文档原文 “Owns the full response lifecycle (may hold the response open, e.g. SSE)”）。  
- **本报告建议 App 用 HTTP 长轮询（`session/wait`）而不是 SSE/WS**：实现最简单，避免单 Socket 撤销与重连复杂度，且 DSH 的 `wait` 本身提供 30s 阻塞/结果窗口。  

---

## 4. 会话最小闭环（发送任务 → 最终结果）

### 4.1 列出 / 创建 / 复用

证据：`$PKG/dsh-api-session-controller/src/index.ts:213-241,281-306,367-426`；`src/commands.ts:119-158,346-414`；`src/types.ts:99-112,210-282`；`[文档] $PKG/dsh-api-session-controller/README.md:32,42,50-56`。

- **列出**：`POST /api/session/list`，args `{"_request":{}}`。返回 `value.items: SessionSummary[]`，含 `sessionId, updatedAt, running, blank, agentAvailable, cwd?, origin?, parentSessionId?, projections?`。owner 调用**不过滤**（全部可见）；按活动排序。冷会话不会因 list 被激活。  
- **创建**：`POST /api/session/create`，args `{"request":{...}}`；可选字段：  
  - `cwd`：Session 所属/工作目录（绝对路径，建议存在、可控的空目录）；`workspaceId` 与它互斥；都省略时用 Host 的 `process.cwd()`。  
  - `sessionId`：想复用**空白的**会话时传；若该 id 没存储过，会作为新会话身份。**如果该会话已开始（非 blank）、不属于请求的 workspace、或已被其他写者持有，它保持不变并新建一个 Session 返回**——所以“已开始的会话”不要重复 create，直接 `session/prompt` 复用已有 `sessionId`。  
  - `agentPreset`：可选的 preset 名；省略用 `web` 默认 `standard`。  
  - 返回 `{ sessionId, agentPreset? }`；实际返回的 `sessionId` 才是要保存的（可能与你请求的不同）。  
- **推荐做法**：App 首次发送前若没有本地 `sessionId`，调用一次 `session/create`（显式传 `cwd` 到 DSH 专用工作目录，或让它用 Host cwd），保存返回的 `sessionId`；之后每个新任务都用**同一个 `sessionId`** 调 `session/prompt`（自动 resume 冷会话；无需再 create）。用户想“新对话”再 create 新会话。  
- **名字/说明**：`session/rename`、`session/list` 可辅助 UI；`session/fork` 等非必需。  
- **与 Desktop 共享存储**：同一 `$DSH_HOME` 下 list 会同时看到 Desktop 的历史会话；App 如果复用了 Desktop 的会话且 Desktop 正持有/运行它，prompt 可能得到 `session/writer-held` 或 `session/agent-busy`。建议 App 使用自己创建的新会话（或不同 `DSH_HOME`）。  

### 4.2 发送消息：`session/prompt`

**请求**（args 用 `request`）：

```json
{
  "requestId": "<建议 UUID，App 生成并持久化用于重试去重>",
  "sessionId": "<session/create 返回的 id>",
  "mode": "queue",
  "content": [{"type": "text", "text": "请只回复 DSH_OK，不要调用工具。"}]
}
```

- `requestId` 是客户端生成的字符串；**同一 requestId 重发幂等**：若已排队或已入日志，返回原接受（`accepted:true`）而不重复插入消息 **[文档] `README.md:32`；[源码] `commands.ts:374,389,403`**。因此：网络中断/超时导致“不确定是否接受”时，**用同一个 requestId 重试**，不要生成新 id。  
- `mode`：`queue` → Agent 的 next-turn 收件箱（`agent.followup`，新开/排队下一轮）；`steer` → next-step（插入当前轮下一步，`agent.steer`）**[源码] `commands.ts:399-400`；`dsh-agent-loop/src/agent.ts:127-143,177-180`**。串行“一问一答”用 `queue`；若当前轮还在运行且想追加指导可用 `steer`。  
- `content` 支持 text / image / file；最小闭环只发 `[{type:'text', text}]`，且要求包含非空白文本（纯空白/空数组走“续跑失败回合”的语义，不是普通任务）**[源码] `index.ts:282-306`；`types.ts:268-282`**。  
- `clientTimeZone` 可选（`UTC` 或合法 IANA `Area/Location`，如 `Asia/Shanghai`）；非法值会 `session/invalid-time-zone`；不传则不写入该消息的 `clientTimeZone`（时区上下文由组成决定；最小实现可省略）。  
- **返回 `{accepted:true}` 仅表示“已进入 Agent 收件箱/被接受”，不代表执行完成，也不代表最终回答**；最终结果必须后续等待/读取 **[文档] `README.md:32`；`types.ts:279-282`**。  
- `session/prompt` 是**显式 resume/激活**路径：冷普通会话会被自动 resume（`resolveAgent`）；若会话正被另一 writer 持有，可能 `session/writer-held`；subagent-owned 会话会 `session/agent-busy`（普通 App 不应碰子代理会话）**[源码] `commands.ts:346-365`；`agent.ts:87-201`**。  
- **同步性提示**：`followup` 在返回前会同步把 Agent phase 置为 `running`（`wakeDriver` → `setPhase({kind:'running'})`），所以 `prompt` 返回后立刻 `wait` 通常能正确看到 `running:true`；但 `accepted` 本身仍不等于完成 **[源码] `dsh-agent-loop/src/agent.ts:168-180,232-254`**。  

### 4.3 等待与提取最终结果：`session/wait`

**请求**（args 用 `request`）：

```json
{
  "sessionId": "<sid>",
  "timeoutMs": 25000,
  "afterSeq": 41,
  "maxMessages": 50
}
```

**返回**（`value`）：

```json
{
  "reason": "idle" | "input-required" | "timeout",
  "state": {
    "cursor": 57,
    "active": true,
    "running": false,
    "queue": null,
    "pendingInput": []
  },
  "output": {
    "records": [ { "type": "event", "event": { "type": "assistant/message", "seq": 56, "time": 123, "data": { ... } } } ],
    "truncated": false
  }
}
```

证据：`src/state/controller.ts:18,56-122,192-208`；`src/types.ts:544-582`；`src/history/controller.ts:120-146`；`src/history.ts:26,132-167`。

**语义要点**：

- `timeoutMs` 省略 → **30000ms**。必须为正的安全整数且 ≤ `2_147_483_647`；传 20000~30000 适合做长轮询周期。  
- `afterSeq`：**排他下界**；省略为 `-1`（包含该会话全部可用 assistant 记录）。对于复用会话，请在发送前用 `session/state` 的 `state.cursor` 或上次 `wait.state.cursor` 记录 baseline，然后用 `afterSeq = baseline`，只取本轮之后的新回答。  
- `maxMessages`：正整数，省略 **50**；只统计 `assistant/message` 记录（不是所有事件）。  
- `reason`：  
  - `'idle'`：Agent 当前不 running（或会话冷/未激活）且没有待处理交互；**这是“可以取结果”的信号**。  
  - `'input-required'`：存在 pending 的 Remote 交互（审批/用户提问等）——**不要当成完成**；需要人工处理（App 在 `interactions=none` 下无法回答，见 §4.6）。  
  - `'timeout'`：到期限仍未 idle；若期间至少拿到过一次 state，则返回最后 state + 已有 output；**若连一次 state 都没拿到，则抛 `session/wait-timeout` 错误**（调用方应重试）。  
- **`output.records` 是新到旧（newest-first）的 `{type:'event', event}` 数组**，只包含 `event.type === 'assistant/message'` 且是 append surface 的记录，位于 `(afterSeq, state.cursor]` 区间；`truncated:true` 表示还有更早的合格 assistant 消息未列出 **[源码] `history/controller.ts:128-145`**。  
- **最终回答提取**：取 `records[0]`（最新）；`const m = records[0].event.data.message; const text = m.content.filter(b => b.type === 'text').map(b => b.text).join('')`。`assistant/message` 的 `data` 形状是 `{turn, step, message: AssistantMessage, stream, usage?, interrupted?}`；`message.content` 是 `ContentBlock[]`，文本块为 `{type:'text', text}`，reasoning 是 `{type:'reasoning', text}`（**不要混入最终回答**），工具调用是 `{type:'tool-call', id, name, arguments}` **[源码] `$PKG/dsh-session/src/types.ts:341-349`；`$PKG/dsh-llm/src/message.ts:164-182`；`$PKG/dsh-llm/src/types.ts:69-74,112-121`**。  
- **一轮内可能有多个 `assistant/message`**（每个 step 一个，包括只有 tool-call 的中间步；取消/中断还可能有 `interrupted:true` 的部分输出）。所以“最终回答”通常取**最新一条**的 text；如果最新条只含 tool-call 或为空，请查看 `records` 中更早的 text 或 `events` 的 `turn/end` 判定是否失败/被中断。**建议用真实一轮任务验证后再定死提取规则**（§8）。  
- **`wait` 只返回 assistant/message，不返回 `turn/end` 错误码**。要区分“成功完成 / 模型失败 / 被取消 / 中断”，在 `reason==='idle'` 后再调一次 `session/events`（见 §4.3.1）读取 `turn/end.reason.kind` 与相关事件；或至少用 `output.records` 为空 + `state.running=false` 视为“无回答”，并向用户显示诊断而不是成功。  
- `wait` 的 JSDoc 明确：**它不激活会话，也不取消执行**；取消本次等待只 abort 当前 HTTP；`wait` 的 signal 取消不会取消 Agent **[源码] `state/controller.ts:50-55,105-116`**。  
- 冷会话（Host 重启后未恢复）：`wait` 可能立刻返回 `idle`（`active:false, running:false`），但仍可从持久化历史生成 `output`（`assistantOutput` 通过 observation 读历史）；因此可用来做“重启后取回已完成结果”的尝试（若回合被崩溃打断，应能从 `turn/end.reason.kind='interrupted'` 识别）——**未实测**。  

#### 4.3.1 用 `session/events` 判最终状态（推荐补充）

`POST /api/session/events`，args `request`：`{ address:{kind:'session',sessionId}, throughSeq: <wait.state.cursor>, maxMessages: 20 }`。返回 `value: {cursor, records, hasMore}`，`records` 是**按时间升序**的 `{type:'event', event}`，包含窗口内的所有事件（`user/message`、`assistant/message`、`tool/result`、`turn/end` 等；窗口以消息数对齐，`maxMessages` 只是预算）**[源码] `src/history.ts:132-167`；`src/index.ts:356-359`**。  
用 `records` 过滤 `event.seq > baselineSeq`，找最后一条 `turn/end`：`event.data.reason.kind` ∈ `completed | aborted | blocked | error | max-tokens | interrupted | forked`；`error` 时含 `error` 结构（`LlmFailure` / `{message, code}`），`aborted` 含取消来源。`assistant/attempt` 表示某次模型尝试无 surface 输出（失败/重试/取消/流错误）。`assistant/message.interrupted=true` 表示流被取消/中断的部分输出 **[源码] `$PKG/dsh-session/src/types.ts:201-230,289-298,341-355`**。  
**注意**：`session/events` 的 `throughSeq` 可固定为 `wait.state.cursor` 以读同一切点；不要省略后读到更晚新事件；用 `seq > baseline` 过滤，避免拿到旧回答。若只想拿回答、不关心错误，`wait.output.records` 就足够；**但错误/取消要显示明确原因，必须结合 `events` 或状态。**

### 4.4 取消：`session/cancel`

- `POST /api/session/cancel`，args `{"request":{"sessionId":"<sid>"}}` → `{accepted:true}`。  
- 语义：取消**当前活跃轮次**，**不丢弃 pending inbox**（`agent.cancel({kind:'user'}, {keepInbox:true})`）；返回只是“取消已提交给 live Agent”，不是“已经停下来”；随后 `wait`/`state` 轮询直到 `idle`，并检查 `turn/end.reason.kind` 是否为 `aborted` **[源码] `commands.ts:554-568`；`dsh-agent-loop/src/agent.ts:189-199`**。  
- 它要求**当前进程里有 live Agent**；冷/未附加会话（例如 Host 重启后尚未 resume）会 `session/not-found`（取消一个不存在/未附加的 Agent），此时也没有运行中的任务需要取消；重新 prompt 会 resume。  
- 如果你要清空排队但未开始的消息，用 `session/updateQueue`（从 `state.queue` 取 `itemId` + `action:'remove'`）；最小 App 可以不提供“队列管理”，只提供“停止当前轮”。  
- 停止后若用户立刻再发同一 `requestId` 的消息会被视为重复；新任务请用**新的 requestId**。  

### 4.5 连接中断 / 重启 / 冲突的恢复矩阵

| 场景 | 纯 HTTP unary（推荐） | 若用了 WS |
|---|---|---|
| 网络短暂中断，Host 仍在运行 | 当前 `wait`/HTTP 失败；Agent 不受影响（HTTP 断开不取消 Agent）。重试用同一 Cookie 恢复：`session/state` → `session/wait`（同 `sessionId`、`afterSeq`）；若不确定 prompt 是否被接受，用**同一 requestId** 重发 `session/prompt`（幂等） | WS 关闭会撤销 API Cookie → 必须重新 `/connect`（token 仍有效）→ 新 Cookie → 新 WS；再 `session/follow` 拿新 snapshot（或直接改用 unary `wait`） |
| App 被杀/重启 | 保存 `sessionId`、`requestId`、`afterSeq`（和 base URL）；重启后可直接 `session/wait`/`events` 恢复；没有本地保存 baseline 时省略 `afterSeq` 取最新 assistant 记录（可能包含旧回答，需按 `updatedAt`/内容辨别） | 同左，并需重新 `/connect` |
| Cookie 到期（默认 30 天）或无效 | 401 → 用当前 launch token 重新 `/connect` → 新 Cookie → 重试（同 requestId） | 同左；旧 WS 已不可用 |
| Host 重启（web Host/Desktop 重启） | 旧 Cookie 请求 401（`apiPeers` 清空）；launch token 换新 → **必须让用户输入新 token** → 重新 `/connect`；会话历史在 `$HOME\sessions` 仍在，可用 `session/list`/`session/prompt`/`wait` 恢复（若原回合被中断，`turn/end` 为 `interrupted`） | 同左；WS 必须重建；token 必须更新 |
| 同一 Session 同时被 Desktop 或另一个 Host 进程持有 | 可能 `session/writer-held`（或 `session/agent-busy` 对 subagent）→ 不要并发操作同一 Session；等对方释放、改用新 Session，或 App 用独立 `$DSH_HOME` | 同左 |
| 请求超时但已到达（prompt 不确定） | **用同一 `requestId` 重试 `prompt`**（幂等）；再 `wait`/`state` 查询；不要直接换新 id 重复提交 | 同左 |
| `wait` 返回 `input-required` | 不要当成功；显示“DSH 正在等待人工确认/提问”；在无应答者时通常需要回到 PC 的 Web UI 处理，或改用无审批任务/权限设置（§4.6） | 若 `interactions=answer` 且实现了 `$events`，才可应答 |

**额外的 resume 注意**：`session/create` 的“按 sessionId 复用”只针对 **blank 且可复用**的会话；对已开始会话，请直接 `prompt(same sessionId)`，不要重复 `create`（可能返回**另一个** sessionId）。  
**跨 Host 共享存储**：见 §1.3；不确定时用新 Session。  

### 4.6 审批 / 用户提问（`interactions=none` 的关键限制）

- `web` profile 默认沙箱 `workspace-write`、审批 `ask`（除非 `DSH_PERMISSION_MODE` 覆盖）：  
  - `$PKG/dsh-base/cordis.patch.yml:262-269`：`sandbox-policy.mode = DSH_PERMISSION_MODE ?? 'workspace-write'`，`workspaceRoot = process.cwd()`。  
  - `$PKG/dsh-base/cordis.patch.yml:278-287`：`approval.policy = (DSH_PERMISSION_MODE ?? 'workspace-write') === 'danger-full-access' ? 'never' : 'ask'`。  
  - `permission-presets` 预置：`read-only`（sandbox read-only, approval ask）、`workspace-write`（ask）、`danger-full-access`（approval never）**[源码] `$PKG/dsh-base/cordis.patch.yml:288-295`；[文档] `$PKG/dsh-permission-presets/README.md:30-64`**。  
- Web UI 的 owner 页面（带 `interactions=answer` 的浏览器 peer 开着）才能应答转发出来的 `approval/request` / `user-questions/request`；**API peer 用 `interactions=none` 时不能应答**（`$events` / `$events/result` 会 `gateway/interactions-forbidden`）**[源码] `$PKG/dsh-api-gateway/src/index.ts:1219-1223,474-500`；[文档] `operator-connect/guide.md:16-18`**。  
- 审批服务在没有可用 answerer 时 **fail closed → `'unavailable'`**（不是自动允许）**[文档] `$PKG/dsh-user-approval/README.md:61-63`；[源码] `dsh-user-approval/src/index.ts:226-231,307-320`**。带 `wait`/`timeout` 的用户提问无人应答时可能等待超时/返回 pending；`session/wait` 在存在 pending Remote 交互时返回 `reason:'input-required'`（`state.pendingInput` 由 `typertGateway.getPendingRemoteEvents()` 采样）**[源码] `state/controller.ts:164-171`**。  
- 因此对 App 最小闭环：**优先选择不需要工具审批的简单任务**（例如只要求模型用文本回答，或只在 `workspace-write` 沙箱内做被允许的读写）；如果任务会触发审批，App 在 `interactions=none` 下可能看到工具失败（fail closed）并最终得到模型的失败/解释文本，或 `input-required`。**具体表现必须用真实任务实测**。  
- 若希望“完全无人值守、无需审批”，可在**隔离的实验环境**用 `DSH_PERMISSION_MODE=danger-full-access` 启动 `dsh web`（同时把 sandbox 与 approval 默认改为 full access/never）；这会显著放大风险（owner token + 无审批 + 文件/命令权限），**仅限实验机、独立工作目录、受控 Wi-Fi**；是否被本机策略/插件覆盖需实测。另一种做法是在 Web UI 里把该会话的 Permissions 切到 Full access（`/permission danger-full-access`）。**注意：不要在课程公共网络或含敏感数据的电脑上这样做**。  
- 如必须由 App 处理审批/提问：走 Route B（插件可在 Host 内注册自己的 `approval/request` 或 `user-questions` answerer，转发到 App 并回填结果），或使用 `interactions=answer` 并实现 `$events` 的 `waterfall` / `$events/result` 协议——都远超“薄最小闭环”，本次不展开、未实现、未测试。  

### 4.7 推荐调用序列（最小闭环）

```text
App（记住 baseUrl、launchToken；sessionId 可持久化；基线 baselineSeq）
1. GET  {baseUrl}/connect?token={launchToken}&interactions=none
       —— 手动处理重定向，不跟随；从 302 的 Set-Cookie 取 dsh-auth-...=v2....
2. POST {baseUrl}/api/session/create
       body: {"type":"client-request","rpcId":"<uuid>","method":"session/create",
              "payload":{"args":{"request":{"cwd":"<dedicated-workdir>"}}}}
       → value.sessionId（保存）
3. POST {baseUrl}/api/session/state
       args: {"request":{"sessionId":"<sid>"}} → baselineSeq = value.cursor
4. POST {baseUrl}/api/session/prompt
       args: {"request":{"requestId":"<uuid>","sessionId":"<sid>","mode":"queue",
                         "content":[{"type":"text","text":"<用户任务>"}]}}
       → result.ok=true, value.accepted=true  （保存 requestId；重复网络失败用同一 id 重试）
5. 循环：
       POST {baseUrl}/api/session/wait
         args: {"request":{"sessionId":"<sid>","afterSeq":baselineSeq,"timeoutMs":25000,"maxMessages":50}}
       - 若 result.ok=false：按 error.code 处理（如 session/not-found / session/writer-held）
       - value.reason == "timeout"：继续（更新 afterSeq 为 value.state.cursor 可减少重复记录）
       - value.reason == "input-required"：显示“DSH 等待人工处理”，停止/提示（见 §4.6）
       - value.reason == "idle"：进入 6
   （App 需要总超时/用户停止；停止时调 session/cancel，见下）
6. 最终回答：从 value.output.records（newest-first）取最新 assistant/message 的
   event.data.message.content[] 中 type=="text" 的 text 拼接。
   建议再 POST /api/session/events（throughSeq=value.state.cursor, maxMessages≈20），
   过滤 event.seq > baselineSeq，查最后 turn/end.reason.kind；error/aborted/interrupted
   要给用户明确失败/中断提示，而不是成功。
7. 用户点“停止”：POST /api/session/cancel args {"request":{"sessionId":"<sid>"}}；
   然后继续 wait（直到 idle）并看 turn/end.reason.kind == "aborted"。
```

**PC 侧只读冒烟示例（拟执行，不现在跑；占位符务必替换；不要把真实 token/Cookie 贴到报告）**：

```bash
# 仅用于同机验证；Cookie jar 放临时目录并事后清理；不要在共享终端回显 token
BASE='http://10.157.48.182:3080'
TOKEN='<launch-token>'
# 1) 交换；不要 -L 自动跟随 302；-D - 仅在本机看 Set-Cookie，勿粘贴到外部
curl -sS -c "$TEMP/dsh.cookies" -D - -o /dev/null "$BASE/connect?token=$TOKEN&interactions=none"
# 期望：HTTP/1.1 302；Location: ./api/remote.mux；Set-Cookie: dsh-auth-...=v2....

# 2) 创建会话（cwd 替换成存在的绝对路径）
curl -sS -b "$TEMP/dsh.cookies" -H 'Content-Type: application/json' \
  -d '{"type":"client-request","rpcId":"11111111-1111-4111-8111-111111111111","method":"session/create","payload":{"args":{"request":{"cwd":"F:\\work\\OpenHarmony\\20261219\\OpenHarmony_ClawMate\\dsh-workspace"}}}}' \
  "$BASE/api/session/create"
# 期望 HTTP 200，JSON: {"type":"server-response","rpcId":"...","result":{"ok":true,"value":{"sessionId":"..."}}}

# 3) 列表（注意 _request）
curl -sS -b "$TEMP/dsh.cookies" -H 'Content-Type: application/json' \
  -d '{"type":"client-request","rpcId":"22222222-2222-4222-8222-222222222222","method":"session/list","payload":{"args":{"_request":{}}}}' \
  "$BASE/api/session/list"
```

> 用 `curl -c/-b` 时 Cookie 会写到临时文件；那是 bearer 凭证，测试后删除。也可以用 PowerShell `HttpWebRequest` + `AllowAutoRedirect=false` 在内存中取 `Set-Cookie`；不要把含 Cookie 的命令/输出写进仓库或报告。

---

## 5. 路线比较

### 5.1 路线 A：直接实现内置 Web / Connection RPC（推荐主线）

**做法**：另起 `dsh web` 绑 LAN IP → App 用 `/connect` 拿 API Cookie → 用纯 HTTP unary `session/*`（`create` / `prompt` / `wait` / `state` / `events` / `cancel` / `list`）→ 解析 `assistant/message`。

**优点**：

- **零插件、零安装、零 DSH 修改**；只用安装版已有的 `/connect` + `/api` 路径。  
- `operator-connect` 指南明确承认“非页面 Client”的 `/connect` + 生成 unary/raw stream 方法；不是 hack **[文档] `operator-connect/guide.md:10-18`**。  
- 纯 HTTP unary 不需要 WS/SSE；避开单 Socket 撤销、心跳、重连、`$events` 等复杂度。  
- 能拿到**最终回答**（`wait.output` + `assistant/message`）与**取消/错误**（`cancel` + `events`/`turn/end`）；会话可复用。  
- 与任务一完全解耦：不需要 Self-HDC/DeviceExecutor；App 只需新增 `DshClient`（可放在 `platform/` 新文件），不动 `HttpJson`、不动 `AgentRunner`、不动 `platform/hdc/**`。  
- 调试方便：PC 上 curl 就能验证整条链路，再到板上测 App。  

**缺点 / 风险**：

- 内部 Typert RPC 不是长期稳定公开 REST；字段只能按当前 0.3.0-rc.4 生成描述核对；升级要回归。  
- API Cookie 是 **owner 级**，等同于电脑 DSH 的高权限 bearer；必须保护 token/Cookie 与网络。  
- Desktop 当前实例拿不到 launch token；必须另起 web profile（PC 上多一个 Host 进程；占用端口/模型凭证；共享 `$DSH_HOME` 的会话 writer 需注意）。  
- `interactions=none` 不能回答审批/提问（需选无审批任务或调整权限——有风险）。  
- ArkTS 的 302/`Set-Cookie` 处理需实测；若 `@ohos.net.http` 自动跟随重定向，需要换实现（原始 HTTP/或采用 B 的 200+JSON 入口）。  
- **没有内置 SSE/流式 token**；只有长轮询（每个 `wait` 最多约 30s，App 自行循环；总耗时由 App 计时/取消）。  

**复杂度**：中低（1 个 `DshClient` 模块 + 设置 + 页面状态；约 200~400 行 ArkTS 取决于 UI）。  
**稳定性**：当前版本高（本机实测待做）；跨版本低（内部 RPC）。  

### 5.2 路线 B：很薄的 DSH Host 插件，注册手机专用认证 HTTP/SSE 入口

**结论：技术可行（源码层面确认），但需要额外开发、安装、测试；作为 A 的备选/加固路线。**

**为什么可行（源码依据）**：

- `SessionController` 是 Host Cordis 服务（`super(ctx,'sessionController',{namespace:'session'})`；`$PKG/dsh-api-session-controller/src/index.ts:81-120`），公开方法 `list/create/prompt/cancel/state/wait/events/follow/updateQueue/...` 就是 Remote 方法体（`src/index.ts:213-465`）。  
- **在 Remote 调用之外直接调用它们是受支持的“trusted in-process”用法**：`principalOf(this.ctx.invocation)` 在 `invocation` 为 `undefined` 时返回 `undefined`（视作 owner/内部调用）**[源码] `$PKG/dsh-typert-protocol/src/principal.ts:8-17`；`src/index.ts:228-274`**；`remoteAccess.allows(resource)` 在无 Remote invocation 时直接 `return true` **[源码] `$PKG/dsh-api-remote-access/src/index.ts:225-239`**。`prompt` 的 source 因此不带 `principal`（owner 语义）；`web/controller.ts:32-77` 的 `follow` 也不依赖 invocation。  
- `ctx.webServer.register` 可注册 `kind: 'exact'|'prefix'` 路由，handler 拥有完整响应生命周期（可 SSE），`auth` 可声明 `'anonymous'|'required'|'deny'` **[文档] `$DSH/docs/subsystems/web-server.md:16-59,421-511`**。  
- 插件可 `inject: ['webServer','sessionController']`；Host-only bundle **无需 npm 依赖/构建**（`dsh-doc` 的 `host-plugin.md:5-29,60-67`）；`engines.dsh: "^0.3.0-rc.4"`（`dsh-version.md:5-11`）可声明只支持当前版本。  
- 插件安装：作为 bundle 目录，通过 Plugins → Add plugin / `plugin_manager install_bundle` 安装到 `web` profile（本次**未安装**；按用户权限由用户/主 Agent 决定）。  

**设计要点（两个变体）**：

- **B1（最薄）**：插件挂在 `web` profile 已绑 LAN IP 的 `webServer` 上，注册 `prefix /clawmate/v1`、`auth:'anonymous'`，**插件自己校验 `Authorization: Bearer <phone-token>`**（常量时间比较）、自己限制 body 大小/字段。Host/Origin fence 仍会先跑（App 用绑定 IP+端口、不带 Origin 即可）；admin `/api` 仍存在但由 launch token/Cookie 保护。  
- **B2（隔离更好）**：`dsh web` 只绑 `127.0.0.1` 供 PC 管理；插件在 `apply` 里用 Node `http` 另开一个监听（如 `<LAN-IP>:3088`）仅提供手机入口。这样 **owner `/api` 根本不暴露在 LAN**，只有插件自己的窄接口。插件需自己拒绝通配地址、自己处理 TLS/防火墙；未实测。  
- **手机入口**（示意）：`POST /clawmate/v1/tasks`（`{prompt, sessionId?}`）→ 插件 `create`（仅首次）→ `prompt`；`GET /clawmate/v1/tasks/:sid/wait?afterSeq=`（或 SSE `/events`）→ `sessionController.wait`/`follow`；`POST /clawmate/v1/tasks/:sid/cancel` → `cancel`；`GET /clawmate/v1/sessions` → `list`。返回 App 友好的 `{ok, sessionId, reason, answer, error}` JSON（由插件从 `assistant/message`/`turn/end` 归一化）。  
- **SSE**：在 handler 中设置 `Content-Type: text/event-stream; charset=utf-8`、`Cache-Control: no-cache`、`Connection: keep-alive`，`res.flushHeaders()`，然后 `for await (const frame of ctx.sessionController.follow({address:{kind:'session',sessionId}, activate:true}, signal))` 写 `data: {...}\n\n`；`req/res` 关闭时 abort。WebServer 对 SSE 不做 gzip **[源码] `dsh-host-webserver/src/index.ts:322`**。  
- **审批/提问**：直接调用 `sessionController.prompt` 仍是 owner 消息，审批走同一 `user-approval`/`user-questions` 服务链；若希望 App 应答，需要插件额外注册 answerer（超出“薄”）；否则和 A 一样受限制。  

**概念草图（未安装、未运行；仅示意 API 用法）**：

```js
// package: @clawmate/dsh-phone-gateway (Host-only bundle; package.json 里 dsh.bundle.patch 指向 cordis.patch.yml)
// index.js — 仅用于评审，未在宿主中加载过
import { randomUUID, timingSafeEqual } from 'node:crypto'

export const name = 'clawmate-phone-gateway'
export const inject = ['webServer', 'sessionController'] // B2 只 inject sessionController

export function apply(ctx, config) {
  const expected = process.env.CLAWMATE_DSH_TOKEN ?? '' // 由用户在启动 web profile 前设置；不要写进仓库
  const okAuth = (req) => {
    const h = req.headers.authorization ?? ''
    const got = h.startsWith('Bearer ') ? h.slice(7) : ''
    const a = Buffer.from(got); const b = Buffer.from(expected)
    return expected.length > 0 && a.length === b.length && timingSafeEqual(a, b)
  }
  const json = (res, status, value) => {
    res.writeHead(status, { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' })
    res.end(JSON.stringify(value))
  }
  const readJson = async (req) => { /* 读 body，限制 ~1 MiB，JSON.parse；建议手写限流 */ }
  const signalOf = (res) => {
    const c = new AbortController()
    res.on('close', () => { if (!res.writableEnded) c.abort() })
    return c.signal
  }

  // B1: 复用 webServer；B2: 改用 node:http.createServer 并 listen(<LAN-IP>, <phonePort>)
  ctx.webServer.register({
    kind: 'prefix', path: '/clawmate/v1', auth: 'anonymous',
    async handler(req, res) {
      if (!okAuth(req)) return json(res, 401, { ok: false, error: 'unauthorized' })
      const url = new URL(req.url ?? '/', 'http://dsh.invalid')
      try {
        if (req.method === 'POST' && url.pathname === '/clawmate/v1/tasks') {
          const b = await readJson(req)
          // 生产应有：prompt 长度上限、cwd 白名单（固定专用目录）、sessionId 归属校验
          let sessionId = b.sessionId
          if (!sessionId) {
            const created = await ctx.sessionController.create({ cwd: config.workspace })
            sessionId = created.sessionId
          }
          const requestId = randomUUID()
          const signal = signalOf(res)
          await ctx.sessionController.prompt({
            requestId, sessionId, mode: 'queue',
            content: [{ type: 'text', text: b.prompt }],
          }, signal)
          return json(res, 200, { ok: true, sessionId, requestId })
        }
        if (req.method === 'POST' && url.pathname === '/clawmate/v1/wait') {
          const b = await readJson(req)
          const value = await ctx.sessionController.wait({
            sessionId: b.sessionId, afterSeq: b.afterSeq, timeoutMs: 25000, maxMessages: 50,
          }, signalOf(res))
          // 再调用 state/events 取 turn/end；把 answer 归一化后返回
          return json(res, 200, { ok: true, ...value })
        }
        if (req.method === 'POST' && url.pathname === '/clawmate/v1/cancel') {
          const b = await readJson(req)
          return json(res, 200, { ok: true, ...ctx.sessionController.cancel({ sessionId: b.sessionId }) })
        }
        return json(res, 404, { ok: false, error: 'not found' })
      } catch (e) {
        return json(res, 400, { ok: false, error: String(e?.message ?? e) }) // 不要泄露 token/Cookie
      }
    },
  })
}
```

**优点**：

- App 得到自己的窄接口、简单 JSON（200 响应），无需处理 `/connect` 302、Cookie 名、`_request` 等内部细节；可提供 SSE 实时增量。  
- 凭证可换成**手机专用 token**（不暴露 owner launch token/Cookie；token 可长效、可轮换、可多设备撤销）；若用 B2，owner `/api` 完全不上 LAN。  
- 可强制固定 cwd、session 归属、prompt 大小/速率、超时、只允许少量操作；可统一归一化最终答案/错误，App 更简单。  
- 与任务一独立：插件是 PC 侧单独包/目录（例如 `$REPO/dsh-gateway/`），不依赖也不改 `bridge/server.py` 或 `entry/src/main/ets/platform/hdc/**`；只在 App 侧加一个 DshClient/模式开关。  

**缺点 / 风险**：

- 需要写代码、按 DSH bundle 规范打包、安装到 profile；这超出本轮只读调研（未做）。  
- 依赖**内部服务** `ctx.sessionController` 的方法/类型；升级 DSH 可能破坏（虽可用 `engines.dsh` 限制版本，但仍要回归）。直接调用绕过 Gateway 的 access policy（因为无 Remote invocation，`allows` 默认 true），**插件必须自己承担授权/归属/范围限制**，写错等于把主人权限暴露给局域网。  
- 审批/用户提问不会因为插件存在就自动可答；要额外做 answerer 或沿用无审批策略。  
- 若 B1 共用 LAN 上的 webServer，DSH owner `/api` 仍暴露在该 LAN 端口上（虽有 token/Cookie）；B2 自建监听更隔离，但要自己处理 HTTP/TLS/防火墙/关闭清理。  
- 未实测：插件加载/`inject` 解析/SSE 心跳/Cookie 无关的 token 设计/进程退出清理；需要一轮真实开发验证。  

**复杂度**：中（B1 约 200~350 行；含 SSE/事件归一化/多会话/限流约 400~700 行）。  
**稳定性**：取决于插件作者；当前版本可行（源码），跨 DSH 版本同 A 风险。  

### 5.3 路线 C：官方 SDK / JSON-RPC / ACP / headless

| 方案 | 协议/传输 | 与 App 直连局域网？ | 关键限制 | 结论 |
|---|---|---|---|---|
| **官方 SDK（TypeScript `dsh-sdk-client` / Python `deepseek-harness-sdk`）** | JSON-RPC 2.0，**换行分隔的 byte stream（stdio）**；方法 `initialize`, `session/query`, `session/prompt`, `session/wait`, `session/resume`, `shutdown`；通知 `session.event`, `session.status`, `session.query.completed`；审批/提问为 server→client 请求；有 `session/wait` | **否**。需要电脑上再跑一个桥进程（spawn `dsh --profile sdk` 并转发 stdio）才能给 App 用；SDK 是给本机进程/CI/自动化用的 | **无 per-session close、无 prompt-cancel 方法**；**没有 per-prompt 结果**（`messageId` 只是入队收据）；协议自述 **pre-release、无版本协商、无兼容承诺**；`@deepseek-ai/dsh-sdk-client` 不在当前安装（仅 devDependency，目录未发现）；Python SDK 是独立 pip 包/独立 runtime wheel，本机未验证 | 若要“更官方稳定协议”可考虑自写桥（本质 C+relay）；对课程最小演示不划算；不推荐作 App 直连 |
| **ACP（`dsh --profile acp`）** | 标准 ACP JSON-RPC **stdio**（编辑器/自动化程序方向）；有 session create/resume/cancel 等 | **否**，同样要桥进程 | 为编辑器/ACP 客户端设计；不是局域网协议；需要额外桥与进程管理 | 不适用于本任务 |
| **headless（`dsh headless "…"`）** | 一次性命令行任务，打印结果后退出（`dsh --help` 示例） | **否**（本机 CLI）；每次起进程 | 无会话复用/交互/取消/流；需要自己包装子进程与解析输出 | 只适合作为 PC 侧“一次性任务”的兜底；不推荐 |

证据：`$PKG/dsh-sdk-protocol/README.md:30-63,82-85,144-146`；`$PKG/dsh-sdk-jsonrpc-server/README.md:12,28-30,77-79,237-241`；`$PKG/dsh-sdk-app/cordis.patch.yml:1-29`；`$DSH/docs/user/guide/python-sdk.md:7-13,42-44,94-119`；`$PKG/dsh-official-bundles/src/bundles.ts:15-20`；`$PKG/dsh-acp-app/README.md`（摘要：ACP stdio）；`dsh --help` 示例 **[实测]**。  
补充：`dsh-sdk-protocol` 的 README 说客户端是 `@deepseek-ai/dsh-sdk-client` 与 Python SDK；当前安装的 `@deepseek-ai` 包列表里**没有 `dsh-sdk-client`**（它是 `dsh` 的 devDependency，未随 Desktop runtime 安装）**[实测/目录清单]**；Python SDK 未安装/未验证。  

### 5.4 三条路线对比

| 维度 | A. 内置 Web/HTTP RPC | B. 薄 Host 插件（手机专用入口） | C. 官方 SDK / JSON-RPC（stdio） |
|---|---|---|---|
| 直接局域网直连 | **是**（web Host 绑 LAN IP；HTTP） | 是（插件自己的 HTTP/SSE；B1 或 B2） | 否（stdio，需要中继桥） |
| 额外安装/开发 | 无安装；App 客户端开发 | 插件开发 + 安装 + App 客户端（更薄的客户端） | SDK 桥 + 客户端；可能还要装 Python SDK |
| 认证粒度 | 进程 launch token → **owner 级** API Cookie | 自定义手机 token；可窄权限/会话/工作目录 | SDK 进程自身权限（通常本机） |
| 取消 | `session/cancel` 有 | 可转调 `sessionController.cancel` | SDK **无 cancel** |
| 最终结果 | `wait` + `assistant/message` + `events` 判 `turn/end` | 插件可归一化成简单 `answer`/`error` | `session.query.completed.finalResponse`/`session.wait` 等；靠事件/通知 |
| 流式 | WS `/api/remote.mux`（可选，复杂） | 插件可用 SSE（可做也可不做） | 通知流（stdio） |
| 与 Desktop 关系 | 另起 web Host；Desktop 保持原样 | 同左（插件装在 web profile） | 另起 sdk profile（与 Desktop 独立） |
| 与任务一独立性 | 高（不碰 HDC/bridge） | 高（独立包/进程；App 仅加 DshClient） | 高，但多一层桥 |
| 主要风险 | 内部 RPC 版本、owner 凭证、302/Cookie、审批 | 自己写的鉴权/范围若错=高危；内部服务 API；开发时间 | 无 cancel、无 per-prompt 结果、需要桥、pre-release |
| 本次调研结论 | **推荐先做** | **可行，作为加固/备选** | 不推荐直接做 App 接入 |

### 5.5 推荐路线与决策条件

- **先做 A（纯 HTTP unary）**：满足“App 下发任务 → 到 DSH → 最终结果回显 + 错误可诊断 + 可取消”的验收；无需向 profile 安装新插件。
- **何时转/加 B**：
  1. ArkTS 实测发现无法可靠处理 `/connect` 的 302 + `Set-Cookie`（例如 `@ohos.net.http` 强制跟随且拿不到中间 Cookie）；或  
  2. 不接受把 **owner 级** Cookie 放进 App（希望手机只有提示词/会话范围权限、独立可撤销 token）；或  
  3. 需要 App 友好的流式/事件（SSE）或稳定统一错误结构；或  
  4. Desktop 必须作为唯一后端（此时 B 插件可在 Desktop 的 Host 里加载？——本报告未验证 Desktop 加载第三方 Host 插件的行为；更稳妥仍是 web profile + 插件）。
- **不选 C** 作为 App 直连方案；除非决定写一个 PC 侧 SDK 桥（等于自己再做一个 B 的变体，且 SDK 无 cancel）。

---

## 6. 安全边界（lab 验收，不部署公网）

**威胁模型**：同一局域网（课程 WiFi / 热点）中的其他设备、被蹭网者、误配置的端口转发、App/PC 日志或截图的泄露。任务只要求 lab 验收，**不要把端口/凭证暴露到公网或不受信网络**。

1. **绝不暴露未认证接口**：  
   - 不要移除/禁用 `authentication-token`，不要设 `browserLogout: none`，不要把 `--auth` 之类不存在的“免认证”参数当真。  
   - 用绑定 IP + 端口 + 强 token；`--host 0.0.0.0` 已被 DSH 拒绝，这是保护不是限制。  
   - 不要把 `/api` 或 3080 直接映射到公网、校园出口或 `ngrok`/frp 等隧道；**本任务不需要**。  
2. **`--public-url` / `--trusted-host` 不是安全边界**：`public-url` 只是广告/打印；`trusted-host` 仅放宽 Host/Origin fence，不证明身份；fence 只防 DNS rebinding/跨站，不是 auth **[文档] `$PKG/dsh-client-connection/README.md:49`**。  
3. **明文 HTTP 的风险**：launch token 在 `/connect` URL 中、API Cookie 在 `Cookie` 头中；同一 WiFi 可被嗅探/ARP 欺骗；文档明确说明明文 HTTP 暴露 bearer Cookie **[文档] `$PKG/dsh-client-connection/README.md:83`、`$PKG/dsh-web-app/README.md:229`**。  
   - 优先：在可信隔离网络/手机热点上做 lab；或使用 `--tls-cert/--tls-key` + 覆盖 LAN IP 的证书（App 需信任该 CA/证书；自签在 ArkTS 上是否可配 `caPath`/信任需实测）。  
   - 若用 HTTPS 监听：Cookie 带 `Secure`；App 必须 https/wss；不要试图把 HTTP 签发的 Cookie 用于 HTTPS 或反之（Cookie 名/audience 含 scheme）。  
   - 反向代理终止 TLS 是另一选项（`--public-url https://...` + `--trusted-host`；代理必须保留 Host、剥离挂载前缀、转发 Upgrade、按文档改 Cookie scope/`Secure`）**[文档] `docs/user/guide/public-deployments.md:15-37`**；本 lab 不必要。  
4. **launch token / API Cookie / 手机 token 的安全处理**：  
   - 不写入源码、仓库、报告、截图、聊天、日志；不通过 `echo`、`console.log`、curl 的 `-v` 输出到共享终端。  
   - App：仅内存或应用私有加密存储；共享电脑建议每次输入；不放进 URL query（除了 `/connect` 一次性的 token，必须如此；且用 HTTPS 防嗅探）；不要在日志打印 `Set-Cookie`/`Cookie`/`Authorization`。  
   - PC：终端历史可能记录 token；从终端复制后清理历史/使用不记录的方式；不要用 `printUrl:false` 后又去日志里找 token。  
   - 轮换：Host 重启换 token；App 用新 token 重新 `/connect`；如发现泄漏，重启 Host（换 token；旧 API Peer 内存态失效）；手机专用 token（B）应可轮换/撤销。  
5. **owner 权限放大**：A 的 Cookie 可调用完整 owner API（读取会话、读写文件、触发 Agent 工具），仅按“有 token”的单一因子保护；**相当于给了 App 电脑 DSH 的控制权**。只在 lab 机、独立工作目录、非敏感数据上做；不要把真实个人账号/密钥/私有仓库放在同一环境；用隔离的 `$DSH_HOME` 或专用 Windows 用户可进一步降低影响（未实测）。  
6. **审批/沙箱策略**：默认 `workspace-write` + `ask` 是更安全的；**不要为了图省事在公共网络/有敏感数据的电脑上长期设 `DSH_PERMISSION_MODE=danger-full-access`**。如果只为 lab 演示选择 full access，需明确告知、使用一次性实验机/目录，并在演示后恢复。审批失败关闭（fail closed）是 DSH 的设计 **[文档] `$PKG/dsh-user-approval/README.md:61-63`**；不要尝试绕过审批。  
7. **网络面收敛**：  
   - Windows 防火墙入站规则只允许指定 TCP 端口（3080 或 3088），来源限定开发板 IP/本地子网；当前 WLAN 类别是 Public，默认可能阻止入站。  
   - 不开放 9366 给 LAN（Desktop 回环）；不关闭 Windows 防火墙；不需要时停掉 web Host。  
   - 电脑不连不可信公共 WiFi；尽量手机热点 + 固定 WPA2 密码，或用实验室隔离 VLAN。  
   - 不安装/加载来源不明的 DSH 插件；web profile 只带官方模板（本次不改 Desktop profile）。  
8. **若走路线 B**：  
   - **插件必须自己做认证**（`auth:'anonymous'` 只是“DSH 不验证”，不是“没有访问”）；使用 ≥256-bit 随机手机 token、常量时间比较、`Authorization: Bearer` 头（不要 query token）；必要时存 hash/可吊销。  
   - **不要做成通用 RPC 代理**；只允许白名单操作（创建/提示/等待/取消/列表）和固定工作目录；校验 `sessionId` 归属（只允许 App 创建的会话），限制 prompt 大小/并发/频率；错误不回显 token/内部路径。  
   - B2 自建监听需自行拒绝 `0.0.0.0`/`::`、绑定具体 LAN IP；只在 `ctx.effect` 生命周期内监听，卸载时关闭；不要与 DSH webServer 的 Host fence 混淆。  
   - 插件若共用 LAN 上的 webServer（B1），owner `/api` 仍暴露在 LAN（有 token 保护）；要最小暴露面就选 B2。  
9. **不输出真实凭证**：本报告及后续提交/截图/日志中只出现占位符；不要把真实 token/Cookie/手机 token 写进 `docs/`、`README`、`测试`、`git diff`。  

---

## 7. 最小实施步骤与实测清单

### 7.0 现在（只读/准备阶段）可以做的

- [x] 确认 DSH 版本、profile、监听、CLI、`/connect` 存在（本报告已完成，未发真实任务）。  
- [x] 确认 Desktop 无法 LAN、必须另起 web profile（源码+实测）。  
- [x] 从生成 descriptor 提取 `session/*` 的 args key，避免靠猜（尤其 `session/list` 的 `_request`）。  
- [ ] 与主 Agent / 用户确认：走 A 还是 A+B；是否接受 owner 级 Cookie；模型凭证/工作目录/审批策略。  
- [ ] 选定并创建 DSH 专用工作目录（例如 `$REPO\dsh-workspace`），不要用个人重要目录；确认磁盘/权限。  

### 7.1 电脑侧（需要用户/管理员操作；与板同一 WiFi 后）

1. **确认网络**：`ipconfig` 找当前 WLAN IPv4（本次为 `10.157.48.182/16`，Public）；确认开发板连同一个 WiFi/热点并拿到同网段地址；最好用一个能 ping/访问 PC 的方式验证。  
2. **防火墙**（管理员）：放行入站 TCP 3080（或自选端口），**限制 RemoteAddress**（开发板 IP 或本地子网）；不要对任意来源开放。当前 WLAN 为 Public，Windows 默认可能拦截私有入站；可临时把该 WiFi 设为专用网络（需谨慎），但规则限定来源更稳。  
3. **模型凭证**：确认 `web` profile 能调用模型：可在 PC 浏览器打开 web UI（`http://<LAN-IP>:3080/?token=<token>`）→ Settings → Models 看/配置；或设置 `DEEPSEEK_API_KEY` 环境变量后再启动。**本机当前进程环境没有 `DEEPSEEK_API_KEY`；Desktop 用的是 `llm-pi-ai` 的 `deepseek` 路由 + `DEEPSEEK_API_KEY` 引用（未验证 web profile 是否复用账户/凭据）。**  
4. **启动 web Host**：  
   ```powershell
   cd F:\work\OpenHarmony\20261219\OpenHarmony_ClawMate   # 或专用工作目录；它决定默认 cwd/sandbox root
   & 'D:\deepseek\resources\runtime\cli\bin\dsh.cmd' web --host 10.157.48.182 --port 3080 --no-open
   ```  
   - 记下终端打印的 `dsh web: http://10.157.48.182:3080/?token=<...>`；只把 token 填入 App 本地配置（不要贴聊天/报告）。  
   - 若 3080 被占用：换 `--port 3088` 等，并相应更新防火墙规则/App baseUrl。  
   - 让电脑保持开机、不睡眠；不要启动第二个绑同一 IP:port 的 Host；不要同时让 Desktop 操作同一个 session。  
5. **可选的权限策略**：先用默认 `workspace-write` + `ask` 测试；若任务需要审批而卡住，再决定是否在**实验环境**使用 `DSH_PERMISSION_MODE=danger-full-access`（警告见 §6）或在 Web UI 切到 Full access。记录你的选择与风险。  
6. **保留/清理**：演示结束后停止 Host；删除临时 Cookie jar/含 token 的临时文件；不要把 token 写入 `.ps1`/`.cmd`/仓库。  

### 7.2 PC 侧 curl/脚本冒烟（不经过 App；按 §4.7）

按顺序验证并记录结果（不要贴真实凭证）：

| 步骤 | 期望 | 失败时看 |
|---|---|---|
| `GET /connect?token=<token>&interactions=none`（不跟随 302） | `302`，`Location: ./api/remote.mux`，`Set-Cookie: dsh-auth-...` | 401=token 错/过期/旧 Host；400=重复/错误 interactions；连不上=地址/端口/防火墙 |
| 同一 Cookie `POST /api/session/list`（`_request:{}`） | HTTP 200，`result.ok:true`，`items` 数组 | 401=Cookie 没带/过期/authority 不一致；403=Host/Origin；200+`gateway/arguments-invalid`=args key 错（是否漏了 `_request`） |
| `POST /api/session/create`（带 cwd） | 200 `result.ok:true`，`sessionId` | `session/conflict`/workspace 错误：cwd 不存在或跨 workspace；`session/writer-held`：被 Desktop 持有 |
| `POST /api/session/prompt`（短 prompt，例如“只回复 DSH_OK，不要用工具”） | 200 `accepted:true` | `session/not-found`：先 create/换正确 id；`gateway/arguments-invalid`：字段名/必填；`session/model-unavailable`：模型凭证/路由 |
| `POST /api/session/wait`（afterSeq=baseline, timeoutMs=25000） | 最终 `reason:'idle'`，`output.records` 有 assistant/message；文本含 DSH_OK | `reason:'input-required'`→审批/提问；`reason:'timeout'`→继续；无 records/空→看 `events` 的 `turn/end`、模型错误 |
| `POST /api/session/events`（throughSeq=cursor） | 看到 `turn/end.reason.kind:'completed'`（成功） | `error`/`aborted`/`interrupted` 要作为失败/中断展示 |
| `POST /api/session/cancel`（另一个长任务运行中） | `accepted:true`；随后 wait 最终 idle，events 的 turn/end 为 aborted | 冷会话 `session/not-found`（先 resume/无需取消）；取消后仍用旧 requestId 重发会幂等 |
| 错误凭证/错误 Host 测试 | 无效 token → 401；改 Host（如 `localhost` 但未 trusted）→ 403；停 Host → 连接错误；错误 JSON key → 200 `result.ok:false` | 记录状态码与 error.code，不打印 Cookie/token |

### 7.3 App 侧最小改动（建议与任务一严格分开）

- **新增** `entry/src/main/ets/platform/DshClient.ets`（或类似）：封装 `connectToken()`、`postRpc<T>()`、`createSession()`、`prompt()`、`wait()`、`cancel()`、`events()`；不修改现有 `HttpJson.ets`（Task1 的模型请求）与 `platform/hdc/**`（Task1）。  
- **配置**：设置页加 `DSH baseUrl`（如 `http://<LAN-IP>:3080`）、`launch token`（本地、仅内存/私有存储）；建议再加“固定 cwd/会话 id/总超时/权限提示”；不要写死在源码/`TeacherDefaults.ets` 中。  
- **UI/模式**：保留任务一原有“本地 Agent/设备操作”模式；新增一个独立的 “DSH” 模式或“发送到 DSH”开关；DSH 模式只负责发送任务与展示 DSH 最终回答/错误；不要改 `AgentRunner`/`DeviceExecutor` 的既有流程。  
- **HTTP 细节**：  
  - `GET /connect` 需**禁止自动重定向**并读 `Set-Cookie`；确认 `@ohos.net.http` 行为（见 §8 #1）。若默认自动跟随：方案① 用 `@ohos.net.socket` 手写一次 HTTP/1.1 请求（只用于 `/connect` 拿 302 头，复杂）；方案② 转 B（插件返回 200 JSON + 自己的 token，不经过 302/Cookie）。  
  - 解析 `Set-Cookie`：只取 `dsh-auth-...=v2....` 的 `name=value`（到第一个 `;`）；保存；后续所有请求加 `Cookie` 头（不要加 `Bearer`—DSH 不接受）。  
  - `POST` 需 `Content-Type: application/json`；body 即 §3.2 envelope；`rpcId` 唯一；校验响应 `rpcId` 与 `result.ok`；设置 `readTimeout` > `timeoutMs` + 余量（`wait` 25s 则至少 35s），总任务超时/用户取消由 App 的 RunScope 控制（现有 `RunScope` 可复用）。  
  - 网络错误/401/403/`result.ok:false` 分类提示；不要显示假成功；捕获 `error.code`（如 `session/writer-held`、`session/wait-timeout`、`gateway/arguments-invalid`）显示可读原因。  
  - 关闭/取消时：中止当前 HTTP（`request.destroy()` 或 abort），并调用 `session/cancel`；等待最终状态，丢弃迟到响应（参考现有 `RunScope` 模式）。  
- **不破坏任务一**：不要全局替换 `HttpJson.requestJson` 的语义；DSH 用单独模块/设置；`bridge/server.py`、`platform/hdc/**` 不需要改动。  

### 7.4 板端实测清单（等电脑与板同一 WiFi）

- [ ] 板子能访问 PC 的 `<LAN-IP>:<port>`（先由 PC/板端网络工具确认；注意板子上的 `127.0.0.1` 是板子自己）。  
- [ ] App 用真实 token 成功完成 `/connect`（或确认 302/Cookie 处理问题并切换到 B）。  
- [ ] App 首次发送 → `session/create` → `prompt` → `wait` 得到最终中文/英文回答，界面显示内容与 PC 侧/日志一致（“内容与远端一致”）。  
- [ ] 复用同一 `sessionId` 再发一条任务（验证不重复 create、对话延续）。  
- [ ] 取消一个长任务：UI 显示已停止，DSH 侧 `turn/end` 为 aborted；迟到响应不显示为成功；Task1 的设备操作仍可用。  
- [ ] 无效 token：明确 401 提示，不发送任务、无假成功。  
- [ ] 错误 baseUrl/端口 / 关掉 Host：明确连接失败提示。  
- [ ] 中途断网/切 WiFi：报错可重试；重试后能恢复（同 requestId、wait afterSeq）。  
- [ ] 重启 web Host：确认旧 Cookie 401、需要新 token；App 提示用户更新；重连后可继续。  
- [ ] 若使用 TLS：ArkTS 对自签/局域网证书的信任与 Cookie `Secure` 实测（本报告未验证）。  
- [ ] 记录：设备 IP、PC IP、端口、DSH 版本、profile、错误码/恢复行为；**不记录 token/Cookie/密钥**。  

### 7.5 可选路线 B 的最小步骤（只有决定走 B 才做）

1. 建独立包目录（如 `$REPO/dsh-gateway/`，与 `bridge/server.py`、`platform/hdc/**` 完全分开）：`package.json`（Host-only，`dsh.bundle.patch`，`engines.dsh: "^0.3.0-rc.4"`）、`cordis.patch.yml`（`insert` 一行插件）、`index.js`（`inject: ['webServer','sessionController']`；B2 则自建 `node:http`）。  
2. 实现：手机 token 鉴权、`/clawmate/v1/tasks`、`wait`、`cancel`、`sessions`；固定 cwd 白名单；sessionId 归属校验；prompt 大小/并发/时限；归一化 `answer`/`error`；错误不泄露内部细节。  
3. 通过 Plugins → Add plugin / `plugin_manager install_bundle` 安装到 **web profile**（不要装到 Desktop profile）；按 `dsh-doc` 指南校验 `application` 结果、`Config.listConfigs` 中激活；用户确认后运行。  
4. 用 curl/PC 验证插件（不需要 `/connect`/Cookie；只带手机 token），再改 App `DshClient` 调插件接口；保留任务一不变。  
5. 安全复核：B1 是否暴露 owner `/api`；B2 监听地址/防火墙/TLS；token 轮换；插件卸载关闭监听。  
> 本轮**没有**创建该包/安装/运行；以上仅为可执行的下一步设计。  

---

## 8. 关键未决问题（按优先级；需实测/需用户决定）

1. **ArkTS `@ohos.net.http` 对 `/connect` 302 + `Set-Cookie` 的行为**（最高优先级）：是否自动跟随？能否拿到 302 的 `Set-Cookie`？`response.header` 中 `set-cookie` 的形态（string / string[]）？若不能：用 socket 手写或转 B。  
2. **web profile 实际能跑通模型**：本机当前进程无 `DEEPSEEK_API_KEY`；web profile 默认 `deepseek-official/deepseek-flash` 是否能用现有凭据/账户登录？需要用户配置/验证（先发“只回复 OK”）。  
3. **`interactions=none` + 默认 `workspace-write`/`ask` 的真实表现**：选一个不需要审批的任务是否可以顺利结束？如果触发审批，tool 结果是否 fail closed 并由模型收尾？用户提问是否 `input-required`？需要一次真实任务观察；据此选任务/权限策略。  
4. **最终回答/失败判定**：`session.wait` 只给 `assistant/message`；真实一轮可能有多个 assistant/message（含 tool-call 中间消息、`interrupted`）。需实测确认“取最新 text 块”的规则 + 用 `session/events` 的 `turn/end.reason.kind` 判定成功/错误/取消；`events` 窗口是否总能包含所需 `turn/end`（`maxMessages` 预算）。  
5. **Windows 防火墙/网络可达**：当前 WLAN Public、10.157.48.182/16；需管理员放行且开发板同网段可达；DHCP 换 IP 后 Cookie/配置失效；板子能否访问 3080 未知。  
6. **与 Desktop 共享 `$DSH_HOME` 的冲突**：web Host 与 Desktop 同时运行，同一 session 是否 `session/writer-held`；App 是否应使用独立 `$DSH_HOME`（会失去共享凭证）或仅新建会话；需实测。  
7. **Host 重启/凭证失效后的恢复**：旧 Cookie 401、旧 token 失效（源码推得）；App 重启后从持久化 session 恢复的流程（`wait` on cold session 是否返回历史 assistant 输出）；实际 `session/wait` 冷会话行为需测。  
8. **API Cookie 的设备登出/撤销**：源码未见 API Peer 纳入 Device Hub 撤销；需实测 UI 登出后 API Cookie 是否仍有效（预期仍有效）；据此向用户说明“撤销 = 重启 Host/等过期”。  
9. **Route B 可行性细节**（若选 B）：插件实际加载/`inject`/配置校验/SSE 心跳/断开清理；`ctx.sessionController.prompt` 在无 invocation 下的 source/审批行为；`engines.dsh` 校验；安装流程与 HMR；安全审查。均未实现/未测。  
10. **TLS 自签证书在 ArkTS 上的信任**：若不用可信 CA/手机热点，明文 HTTP 的凭证暴露风险是否可接受；`caPath`/证书固定/`Secure` Cookie 的实际支持需测。  
11. **`--host` 绑定后的打印 URL/QR/`loginUrl` 与实际 authority**：打印 URL 是否就是 `http://<LAN-IP>:3080/`；若设 `--public-url`/`--trusted-host` 是否有端口/主机名差异；未实测。  
12. **模型/会话行为之外的 DSH 兼容性**：0.3.0-rc.4 的生成 descriptor 与升级后的差异；建议固定版本；升级后重跑本报告 §3.3 的契约核对。  

---

## 9. 证据索引（关键文件 → 支撑结论）

> 所有源码/文档均位于安装版 ASAR；用 `read` 工具或 Electron Node 读取。行号来自本次阅读；可能因文件显示换行略有 ±1 行。`[实测]` 见 §1.1。  

### 9.1 启动/监听/Desktop

| 支撑结论 | 位置 |
|---|---|
| Desktop Host 固定 `--host 127.0.0.1 --port 0`；ready URL 固定回环 | `$PKG/dsh-desktop-host/lib/index.js:709-746, 888` |
| Desktop 主进程要求 Host URL 为 `http://127.0.0.1:<port>/`；子进程 stdout pipe | `$APP/lib/main.js:17803-17810, 17932-17946, 17958` |
| Desktop 私有 Cookie `dsh-desktop-session` 机制 | `$PKG/dsh-host-authentication-desktop/README.md:12,28-46`；`$APP/lib/main.js:17660-17694` |
| web profile 组成（base + web-app）；自动初始化 | `$PKG/dsh-official-bundles/src/bundles.ts:11-20`；`$PKG/dsh-official-bundles/README.md:29-31` |
| `web` 命令行选项/校验/帮助示例 | `$PKG/dsh-web-app/src/startup.ts:59-122`；`$DSH/README.md:20-28`；`dsh --help` **[实测]** |
| `host` 具体地址/通配拒绝/明文警告/TLS/默认端口 | `$DSH/docs/subsystems/web-server.md:67-114,114,120-122`；`$PKG/dsh-web-app/README.md:73-93,228-233` |
| `--public-url` / `--trusted-host` / 反代要求 / 端口限制 | `$DSH/docs/user/guide/public-deployments.md:5-37`；`$PKG/dsh-client-connection/README.md:49` |
| web bundle 的 webserver/web-runtime/connection/token/session-controller 行 | `$PKG/dsh-web-app/cordis.patch.yml:128-130,202-226,265-275` |
| session 存储共享、权限默认、模型路由 | `$PKG/dsh-base/cordis.patch.yml:90-98,142-145,262-295,569-576`；`$HOME\profiles\desktop\cordis.patch.yml:27-32,51-56` |
| Desktop profile bundles + 未覆盖 webserver | `$HOME\profiles\desktop\package.json:14-22`；`cordis.patch.yml` 全文（60 行） |

### 9.2 认证

| 支撑结论 | 位置 |
|---|---|
| Token Provider 职责、launch URL、`/connect`、Cookie 属性、30 天、平台登出限制 | `$PKG/dsh-host-authentication-token/README.md:12,29-53,59-61,84,99-103` |
| launch token 生成/生命周期/拼 URL | `$PKG/dsh-host-authentication-token/src/browser-auth.ts:114-120,333-349,383-387` |
| `/connect` 精确行为、302 Location、Set-Cookie、interactions | `browser-auth.ts:484-518`；`src/index.ts:107-124` |
| Cookie 名 / 属性 / v2 判定 / authority | `browser-auth.ts:18-24,151-161,189-191,247-256,564-581` |
| API Peer Map / 单 Socket / 409 / 关闭撤销 / 清空 | `src/index.ts:50,77-87,107-124,125-198`；`README.md:48-50,84` |
| `operator-connect` 官方指引（手动重定向、生命周期 WS、重连） | `$DSH/docs/upgrade-guide/v0.2.1-alpha.2/operator-connect/guide.md:10-18` |
| `loginUrl()` owner-only Remote；Desktop 窗口无 Remote connection 设置 | `$DSH/docs/subsystems/web-server.md:369-373`；`$PKG/dsh-client-remote-connection/README.md:27,43` |
| `DSH_WEB_URL`/模型上下文不含 token | `$PKG/dsh-web-app/README.md:93,125`；**[实测]** query 空 |
| 未认证 401（`/`、`/connect`、`/api`） | 本机 HttpWebRequest **[实测]**（§1.1） |

### 9.3 RPC / 协议 / 会话

| 支撑结论 | 位置 |
|---|---|
| 无公开 REST；Typert RPC 定位；`/api` 端点、payload、错误 envelope | `$DSH/docs/api-gateway.md:1-5,58-60,124-134,164-166`；`$PKG/dsh-client-connection/src/client/rpc.ts:34-67,138-167`；`src/rpc-host.ts:237-326`；`$PKG/dsh-api-gateway/src/index.ts:1238-1260,1613-1635`；`src/client/index.ts:460-547` |
| 会话方法列表与 args 名（含 `session/list` 的 `_request`） | `$PKG/dsh-api-session-controller/lib/typert.remote-client.js`（`'session/...'` 各块；本报告 §3.3 由脚本提取）；源码 `src/index.ts:213-465`；类型 `src/types.ts` |
| `session/create` 语义（blank 复用 / 已开始不覆盖 / cwd/workspace 互斥） | `src/commands.ts:119-158`；`README.md:50-56`；`types.ts:210-228` |
| `session/prompt` 接受/幂等/queue vs steer / 仅入队确认 | `src/index.ts:281-306`；`src/commands.ts:346-414`；`types.ts:268-282`；`README.md:32,66-67`；`$PKG/dsh-agent-loop/src/agent.ts:168-180,232-254` |
| `session/wait` 语义/默认 30s/afterSeq/maxMessages/仅 assistant/newest-first | `src/state/controller.ts:18,56-122,192-208`；`src/history/controller.ts:120-146`；`src/history.ts:26,132-167`；`types.ts:544-582` |
| `session/events` 时间升序页、cut、turn/end 判断 | `src/index.ts:356-359`；`src/history.ts:132-167`；`src/history/controller.ts:38,222-230` |
| `assistant/message` 数据形状 / 文本块 / interrupted；turn/end 原因 | `$PKG/dsh-session/src/types.ts:201-230,289-298,341-355`；`$PKG/dsh-llm/src/message.ts:164-182`；`$PKG/dsh-llm/src/types.ts:69-74,112-121` |
| `session/cancel` 语义（keepInbox / live agent / not-found） | `src/commands.ts:554-568`；`$PKG/dsh-agent-loop/src/agent.ts:189-199`；`types.ts:310-318` |
| `interactions=none` 限制；`$events` 需 answer；审批 fail closed | `$PKG/dsh-api-gateway/src/index.ts:474-500,1219-1223`；`operator-connect/guide.md:10-18`；`$PKG/dsh-user-approval/README.md:61-63`；`src/index.ts:226-231,307-320` |
| 默认权限 preset / `DSH_PERMISSION_MODE` / approval | `$PKG/dsh-base/cordis.patch.yml:262-295`；`$PKG/dsh-permission-presets/README.md:30-64` |
| WS mux 帧格式、端点、`follow` snapshot | `$PKG/dsh-api-gateway/src/stream-protocol.ts:8-18,235-315`；`src/index.ts:265-280,502-519`；`$PKG/dsh-api-session-controller/src/types.ts:488-500` |
| 无内置 SSE（会话流是 WS）；自定义路由可 SSE | `$PKG/dsh-host-webserver/src/index.ts:121,322`；`$DSH/docs/subsystems/web-server.md:22,120-122`；本报告源码搜索 |

### 9.4 路线 B / C

| 支撑结论 | 位置 |
|---|---|
| `SessionController` 是 Host 服务；公开方法；无 invocation 时 `principalOf` undefined；`allows` 放行；`follow` 不依赖 invocation | `$PKG/dsh-api-session-controller/src/index.ts:81-120,213-465`；`$PKG/dsh-typert-protocol/src/principal.ts:8-17`；`$PKG/dsh-typert-protocol/src/index.ts:228-274`；`$PKG/dsh-api-remote-access/src/index.ts:225-239`；`$PKG/dsh-api-session-controller/src/web/controller.ts:32-77` |
| WebServer 路由/handler 生命周期/SSE/anonymous | `$DSH/docs/subsystems/web-server.md:16-59,421-511`；`$PKG/dsh-host-webserver/src/index.ts:121,322` |
| Host-only bundle manifest / patch / inject / engines.dsh / 安装流程 | `$DSH/../dsh-agent-preset/skills/dsh-doc/references/host-plugin.md:5-29,60-67`（即 `$PKG/dsh-agent-preset/skills/dsh-doc/references/...`）；`plugin-development.md:3-5`；`dsh-version.md:5-11` |
| SDK 协议 stdio / 方法 / 限制 / 无 cancel | `$PKG/dsh-sdk-protocol/README.md:30-63,82-85,144-146`；`$PKG/dsh-sdk-jsonrpc-server/README.md:12,28-30,77-79,237-241` |
| SDK profile 组成；Python SDK 独立发行 | `$PKG/dsh-official-bundles/src/bundles.ts:15-20`；`$DSH/docs/user/guide/python-sdk.md:7-13,42-44,94-119` |
| `dsh-sdk-client` 未安装（目录清单无此包） | `$PKG` 目录清单 **[实测]**；`$DSH/package.json:136-185`（devDependencies） |
| ACP 是 stdio JSON-RPC | `$PKG/dsh-acp-app/README.md`；`$PKG/dsh-acp/README.md`（摘录：stdio server / ACP） |

---

## 10. 附：可直接抄用的最小请求示例（占位符）

> 不要对真实环境直接粘贴包含真实 token 的命令到共享终端/文档；以下 `<...>` 全部替换。请求/响应均为 §3.2 的 envelope。  

**创建会话**

```json
{"type":"client-request","rpcId":"<uuid-1>","method":"session/create","payload":{"args":{"request":{"cwd":"<existing-absolute-dir>"}}}}
```

响应（示意；`value` 最少含 `sessionId`）：

```json
{"type":"server-response","rpcId":"<uuid-1>","result":{"ok":true,"value":{"sessionId":"<sid>","agentPreset":"standard"}}}
```

**发消息**

```json
{"type":"client-request","rpcId":"<uuid-2>","method":"session/prompt","payload":{"args":{"request":{"requestId":"<uuid-req>","sessionId":"<sid>","mode":"queue","content":[{"type":"text","text":"请只回复 DSH_OK，不要调用工具。"}]}}}}
```

响应：

```json
{"type":"server-response","rpcId":"<uuid-2>","result":{"ok":true,"value":{"accepted":true}}}
```

**等待（20s 长轮询）**

```json
{"type":"client-request","rpcId":"<uuid-3>","method":"session/wait","payload":{"args":{"request":{"sessionId":"<sid>","afterSeq":-1,"timeoutMs":20000,"maxMessages":50}}}}
```

响应 value（示意；`records[0].event` 的 `data.message.content` 提取 text）：

```json
{"type":"server-response","rpcId":"<uuid-3>","result":{"ok":true,"value":{
  "reason":"idle",
  "state":{"cursor":7,"active":true,"running":false,"queue":null,"pendingInput":[]},
  "output":{"records":[{"type":"event","event":{"type":"assistant/message","seq":6,"time":0,"data":{"turn":1,"step":1,"message":{"role":"assistant","content":[{"type":"text","text":"DSH_OK"}],"id":"<mid>","source":{"kind":"model"}},"stream":[]}}}],"truncated":false}
}}}
```

**查看状态（判断失败/取消）**

```json
{"type":"client-request","rpcId":"<uuid-4>","method":"session/events","payload":{"args":{"request":{"address":{"kind":"session","sessionId":"<sid>"},"throughSeq":7,"maxMessages":20}}}}
```

在 `value.records`（时间升序）中找 `event.seq > baselineSeq` 的最后 `turn/end`，看 `event.data.reason.kind`。

**取消**

```json
{"type":"client-request","rpcId":"<uuid-5>","method":"session/cancel","payload":{"args":{"request":{"sessionId":"<sid>"}}}}
```

**列表（注意 `_request`）**

```json
{"type":"client-request","rpcId":"<uuid-6>","method":"session/list","payload":{"args":{"_request":{}}}}
```

---

## 11. 一句话交给主 Agent

> 推荐先用 **A：另起 `dsh web --host <LAN-IP> --port 3080 --no-open`，App 用 `GET /connect?token=...&interactions=none` 取 API Cookie，再走纯 HTTP `POST /api/session/{create,prompt,wait,state,events,cancel}`（无 WS/SSE/插件）**；不要把 Desktop 的 127.0.0.1:9366 当入口。B（薄 Host 插件 + 手机 token + HTTP/SSE）源码层面可行、作为加固备选，但需额外开发/安装/实测。C（官方 SDK/ACP）是 stdio JSON-RPC，不可直接局域网连接；SDK 无 cancel。关键待实测：ArkTS `/connect` 302+Set-Cookie、web profile 模型凭证、`interactions=none` 的审批表现、真实 `assistant/message`/`turn/end` 判定、防火墙/同 WiFi 可达、共享 `$DSH_HOME` 的 writer 冲突。**不要保存/输出任何真实 token、Cookie、key；不要把 3080 暴露到公网/不受信网络。**
