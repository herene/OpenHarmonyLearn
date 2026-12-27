# Self-HDC 协议模块（App 内直连板端 `hdcd` 127.0.0.1:8710）

本目录实现 OpenHarmony 开发板上的 **设备端 `hdcd` 二进制协议客户端**，供 `OpenHarmonySelfHdcExecutor`
在 App 内通过 `@ohos.net.socket` TCPSocket 直连本机 `127.0.0.1:8710`，**不是** HTTP、不是电脑侧 hdc server、
不是明文 shell socket。已对课程真实设备完成线协议联调（见「实测记录」）。

> 结论先行：课程设备（SysLong RoboPi / OpenHarmony 6.1.0.35 / root）`const.hdc.secure=0`，
> `hdcd` 走 **无认证** 分支，握手直接返回 `authType=AUTH_OK(4)` + `daemonauthstatus=SUCCESS`。
> 本客户端只实现这条实际路径；如果设备要求 PUBLICKEY/SIGNATURE/TLS-PSK 认证，会明确抛
> `HDC_AUTH_REQUIRED` / `HDC_AUTH_FAILED`，**不绕过、不伪造、不假成功**。
> 协议本身不传 shell 退出码；本客户端通过命令包裹 + 随机哨兵恢复 `$?`，并区分 `exitCodeKnown=false`。

---

## 1. 文件清单

| 文件 | 作用 | 依赖 |
| --- | --- | --- |
| `HdcError.ets` | `HdcError` / `HdcErrorCode` 稳定错误码 | 无 |
| `HdcProtocol.ets` | 常量、protobuf 线格式、UTF-8、字符串 TLV、帧编解码（拆包/粘包/校验）、握手编解码、checksum | 仅 `HdcError` |
| `HdcTransport.ets` | `HdcTransport` / `HdcTransportFactory` 接口（可注入 fake） | 无 |
| `HdcShellClient.ets` | 连接/握手/认证判定、shell 通道（1001）、输出/通知/结束帧、退出码哨兵、超时/取消/重连 | 仅纯逻辑模块 |
| `HdcTcpTransport.ets` | 唯一依赖 `@kit.NetworkKit`（`@ohos.net.socket`）的 TCPSocket 适配层 | `@kit.NetworkKit` |
| `HdcSelfHdc.ets` | 集成入口：`createHdcSelfHdcClient()` / `runHdcShellOnce()` | 上述模块 |
| `index.ets` | 公共导出 barrel | 全部（会间接加载 `@kit.NetworkKit`） |
| `../../../tests/hdc.test.cjs` | 38 条纯逻辑测试（Node `node:test`，不加载 SDK、不联网、不需设备） | `tests/loader.cjs` |
| `../../../tests/hdc.live.cjs` | 真机协议联调脚本（Node `net` transport，加载 App 同一份协议/会话代码；**非默认测试**） | fport + 真机 |

---

## 2. 协议依据（官方公开源码）

主依据是 **`OpenHarmony-v6.1-Release` tag**：其 `HDC_VERSION_NUMBER = 0x30200200` 解码为
`Ver: 3.2.0c`，与设备 `hdcd -v` 完全一致。2026-12-19 经 jsDelivr 镜像读取（GitHub 源站不可达时使用），
同时对照了 `master`（`0x30200600` → `Ver: 3.2.0g`）确认线格式未变。

仓库：<https://github.com/openharmony/developtools_hdc>（镜像 <https://gitee.com/openharmony/developtools_hdc>）
Tag：<https://github.com/openharmony/developtools_hdc/tree/OpenHarmony-v6.1-Release>

| 结论 | 源码位置（`OpenHarmony-v6.1-Release`） |
| --- | --- |
| `HDC_VERSION_NUMBER=0x30200200`、`VER_PROTOCOL=1`、`ENABLE_IO_CHECKSUM=false`、`HANDSHAKE_MESSAGE="OHOS HDC"`、`PACKET_FLAG="HW"`、`DEFAULT_PORT=8710` | [`src/common/define.h` L36, L80, L128, L151-153](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/common/define.h#L36) |
| `SessionHandShake { banner; authType; sessionId; connectKey; buf; version }`；`AuthType` 枚举 `NONE=0,TOKEN=1,SIGNATURE=2,PUBLICKEY=3,OK=4,FAIL=5,SSL_TLS_PSK=6` | [`src/common/session.h` L27-35](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/common/session.h#L27) |
| `PayloadProtect { uint32 channelId; uint32 commandFlag; uint8 checkSum; uint8 vCode; }`（vCode 固定 `0x09`） | [`src/common/session.h` L56-61, L240](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/common/session.h#L56) |
| `PayloadHead { flag[2]; reserve[2]; protocolVer; uint16 headSize; uint32 dataSize; } __attribute__((packed))` = 11 字节 | [`src/common/session.h` L152-158](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/common/session.h#L152) |
| 结构使用 protobuf 线格式：`SessionHandShake` 字段 1..6 = banner/authType/sessionId/connectKey/buf/version；`PayloadProtect` 字段 1..4 = channelId/commandFlag/checkSum/vCode | [`src/common/serial_struct.h` L78-98](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/common/serial_struct.h#L78)、[`src/common/serial_struct_define.h`](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/common/serial_struct_define.h)（`Writer`/`Reader`/`Serializer::Serialize/Parse`） |
| 组帧：`flag="HW"`、`protocolVer=1`、`headSize=htons(protect.size)`、`dataSize=htonl(payload.size)`，payload 紧随 protect；校验和仅在 `ENABLE_IO_CHECKSUM && checkSum!=0` 时比对（`CalcCheckSum` = 逐字节和低 8 位） | [`src/common/session.cpp` L969-1038 `Send`, L1040-1063 `DecryptPayload`](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/common/session.cpp#L969) |
| 收帧：先校验 magic，再以 `headSize+dataSize` 等齐整帧；`OnRead` 返回 0 表示半包；`headSize+dataSize==0` 或 `>INT_MAX` 拒绝 | [`src/common/session.cpp` L1065-1094 `OnRead`](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/common/session.cpp#L1065) |
| 命令字：`KERNEL_HANDSHAKE=1`, `KERNEL_CHANNEL_CLOSE=2`, `KERNEL_ECHO=8`, `KERNEL_ECHO_RAW=10`, `UNITY_EXECUTE=1001`, `SHELL_INIT=2000`, `SHELL_DATA=2001` | [`src/common/define_enum.h` L135-172](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/common/define_enum.h#L135) |
| 认证开关：`authEnable = GetAuthByPassValue()`；`const.hdc.secure != "1"` → “Authentication is not required in root mode” → `false`；`!connectstatus && !authEnable` → 更新 AUTH_OK 并 `SendAuthOkMsg` | [`src/daemon/daemon.cpp` L120-165](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/daemon/daemon.cpp#L120), [L215](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/daemon/daemon.cpp#L215), [L791-838](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/daemon/daemon.cpp#L791) |
| 客户端发 `authType=AUTH_NONE`；认证开启时 daemon 首回 `AUTH_PUBLICKEY`（并带 `authtype` TLV），随后 host 才回公钥/签名/PSK；失败时仍发 `AUTH_OK`，但 TLV `daemonauthstatus=DAEMON_UNAUTH` + `emgmsg` | [`src/daemon/daemon.cpp` L943-993 `DaemonSessionHandshake`](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/daemon/daemon.cpp#L943), [L1354-1388 `SendAuthOkMsg`](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/daemon/daemon.cpp#L1354) |
| 握手 `buf` 是字符串 TLV：16B tag + 16B 十进制长度 + 值；标签 `emgmsg`/`devname`/`daemonauthstatus`/`authtype`/`supportfeatures`；值 `SUCCESS` / `DAEMON_UNAUTH` | [`src/common/base.cpp` L2627 `TlvAppend`](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/common/base.cpp#L2627), [`src/common/base.h`](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/common/base.h) |
| `AUTH_OK` 握手帧之后紧跟一条 channel 0 的 `CMD_KERNEL_CHANNEL_CLOSE`（payload `01`），是 `SendAuthOkMsg` 固定收尾，客户端必须忽略 | [`src/daemon/daemon.cpp` L1383-1388](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/daemon/daemon.cpp#L1383) |
| shell 一次性命令：`CMD_UNITY_EXECUTE` payload 即命令字符串（源码 `string(payload,payloadSize)`，不要求 NUL）；daemon 以 `shell -c` 执行 | [`src/daemon/daemon_unity.cpp` L416-418](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/daemon/daemon_unity.cpp#L416), [`src/common/async_cmd.cpp`](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/common/async_cmd.cpp) |
| shell 输出：`currentDataCommand = CMD_KERNEL_ECHO_RAW(10)`，stdout+stderr 都 dup 到同一 pipe，原始字节按 ECHO_RAW 帧发出；daemon 的 `[Fail]/[Info]` 走 `CMD_KERNEL_ECHO(8)`（payload[0]=level） | [`src/daemon/daemon_unity.cpp` L25, L50-75](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/daemon/daemon_unity.cpp#L25), [`src/common/session.cpp` `LogMsg`](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/common/session.cpp) |
| 结束：`TaskFinish()` → `CMD_KERNEL_CHANNEL_CLOSE` payload `[1]`；host 侧 `HandleChannelClose` 收到后回减 1 的 close（`01`→`00`），daemon 侧收到 close 先 `ClearOwnTasks`、payload 非 0 时回减 1 | [`src/common/task.cpp` L49-59](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/common/task.cpp#L49), [`src/daemon/daemon.cpp` L1150-1156](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/daemon/daemon.cpp#L1150), [`src/host/server.cpp` `HandleChannelClose`（master）](https://github.com/openharmony/developtools_hdc/blob/master/src/host/server.cpp#L1023-L1041) |
| **退出码不在协议里**：`AsyncCmd::FinishShellProc` 把 `exitMsg` 交给回调，但 `HdcDaemonUnity::AsyncCmdOut(finish=true)` 只 `--refCount` + `TaskFinish()`，丢弃 `result`/`exitStatus`；`CMD_UNITY_EXECUTE` 的线格式没有退出码字段 | [`src/common/async_cmd.cpp` L84-91](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/common/async_cmd.cpp#L84), [`src/daemon/daemon_unity.cpp` L50-75](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/daemon/daemon_unity.cpp#L50) |
| 版本串：`handshake.version = Base::GetVersion() + HDC_MSG_HASH`；`HDC_MSG_HASH` 是构建期对结构相关的源文件做 SHA-256 取前 16 位（`scripts/hdc_hash_gen.py`），host/daemon 同构建共享；daemon 版本不等时**仅在 `#ifdef HDC_CHECK_CHECK` 时**回 `HS FAILED` 并失败，`BUILD.gn` 未定义该宏（在 v6.1 已下载的相关源码中该宏只在 `daemon.cpp` 一处出现） | [`scripts/hdc_hash_gen.py`](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/scripts/hdc_hash_gen.py), [`src/daemon/daemon.cpp` L972-991](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/src/daemon/daemon.cpp#L972), [`BUILD.gn` L54-60, L514-520](https://github.com/openharmony/developtools_hdc/blob/OpenHarmony-v6.1-Release/BUILD.gn#L54) |

`master`（3.2.0g）核对：`src/common/session.h` 的 `PayloadHead`/`PayloadProtect`/`SessionHandShake`、
`session.cpp` 的 `Send/OnRead`、`define_enum.h` 的命令值、`async_cmd.cpp` 的 finish 丢弃退出码行为均一致；
差别在版本号/新增功能（如加密协商细节），不影响本客户端使用的明文一次性 shell 路径。

### 2.1 线格式速查（本模块实现）

```
+---------------- 11B PayloadHead ----------------+---------------- PayloadProtect (protobuf) ----------------+--- payload ---+
| 0  1  | 2  3  | 4        | 5..6       | 7..10      | 08 varint(channelId) 10 varint(command)                    | dataSize 字节 |
| 'H''W'| 00 00 | 01 (ver) | BE16 headSize | BE32 dataSize | 18 varint(checkSum) 20 varint(0x09 vCode)            |              |
+-----------------------------------------------+-----------------------------------------------------------+--------------+
```

- 编码顺序与 `HdcSessionBase::Send` 一致：header → protect → payload；`headSize = protect.size()`，`dataSize = payload.size()`（大端）。
- `channelId` 为 `uint32`；`command` 为 `uint16`；`checkSum` 为 `uint8`；`vCode` 固定 `0x09`。
- 客户端发送时 `checkSum=0`（与上游 `ENABLE_IO_CHECKSUM=false` 一致）。解码时：`checkSum!=0` 才按逐字节和校验，
  不匹配即 `HDC_PROTOCOL`；`checkSum==0` 跳过（与上游 `DecryptPayload` 判断一致）。
- 客户端额外防御：`headSize` 只接受 4..64；`dataSize` 默认上限 16 MiB（`maxFramePayloadBytes` 可调）；
  protect 只接受字段 1..4 且必须为 varint；vCode 必须 9；未知命令字/未知通道帧按「活动通道严格、非活动通道忽略」处理。
- 握手 payload 的字段：`f1 banner`、`f2 authType`、`f3 sessionId`、`f4 connectKey`、`f5 buf`、`f6 version`；
  缺省字符串字段按空串、缺省 varint 按 0（与 `ReadMessage` 语义一致）。本客户端请求：`banner="OHOS HDC"`, `authType=0`,
  随机非 0 `sessionId`, `connectKey="self-hdc"`, `buf=空`（不声明 authtype / supportfeatures / encrypt_tcp / heartbeat）, `version="Ver: 3.2.0c"`。
- 认证判定（`HdcShellClient.applyHandshakeAuth`）：
  - `banner=="HS FAILED"` → `HDC_AUTH_FAILED`；
  - `authType==4(AUTH_OK)` 且 TLV 有 `daemonauthstatus != "SUCCESS"` → `HDC_AUTH_FAILED`（消息取 `emgmsg`）；
  - `authType==3/2/6/1` → `HDC_AUTH_REQUIRED`（说明设备要求认证，本客户端不支持，不绕过）；
  - `authType==5` → `HDC_AUTH_FAILED`；其它 → `HDC_HANDSHAKE`；
  - `authType==4` 且无 `daemonauthstatus`（旧版 daemon 的纯主机名 buf）→ 接受（兼容路径）。

---

## 3. 实测记录（2026-12-19，真实设备）

设备：SysLong RoboPi，OpenHarmony 6.1.0.35（API 23），root；PC 侧 SDK `hdc.exe` `Ver: 3.2.0c`。

只读检查（通过 SDK hdc）：

```
hdc list targets
51010144473658414bb200498149ac00
hdc shell "hdcd -v"                       -> Ver: 3.2.0c
hdc shell "param get const.hdc.secure"    -> 0
hdc shell "param get persist.hdc.port"    -> 8710
hdc shell "id"                            -> uid=0(root) ... context=u:r:su:s0
hdc shell "netstat -ltnp | grep 8710"     -> tcp 0 0 0.0.0.0:8710 0.0.0.0:* LISTEN 932/hdcd
```

PC 端直连验证（不改设备设置；临时只做端口转发，结束可删）：

```
hdc.exe fport tcp:18710 tcp:8710      # PC 127.0.0.1:18710 -> 板端 127.0.0.1:8710
node tests/hdc.live.cjs               # 加载与 App 相同的 HdcProtocol/HdcShellClient；Node net.Socket 传输
hdc.exe fport rm tcp:18710 tcp:8710   # 清理
```

原始字节探针 + `tests/hdc.live.cjs` 结果：

- 握手响应（235 字节 payload）：`banner="OHOS HDC"`, `authType=4`, `sessionId=0`, `connectKey=""`,
  `version="Ver: 3.2.0c"`；TLV = `emgmsg=""`, `devname="localhost"`, `daemonauthstatus="SUCCESS"`,
  `1200="enable"`, `supportfeatures="heartbeat,encrypt_tcp"`；其后紧跟 channel0 `CMD_KERNEL_CHANNEL_CLOSE(01)`。
  该 235 字节 payload 已作为黄金样本固化在 `tests/hdc.test.cjs`（`REAL_AUTH_OK_PAYLOAD_HEX`）。
- shell：发送 `channel=0x77, command=1001, payload="echo HELLO_HDC; id; ls /nonexistent_xyz; echo done"`，
  收到 `command=10` 的 ECHO_RAW 帧（`"HELLO_HDC\n"`、`id` 输出、`ls: ... No such file...\n`、`"done\n"`），
  最后 `command=2, payload=01`；stderr 合并进 stdout；**无退出码字段**。
- `tests/hdc.live.cjs` 12 项全部 PASS：
  `handshake/auth`、`echo`、`id`、`quoting+utf8`（中文/单引号/`$((6*7))`）、`stderr-merged+exit7`（`OUT\nERR\n`, exit 7）、
  `exit-builtin`（`exit 5` → exitCode 5）、`command-not-found`（127）、`ls-missing`（1）、
  `large-output`（270177 字节 base64 多帧重组，exit 0）、`timeout+reconnect`（`sleep 3` 300ms 超时后重连）、
  `cancel+reconnect`（取消 `sleep 5` 后重连）、`fresh-connection`。
- 端到端时延参考：单次短命令（含哨兵回传）在本机 fport 下为毫秒级；大输出 270 KB 正常。超时/取消后会新开 TCP 连接并重新握手，
  设备端 `hdcd` 未重启、未改任何参数。

> 说明：`hdc fport` 只是让 PC 也能访问板端回环 8710 来做协议级联调；**App 正式运行不使用 fport，也不经过电脑**，
> 直接 `TCPSocket.connect({ address: { address: '127.0.0.1', port: 8710 } })` 到板端 `hdcd`。

---

## 4. API 与集成（给 `OpenHarmonySelfHdcExecutor`）

```ts
import {
  createHdcSelfHdcClient, HdcShellClient, HdcError, HdcErrorCode,
  HdcShellOptions, HdcShellRunOptions, ShellResult, HdcNotice
} from '../platform/hdc';

// 1) 创建（App 内默认 host=127.0.0.1, port=8710；首次 shell()/connect() 才建 TCP）
const client = createHdcSelfHdcClient({
  host: '127.0.0.1', port: 8710,
  connectTimeoutMs: 4000, handshakeTimeoutMs: 6000, commandTimeoutMs: 30000
});

// 2) 执行 shell（自动 connect + handshake；可连续多条复用同一条连接）
const r: ShellResult = await client.shell('id');
if (!r.ok) {
  // 非 0 退出码是正常返回：r.exitCodeKnown / r.exitCode / r.output / r.notices
  throw new Error(`shell 失败: exit=${r.exitCodeKnown ? r.exitCode : '未知'} ${r.output}`);
}
// r.output 为完整 stdout+stderr（UTF-8 文本，哨兵已剥离）
// r.notices 为 daemon 的 CMD_KERNEL_ECHO 消息（level: 0=[Fail],1=[Info],2=[OK]）

// 3) 取消任务（AgentRunner 停止）：在途 shell 立即 reject 为 HDC_CANCELLED 并关闭 socket；下次 shell() 自动重连
await client.cancel();
// 4) 结束释放：幂等
await client.close();
```

- `createHdcSelfHdcClient(options?)`：默认走 `HdcTcpTransport`（`@ohos.net.socket` TCPSocket）。
- `new HdcShellClient(options, () => new HdcTcpTransport())`：等价显式写法；测试/替换传输可注入 fake factory。
- `client.shell(command, { timeoutMs?, maxOutputBytes? }?)`：
  - 空/纯空白命令 → `HDC_INVALID_ARGUMENT`；并发第二条 → `HDC_BUSY`；**同步**只允许一条在途。
  - 成功跑完（收到 CHANNEL_CLOSE）→ resolve `ShellResult`；命令非 0 退出不抛异常（`ok=false`）。
  - 连接/协议/认证/超时/取消/输出超限 → reject `HdcError`。
- `client.connect()`：幂等；并发调用共享一次连接/握手。一般不用显式调，`shell()` 会自动调。
- `client.cancel()` / `client.close()`：都立即 reject 在途操作（`HDC_CANCELLED`）并关闭连接；可重复调用；
  **关闭后仍可再次 `shell()`（自动新建 TCP + 握手）**。`cancel()` 之后迟到的旧回调不会污染新连接。
- `runHdcShellOnce(options, command, timeoutMs?)`：一次性建连→执行→必定 close（适合 `returnHost` 等短命令）。
- 诊断 getter：`client.isConnected`、`serverVersion`、`deviceName`、`serverFeatures`、`daemonAuthStatus`、`lastCloseReason`。
- 选项默认值：`host='127.0.0.1'`, `port=8710`, `connectTimeoutMs=3000`, `handshakeTimeoutMs=5000`,
  `commandTimeoutMs=30000`, `version='Ver: 3.2.0c'`, `connectKey='self-hdc'`, `sessionId=0(随机非0)`,
  `maxFramePayloadBytes=16MiB`, `maxOutputBytes=32MiB`。
- 传入 `host`/`port` 来自设置里的 Self-HDC 地址（`SelfHdcEndpoint`）；端口越界/超时 ≤0 构造即抛 `HDC_INVALID_ARGUMENT`。

### 4.1 `ShellResult` 字段

| 字段 | 含义 |
| --- | --- |
| `ok` | `exitCodeKnown && exitCode === 0`；哨兵缺失时一定为 `false` |
| `output` | stdout+stderr 合并文本，UTF-8 解码（非法字节 U+FFFD），退出码哨兵已剥离 |
| `outputBytes` | `output` 的 UTF-8 字节数 |
| `exitCode` | 远端 `$?`（0..255）；未知时为 `-1` |
| `exitCodeKnown` | 是否从哨兵恢复出退出码；`false` 时不能宣称命令成功 |
| `notices` | `{ level, text }[]`，来自 `CMD_KERNEL_ECHO(8)` 的 daemon 通知 |
| `channelId` | 本条命令使用的通道号（非 0） |
| `durationMs` | 从发命令到 CHANNEL_CLOSE 的毫秒数 |
| `truncated` | 保留字段，当前恒为 `false`（超限直接抛 `HDC_OUTPUT_LIMIT`） |

### 4.2 错误码

| `HdcErrorCode` | 触发 | 连接状态 |
| --- | --- | --- |
| `HDC_INVALID_ARGUMENT` | 空命令、坏端口/超时/上限、坏 varint 入参 | 不变 |
| `HDC_BUSY` | 已有在途 shell | 不变 |
| `HDC_CONNECT_FAILED` | TCP 连接失败/拒绝（含端口未监听） | 关闭 |
| `HDC_TIMEOUT` | connect / handshake / shell 超时（message 带阶段；命令超时带 partial output 前 500 字） | 关闭 |
| `HDC_CANCELLED` | `cancel()` / `close()` 打断在途操作 | 关闭 |
| `HDC_AUTH_REQUIRED` | 设备回 PUBLICKEY/SIGNATURE/TLS_PSK/TOKEN 挑战 | 关闭 |
| `HDC_AUTH_FAILED` | `HS FAILED` 或 `AUTH_OK + daemonauthstatus=DAEMON_UNAUTH`（message 带 emgmsg） | 关闭 |
| `HDC_HANDSHAKE` | 握手 banner 非法/缺字段/wire type 错/未知 authType | 关闭 |
| `HDC_PROTOCOL` | 帧 magic/ver/headSize/dataSize/vCode/protect 字段/checksum 错，或 activity 通道未知命令 | 关闭 |
| `HDC_UNEXPECTED_COMMAND` | 活动 shell 通道收到未知 command，或 channel 0 收到非 close 帧 | 关闭 |
| `HDC_CONNECTION_CLOSED` | 对端关闭/EOF/发送失败/命令执行中断线 | 关闭 |
| `HDC_OUTPUT_LIMIT` | 输出字节数超过 `maxOutputBytes` | 关闭 |
| `HDC_NO_TRANSPORT` | 构造时未传 transport factory | — |

**恢复策略**：除 `INVALID_ARGUMENT`/`BUSY` 外，凡涉及连接的错误都会丢弃当前 socket（避免半帧/未知通道状态串台）；
下一次 `shell()` 自动 `connect()+handshake`。执行器只需在每步 `scope.check()` 并在 `cancel()` 后按原有终态处理。

### 4.3 退出码哨兵（协议没有退出码的补偿）

`HdcShellClient.shell()` 实际发送给 daemon 的命令（`CMD_UNITY_EXECUTE` payload）：

```sh
( <用户命令>
); __hdc_rc=$?; printf '\n__HDC_RC_<64位随机hex>__%d__HDC_RC_END__\n' "$__hdc_rc"
```

- 子 shell `( ... )` 保证命令里的 `exit N` 只退出子 shell，随后仍能回传 `N`；`cd`/变量赋值本来也不跨命令保留（daemon 每条命令新起 `sh -c`）。
- 输出前不加任何字节；收尾用 `\n` + 随机 marker + rc + END + `\n`。解析时用**最后一个** marker，并去掉我们注入的引导 `\n`，
  所以 output 与原始 stdout 精确一致（本来以换行结尾的输出保留自己的换行）。
- 找不到合法哨兵（`exec` 替换进程、`kill -9 $$`、daemon 拒绝执行/鉴权失败直接关通道、命令把 shell 破坏到无法执行 `printf`）：
  `exitCodeKnown=false, exitCode=-1, ok=false`，`output` 为已收到的全部字节，`notices` 保留 daemon 信息。**不会假成功**。
- 不在本模块内对命令做业务白名单/引号拼装：执行器用 `ShellQuote` 拼好一条完整命令字符串即可；本模块原样放进子 shell。
- 注意：若命令在后台留下仍持有 stdout fd 的子进程（如 `sleep 100 &`），daemon 的 pipe 不会 EOF，通道会拖到 `timeoutMs`；
  这与直接 `hdc shell` 行为一致，执行器应避免后台残留（或重定向其输出）。

---

## 5. 状态边界与已知限制 / 未验证点

**已验证（真实设备）**
- 握手、无认证路径（`const.hdc.secure=0`）、AUTH_OK TLV 解析、channel0 收尾 close；
- `CMD_UNITY_EXECUTE` 一次性 shell、ECHO_RAW 分帧/大输出重组、stderr 合并、`CHANNEL_CLOSE` 结束与 close ack；
- 退出码哨兵：0/5/7/127/1 与 `exit 5`、中文/引号/算术展开；
- 超时/取消 → 关闭连接 → 自动重连；新连接再次握手成功。

**未在本子 Agent 范围验证 / 需主 Agent 真机确认**
- `HdcTcpTransport`（`@ohos.net.socket` TCPSocket）在 HAP 内的真实运行：本次真机联调用 Node `net.Socket` 传输，
  走的是同一份 `HdcProtocol`/`HdcShellClient` 与同一板端 `hdcd`；TCPSocket 适配层只经过 ArkTS 编译与本机代码审查。
  （`@ohos.net.socket` 的 `constructTCPSocketInstance`/`bind`/`connect`/`send`/`on('message'|'close'|'error')`/`close`
  均为 API 7 起，SDK 23 的 `.d.ts` 已核对；`module.json5` 已有 `ohos.permission.INTERNET`。）
- 只测了这一台 6.1.0.35 设备；若其它固件把 `const.hdc.secure` 设为 1、开启连接校验，或自定义了 TLV/命令，
  会得到 `HDC_AUTH_REQUIRED`/`HDC_AUTH_FAILED`/`HDC_PROTOCOL`，不会静默成功。
- `HDC_CHECK_CHECK`：本设备固件未启用（实测版本串不带 hash 也能握手成功）。若某固件启用，daemon 会回 `HS FAILED`，
  本客户端报 `HDC_AUTH_FAILED`（这是它应有的可诊断失败，不是本客户端可绕过的）。
- 协议没有公开稳定的版本兼容承诺：当前依据 `OpenHarmony-v6.1-Release`（3.2.0c，与设备一致）并对照 master（3.2.0g）。

**设计边界**
- 只支持一次性 shell（`CMD_UNITY_EXECUTE`, 1001）；**不支持**交互式 PTY（`CMD_SHELL_INIT/DATA`）、文件传输、
  端口转发、安装 App、JDWP、心跳、TLS/PSK 加密协商。未声明 `encrypt_tcp`，所以 TCP 为明文 loopback；不声明 heartbeat，避免 daemon 要求心跳。
- 输出在整条命令结束时一次性返回（非流式）；默认上限 32 MiB，超过即 `HDC_OUTPUT_LIMIT` 并断连。
- 输出按 UTF-8 宽松解码；需要二进制请用 `base64 <file>`（base64 是 ASCII）。截图应写文件后 `base64` 读回或由 `snapshot_display` 落盘。
- 同时只允许一条在途命令（`HDC_BUSY`）；多条命令串行复用连接。
- `version` 默认 `"Ver: 3.2.0c"`（来自该设备 `hdcd -v`）；`HDC_MSG_HASH` 是构建期源码 hash，客户端无法得知，故不发送；
  在未启用 `HDC_CHECK_CHECK` 的固件上只产生 daemon 日志。可用 `options.version` 覆盖。

---

## 6. 测试

Windows（在 `OpenHarmony_ClawMate` 根目录）：

```powershell
$env:STARTER_DEVECO='D:\Huawei\DevEco Studio'
& 'D:\Huawei\DevEco Studio\tools\node\node.exe' --test tests/hdc.test.cjs
```

结果（2026-12-19）：**tests 38 / pass 38 / fail 0**，约 1.0 s。覆盖：
- 帧黄金字节（来自真实 daemon 实测布局）、varint 边界、UTF-8（中文/emoji/非法字节）；
- 逐字节 + 任意二段切分 + 多帧粘包 + 尾部半帧；
- 非法 magic / protocolVer / headSize(0,3,65) / dataSize 超限 / vCode / 未知 protect 字段 / 非 varint / 全 0 protect / checksum 不匹配 / 篡改 payload / decoder 失败态；
- 握手 protobuf 编解码、真实 235 字节 AUTH_OK payload 黄金样本、坏 banner/缺 banner/HS FAILED、字符串 TLV 合法/空/畸形；
- 退出码哨兵：无换行、保留换行、中文、127、重复 marker 取最后一个、缺失、格式损坏；
- 客户端：握手诊断、逐字节/合并握手响应、AUTH_REQUIRED、DAEMON_UNAUTH、HS FAILED、坏 banner、握手超时、连接失败、connect 超时、并发 connect 合并；
- shell：自动连接、1 字节分片输出（UTF-8 跨帧）、非 0 退出码、无哨兵关闭（exitCodeKnown=false）、通知帧、命令超时+重连、
  cancel+重连、close 打断、对端断线+重连、坏帧 `HDC_PROTOCOL`+重连、未知命令、输出超限、BUSY、空命令/坏参数、旧通道帧不串台、close ack 计数、5 条连续命令复用连接且 channelId 唯一。

真机联调（可选，需先做 fport；默认 `node --test tests/hdc.test.cjs` 不会运行）：

```powershell
& 'C:\Users\63558\AppData\Local\OpenHarmony\Sdk\23\toolchains\hdc.exe' fport tcp:18710 tcp:8710
$env:STARTER_DEVECO='D:\Huawei\DevEco Studio'
& 'D:\Huawei\DevEco Studio\tools\node\node.exe' tests/hdc.live.cjs
& 'C:\Users\63558\AppData\Local\OpenHarmony\Sdk\23\toolchains\hdc.exe' fport rm tcp:18710 tcp:8710
```

结果：**LIVE RESULT: PASS 12 checks**（见第 3 节）。`tests/hdc.live.cjs` 只执行只读命令（`echo/id/printf/ls/base64/dd/sleep`），
不重启设备、不改参数、不安装/卸载 App。端口可用环境变量 `HDC_LIVE_ADDR=host:port` 覆盖。

---

## 7. 集成检查清单（主 Agent）

- [x] `OpenHarmonySelfHdcExecutor` 已按本 API 使用 `createHdcSelfHdcClient` + `shell` + `cancel`/`close`（编译由主 Agent 验证）。
- [x] `module.json5` 已含 `ohos.permission.INTERNET`（TCPSocket 需要）。
- [x] SDK 23 编译、`compatibleSdkVersion=18`；本模块只用了 API 7+ 的 TCPSocket 接口（不涉 API 20+ 能力）。
- [ ] 真机 App 内首次跑通：`id` → `open()` 的 `command -v aa && ...` → `bm dump` → `aa start` → `snapshot_display` → `uitest` → `base64` 回读。
- [ ] 验证执行器对 `HdcError` 的展示：尤其是非 `const.hdc.secure=0` 设备的 `HDC_AUTH_REQUIRED`（应显示为认证/授权问题，不应重试成“成功”）。
- [ ] 若需在 App 内验证网络路径：`hdc shell "netstat -ltnp | grep 8710"` 确认仍为 `hdcd` 监听；不要用电脑 hdc server 的 8710 误判。
