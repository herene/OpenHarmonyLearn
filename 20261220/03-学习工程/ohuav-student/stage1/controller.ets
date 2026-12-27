/**
 * Stage 1 · 板端触摸屏遥控逻辑（面向你和你的 AI Agent）
 *
 * 多点触摸、20 Hz 本机 UDP 收发和界面框架都已搭好。
 * 完成下面 3 个核心函数（TODO 1 ~ TODO 3）就能连板起飞：
 *   1. mapSticks         — 把左右摇杆映射成无人机四轴
 *   2. buttonCommand     — 把按钮动作映射成发给 flight.py 的指令名
 *   3. encodeInputPacket — 把四轴控制量打包成 UDP JSON 字符串
 *
 * 可选自由发挥：
 *   - 下方的 shapeAxis 控制摇杆死区与手感曲线，默认已可直接飞，随时可以改出你的专属手感。
 *   - 同目录下的 Index.ets 是完整的默认极简亮色界面（ArkTS），欢迎直接让 Agent 帮你换配色、改布局、调摇杆大小！
 */

export type TeleopCommand = 'connect' | 'disconnect' | 'takeoff' | 'land' | 'neutral';
export type ButtonAction = 'connect' | 'disconnect' | 'takeoff' | 'land';

export function clamp(value: number, min: number, max: number): number {
  if (value < min) {
    return min;
  }
  if (value > max) {
    return max;
  }
  return value;
}

// ============================================================================
// 核心逻辑（TODO 1 ~ TODO 3）：对齐下面的输入输出契约即可与板端 flight.py 通信
// ============================================================================

/**
 * TODO 1：左右摇杆 -> 无人机四轴控制量
 *
 * 输入（均已归一化到 [-1, 1]，屏幕坐标：右推 x > 0，上推 y > 0）：
 *   - leftX / leftY   ：左摇杆（转向 / 升降）
 *   - rightX / rightY ：右摇杆（平移 / 前后）
 *
 * 输出：[forward, left, up, yaw_left]，四轴均须在 [-1, 1]：
 *   - forward  ：前飞为正（右摇杆上推）
 *   - left     ：左移为正（右摇杆左推，注意与屏幕右正相反）
 *   - up       ：上升为正（左摇杆上推）
 *   - yaw_left ：左转为正（左摇杆左推，注意与屏幕右正相反）
 */
export function mapSticks(
  leftX: number,
  leftY: number,
  rightX: number,
  rightY: number
): [number, number, number, number] {
  const forward = clamp(rightY, -1, 1); // 示例：右摇杆上推为前进正值
  // BEGIN ANSWER mapSticks
  const left = rightX === 0 ? 0 : clamp(-rightX, -1, 1);
  const up = clamp(leftY, -1, 1);
  const yawLeft = leftX === 0 ? 0 : clamp(-leftX, -1, 1);
  return [forward, left, up, yawLeft];
  // END ANSWER
}

/**
 * TODO 2：按钮动作 -> 发给 flight.py 的指令名
 *
 * action 可选值：'connect' | 'disconnect' | 'takeoff' | 'land'
 * 返回对应的 TeleopCommand 字符串，未匹配时返回 null。
 */
export function buttonCommand(action: ButtonAction): TeleopCommand | null {
  if (action === 'connect') { // 示例：点击「连接飞控」发送 'connect'
    return 'connect';
  }
  // BEGIN ANSWER buttonCommand
  if (action === 'disconnect') {
    return 'disconnect';
  }
  if (action === 'takeoff') {
    return 'takeoff';
  }
  if (action === 'land') {
    return 'land';
  }
  return null;
  // END ANSWER
}

/**
 * TODO 3：四轴控制量 -> 发给 flight.py 的 UDP JSON 字符串
 *
 * 目标格式：{"type":"input","axes":[forward,left,up,yaw_left]}
 * 约定：各轴 clamp 到 [-1, 1]（建议保留三位小数），字段名需与 flight.py 的 parse_teleop_packet 一致。
 */
export function encodeInputPacket(axes: [number, number, number, number]): string {
  // BEGIN ANSWER encodeInputPacket
  const f = clamp(Math.round(axes[0] * 1000) / 1000, -1, 1);
  const l = clamp(Math.round(axes[1] * 1000) / 1000, -1, 1);
  const u = clamp(Math.round(axes[2] * 1000) / 1000, -1, 1);
  const y = clamp(Math.round(axes[3] * 1000) / 1000, -1, 1);
  return JSON.stringify({
    type: 'input',
    axes: [f, l, u, y]
  });
  // END ANSWER
}

// ============================================================================
// TODO(可选)：手感与响应曲线（自带默认实现，不改也能飞；想优化手感随时让 Agent 改）
// ============================================================================

export const DEADZONE: number = 0.04;    // 中心死区（0 ~ 0.15）：过滤轻微抖动
export const EXPO_WEIGHT: number = 0.25; // 三次曲线权重（0 为纯线性，越大中心越柔和）

/**
 * 对单轴原始推杆量 [-1, 1] 做死区过滤与曲线整形，返回值须在 [-1, 1]。
 * 你可以调大/调小 DEADZONE、EXPO_WEIGHT，或改成自己的分段曲线/限速倍率。
 */
export function shapeAxis(raw: number): number {
  const clamped = clamp(raw, -1, 1);
  const absVal = Math.abs(clamped);
  if (absVal <= DEADZONE) {
    return 0;
  }
  const normalized = (absVal - DEADZONE) / (1 - DEADZONE);
  const curved = (1 - EXPO_WEIGHT) * normalized + EXPO_WEIGHT * normalized * normalized * normalized;
  const signed = clamped >= 0 ? curved : -curved;
  return Math.round(signed * 1000) / 1000;
}

export function encodeCommandPacket(cmd: TeleopCommand): string {
  return JSON.stringify({
    type: 'command',
    cmd: cmd
  });
}
