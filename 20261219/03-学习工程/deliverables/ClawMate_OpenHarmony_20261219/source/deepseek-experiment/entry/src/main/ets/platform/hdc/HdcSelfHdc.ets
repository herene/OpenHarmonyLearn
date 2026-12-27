// 集成入口：App 内直连板端 hdcd（127.0.0.1:8710）的 Self-HDC 客户端工厂与一次性助手。
// 真正的设备命令由上层执行器（OpenHarmonySelfHdcExecutor）通过 client.shell(...) 调起；
// 本模块不拼任何具体业务命令（aa / uitest / snapshot_display 等由执行器决定）。

import { HdcShellClient, HdcShellOptions, ShellResult } from './HdcShellClient';
import { HdcTcpTransport } from './HdcTcpTransport';

/**
 * 创建默认走 @ohos.net.socket TCPSocket 的 Self-HDC 客户端。
 * 连接在首次 shell()/connect() 时才建立；超时/取消/异常后会丢弃连接，下次调用自动重连。
 *
 * 例：
 *   const client = createHdcSelfHdcClient({ host: '127.0.0.1', port: 8710 });
 *   const r = await client.shell('id');
 *   await client.cancel(); // 或 close()
 */
export function createHdcSelfHdcClient(options?: HdcShellOptions): HdcShellClient {
  const resolved: HdcShellOptions = options !== undefined ? options : {};
  return new HdcShellClient(resolved, (): HdcTcpTransport => new HdcTcpTransport());
}

/**
 * 一次性执行一条 shell 命令并关闭连接（适合偶发的短命令，例如返回助手 App）。
 * 每次调用都会新建 TCP 连接 + 握手；失败语义与 HdcShellClient.shell 相同。
 */
export async function runHdcShellOnce(options: HdcShellOptions | undefined, command: string,
  timeoutMs?: number): Promise<ShellResult> {
  const client = createHdcSelfHdcClient(options);
  try {
    await client.connect();
    if (timeoutMs !== undefined) {
      return await client.shell(command, { timeoutMs: timeoutMs });
    }
    return await client.shell(command);
  } finally {
    await client.close();
  }
}
