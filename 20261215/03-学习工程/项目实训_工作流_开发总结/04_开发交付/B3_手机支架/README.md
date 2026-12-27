# B3 桌面手机支架（参数化三维模型）—— 交付说明

> PRD：`03_PRD/B3_手机支架/PRD-B3.md`　提示词：`02_提示词/B3_提示词.md`　题目来源：PPT 第 67 页

## 1. 文件清单与用途

| 文件 | 用途 | 大小（约） |
| --- | --- | --- |
| `手机支架.html` | **单文件 WebGL 页面**（手写 WebGL，无 CDN、无 three.js）：可拖动旋转、滚轮缩放、参数 HUD、参数控件实时重建、22°/24mm 预设、重置视角、页面内导出 STL | ~34 KB |
| `支架渲染图.png` | **离线渲染图**（1200×900，由 `make_stand.py` 用 numpy + Pillow 软件光栅化生成，不依赖浏览器），带参数 HUD 与几何标注 | ~230 KB |
| `make_stand.py` | 生成脚本：参数化几何（与页面同一套）、二进制 STL 导出、软件渲染 PNG | ~26 KB |
| `手机支架.stl` | （可选）默认参数 17°/20mm 的二进制 STL，由 `make_stand.py --stl` 生成 | ~2.5 KB |
| `README.md` | 本说明 | — |

**声明：未进行实体打印或承重测试。** 模型仅作造型/教学展示；分块几何非水密（见 §7）。

## 2. 打开方式

- `手机支架.html`：双击用 Chrome / Edge / Firefox 打开（`file://` 离线可用，无需服务器、无外部请求）。
  - 若浏览器/显卡禁用 WebGL：页面不会崩溃，会在画布上显示提示条，参数控件、HUD、STL 导出仍可用（几何与导出是纯 JS）。
- `支架渲染图.png`：任意图片查看器。
- `手机支架.stl`：任意 STL 查看器 / Cura / PrusaSlicer / 3D Builder 等（注意水密性说明）。

## 3. 操作说明（`手机支架.html`）

| 操作 | 行为 |
| --- | --- |
| 鼠标左键按住拖动 | 旋转视角（水平拖动改 yaw，垂直拖动改 pitch，pitch 限制在 −0.15…1.45 rad，不会翻到地面下） |
| 鼠标滚轮 | 缩放：相机距离 `dist` 以指数方式变化，clamp 在 **110 … 900 mm**（不会穿透模型、不会无限缩小） |
| `重置视角` 按钮（`#btn-reset-view`） | 相机恢复默认 `yaw=0.65, pitch=0.42, dist=300, target=[0,38,46]` |
| 键盘 `R` | 同"重置视角"（焦点在输入框时不触发） |
| 参数数字框 / 滑块（`#param-width`、`#param-depth`、`#param-tilt`、`#param-front`、`#param-slot`，各有 `-range` 滑块） | 修改后**立即重建模型**，HUD 同步刷新；数值自动 clamp 在允许范围 |
| `默认 17° / 20mm`（`#btn-preset-default`） | 恢复 `TILT=17, SLOT=20` |
| `22° / 24mm 版`（`#btn-preset-22`） | 一键 `TILT=22, SLOT=24`，HUD 同步、模型重建（AC-B3-09）；此时单侧挡边 = (82−24)/2 = **29 mm** |
| `导出 STL`（`#btn-export-stl`） | 按**当前参数**生成二进制 STL 并下载为 `手机支架.stl`（字段 80 字节头 + 三角形数 + 每三角形 50 字节） |

画布上还有 4 个尺寸标签（DOM overlay，随相机投影定位）：`W 82 mm`、`D 96 mm`、`H 14 mm`、`槽宽 20 mm`，以及对应颜色的标注线（底座宽/深、前挡边高、槽宽）。

## 4. 参数与几何（单位 mm）

### 4.1 参数（集中在 `手机支架.html` 顶部 `PARAMS` 与 `make_stand.py` 顶部 `PARAMS`，两处一致）

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `W` | **82** | 底座宽（mm） |
| `D` | **96** | 底座深（mm） |
| `TILT` | **17** | 靠背后倾角（度，与竖直方向夹角，向后倾） |
| `FRONT_H` | **14** | 前挡边高（mm） |
| `SLOT` | **20** | 充电线槽宽（mm），居中：`x ∈ [-SLOT/2, +SLOT/2]` |
| `BASE_T` | 6 | 底座厚 |
| `FRONT_T` | 8 | 前挡边厚（Z ∈ [0, 8]） |
| `BACK_T` | 8 | 靠背厚 |
| `BACK_H` | 100 | 靠背高 |

**推导（AC-B3-03）**

- 槽中心 `x = 0`（以底座宽度中点为原点）；槽 `x ∈ [-10, 10]`（默认）；
- 单侧挡边宽 `(W − SLOT)/2 = (82 − 20)/2 = 31 mm`；左挡边 `x ∈ [-41, -10]`，右挡边 `x ∈ [10, 41]`；
- 前挡边位于 `Z ∈ [0, 8]`、高 14，被居中槽分成**左右两段**（两段在几何上分离，槽为开口；槽底以上（Y > 6）为空，充电线可从前方穿过）；
- 靠背：局部坐标 `(u=X, v=沿靠背向上 0..100, w=厚度 0..8)`，锚点 `Z = D − 4`，绕 X 轴向后倾 θ：`y = BASE_T + v·cosθ + w·sinθ`，`z = zAnchor − v·sinθ + w·cosθ`（θ 增大 → 顶端更靠后）。默认 θ=17° 时包围盒 `z ∈ [0, 99.65]`、`y ∈ [0, 103.97]`、`x ∈ [-41, 41]`。

### 4.2 几何构造（页面 `buildStandGeometry(params)` 与脚本 `build_boxes()` 同一套）

分块长方体（名字 / 范围）：

| 块 | x 范围 | y 范围 | z 范围 |
| --- | --- | --- | --- |
| `base` | `[-W/2, W/2]` | `[0, 6]` | `[0, D]` |
| `front_left` | `[-W/2, -SLOT/2]`（默认 `[-41, -10]`） | `[0, FRONT_H]` | `[0, 8]` |
| `front_right` | `[SLOT/2, W/2]`（默认 `[10, 41]`） | `[0, FRONT_H]` | `[0, 8]` |
| `back` | `[-W/2, W/2]` | 顶点 y ∈ `[BASE_T, BASE_T + BACK_H·cosθ + BACK_T·sinθ]`（默认 `[6, 103.97]`） | 顶点 z ∈ `[D−4 − BACK_H·sinθ, D−4 + BACK_T·cosθ]`（默认 `[62.76, 99.65]`） |

每块 6 面 × 2 三角形 = 12 个三角形（外法线，逆时针），默认共 48 个三角形。

**靠背斜角（重要，2026-12-15 修复）**：`back` 是**倾斜长方体**——用局部 `(u,v,w)` 坐标系的 8 个角点做刚体变换（`y = BASE_T + v·cosθ + w·sinθ`，`z = zAnchor − v·sinθ + w·cosθ`），**不能**把旋转后的角点再取 AABB 包围盒（那会把 17° 斜角"拉直"成直立长方体，渲染里斜角就消失了）。页面 `buildStandGeometry()` 与脚本 `make_stand.build_boxes()/parts_to_triangles()` 均已改为保留倾斜变换；`make_stand.py --print-params` 会打印靠背顶/底 z 差（默认 `dz = 21.59 mm = BACK_H·sin17°`，即顶端比底端靠后 21.59 mm）作为斜角证据。

## 5. 离线生成：`make_stand.py`

环境：Python 3.12 + numpy 2.3 + Pillow 12.3（本机自带）。不依赖浏览器/OpenGL/网络。

```powershell
# 在 04_开发交付/B3_手机支架/ 目录下
python make_stand.py              # 默认 = --all：生成 支架渲染图.png + 手机支架.stl
python make_stand.py --render     # 只生成 支架渲染图.png
python make_stand.py --stl        # 只生成 手机支架.stl
python make_stand.py --print-params   # 打印参数、挡边推导、分块范围、三角形数与顶点范围
python make_stand.py --all --tilt 22 --slot 24 --suffix _22_24   # 生成 22°/24mm 版本的渲染图与 STL
python make_stand.py --render --width 800 --height 600 --ssaa 2  # 自定义尺寸/超采样
python make_stand.py --help
```

- 渲染流程：相机（yaw 24°、pitch 22°、距离 330 mm、focal 随画布宽自适配；放在前侧偏右，可同时看到倾斜靠背与前挡边槽口）→ 透视投影 → 逐三角形光栅化（重心坐标 + z-buffer，**2×2 超采样**后盒式降采样抗锯齿）→ Lambert 光照 + 轮廓 rim → 地面：射线与 `y=0` 平面求交得到世界坐标，画透视网格 + 渐变，再沿光线方向把模型三角形投到地面做**软阴影**（多次盒式模糊）→ Pillow 叠加标题/参数 HUD/底部几何说明/右上角"靠背后倾 + 线槽"注记。整图约 1.5–3 秒。
- 输出图 1200×900，像素均值约 46、标准差约 29（非纯色/非空白；视觉上可辨认底座、**倾斜靠背**、前挡边与居中槽，见文件本身）。

## 6. 核心 / 拓展区分

| 能力 | 类别 | AC |
| --- | --- | --- |
| 单文件 WebGL 页面、无 CDN | 核心 | AC-B3-01 |
| 默认几何 82/96/17/14/20 | 核心 | AC-B3-02 |
| 线槽居中（x=0，左右挡边各 31） | 核心 | AC-B3-03 |
| 鼠标拖动旋转 | 核心 | AC-B3-04 |
| 滚轮缩放（有上下限） | 核心 | AC-B3-05 |
| 参数 HUD（82/96/17/14/20） | 核心 | AC-B3-06 |
| 参数可改并实时重建、HUD 同步 | 核心 | AC-B3-07 |
| 重置视角 | 核心 | AC-B3-08 |
| 22° / 24mm 预设 | 拓展 | AC-B3-09 |
| STL 导出（页面 + 脚本） | 拓展 | AC-B3-10 |
| 离线渲染图 PNG | 拓展 | AC-B3-11 |

## 7. STL 说明（水密性 / 网格性质）

- 页面 `#btn-export-stl` 与 `make_stand.py --stl` 都能导出**二进制 STL**（84 字节头 + N×50 字节）；本目录的 `手机支架.stl` 为默认参数（17°/20mm），**48 个三角形**，顶点范围 `x ∈ [-41, 41]`、`y ∈ [0, 103.97]`、`z ∈ [0, 99.65]`，坐标量级与毫米尺寸一致。
- **是否闭合：否（非水密 / non-manifold）**。几何由 4 个长方体分块直接展开，块与块接触处（如底座顶面与前挡边底面、靠背与底座连接处）各自保留完整面，存在共享面重合与 T 形接缝；不是经过布尔并集/焊接的单一封闭网格。它可被 STL 查看器与切片软件打开/预览，但**不能直接用于 3D 打印或结构分析**（切片前需在建模软件中做布尔并集/水密修复）。这一点在页面底注、渲染图、STL 头与 README 中均有说明，未做实体打印或承重测试。
- 导出 STL 的三角形法线按 `(b−a)×(c−a)` 归一化写入；顶点逆时针朝外。

## 8. 测试钩子（与 PRD 第 7 节建议一致）

页面暴露 `window.__stand`：

| 成员 | 说明 |
| --- | --- |
| `PARAMS` | 默认参数对象（`W:82, D:96, TILT:17, FRONT_H:14, SLOT:20, …`） |
| `LIMITS` | 各参数允许范围 `{W:[50,120], D:[60,150], TILT:[0,45], FRONT_H:[6,35], SLOT:[0,60]}` |
| `PRESETS` | `{default:{TILT:17,SLOT:20}, '22_24':{TILT:22,SLOT:24}}` |
| `CAMERA_HOME` / `DIST_MIN` / `DIST_MAX` | 相机默认值 / 缩放上下限 |
| `camera` / `getCamera()` | **活对象** / 快照 `{yaw, pitch, dist, target}`——拖动旋转改 `yaw/pitch`，滚轮改 `dist` |
| `getParams()` / `getDerived()` | 当前参数快照 / 推导值（`guard`、`slotX0/X1`、`leftGuard`、`rightGuard`、`slotCenter`） |
| `setParam(key, value)` / `applyPreset(name)` / `resetView()` | 与控件/按钮等价 |
| `buildStandGeometry(params)` | **不依赖 WebGL 的纯逻辑几何函数**：返回 `{positions(3N), normals, groups, triangleGroups, boxes, triangles, params, derived}`；等价地可用全局 `window.buildStandGeometry(params)` 与 `window.deriveStand(params)` |
| `buildStandBoxes(params)` | 上述函数返回的分块列表 `[{name,x0,x1,y0,y1,z0,z1}]`（可直接断言 `front_left` 的 x 上限 = −10、`front_right` 的 x 下限 = +10） |
| `exportSTL()` / `binarySTL(params)` | 触发下载 / 返回 `ArrayBuffer` |
| `hasWebGL()` | 当前是否成功创建 WebGL 上下文 |

**事件（AC-B3-04/05）**

- `mousedown` → 若干 `mousemove` → `mouseup`（均监听在 `canvas`/`window` 上）；`pointerdown/move/up` 同时兼容。
- `wheel` 监听在 `canvas` 上（`passive:false`），读取 `ev.deltaY`：`dist = clamp(dist * exp(deltaY * 0.0012), 110, 900)`。
- 测试可这样断言：记录 `__stand.getCamera()` → 派发 `mousedown`、`mousemove`、`mouseup` → `yaw`/`pitch` 变化；派发 `wheel` → `dist` 变化且仍在 `[110, 900]`；点 `#btn-reset-view` → 回到 `CAMERA_HOME`。
- 参数控件：`#param-tilt` 等是 `<input type=number>`，另外每个参数有 `#param-<key>-range` 滑块；对二者派发 `input` 事件即可触发重建。

## 9. 已知限制

1. **无头浏览器不可用**：未在真实浏览器里自动化验证 WebGL 渲染结果与拖拽视觉；WebGL 代码经手写矩阵/着色器 + 纯逻辑函数复核，离线渲染图 `支架渲染图.png` 作为几何与造型的视觉证据（同一套几何在 numpy 中渲染，可人工查看）。页面在 WebGL 不可用时会优雅降级（提示条 + 其余功能可用）。
2. **几何为分块长方体近似**：无圆角、无手机托槽曲面、无加强筋；靠背以**倾斜长方体**（刚体变换的 8 角点，非 AABB）表示（顶面/侧面为平面，符合"倾斜靠背"要求但不做倒角）。非水密，不能直接打印（见 §7）。
3. **靠背与底座连接**：靠背锚点 `Z = D − 4`、底端 `y = 6` 与底座顶面齐平，但靠背后表面局部会略微超出底座后沿（倾斜位移 ≤ `BACK_H·sinθ`），属造型近似，未做布尔融合。
4. **参数联动**：修改 `W` 或 `SLOT` 时挡边自动按 `(W−SLOT)/2` 重新推导；若 `SLOT ≥ W` 则前挡边退化为"无挡边"（页面会画出退化块，脚本同样处理）。所有参数有 clamp 范围，直接输入超大数会被夹住。
5. **渲染图仅默认参数**：`支架渲染图.png` 是默认 17°/20mm；22°/24mm 版请运行 `python make_stand.py --all --tilt 22 --slot 24 --suffix _22_24`。
6. **STL 体积小（48 三角形）**：足够表达造型与尺寸，但不是精细网格；增加圆角/曲面会显著增加面数，本次不做。
7. **阴影/地面只用于渲染图**：WebGL 页面有地面网格与 Lambert 光照，但没有实现投影阴影（WebGL 阴影贴图未做，性能与复杂度取舍）；AC-B3-04/05/11 不要求 WebGL 阴影。
8. **页面 STL 导出受浏览器下载策略影响**：`file://` 下 `Blob` + `<a download>` 在 Chrome/Edge/Firefox 可用；个别环境可能拦截下载。脚本 `make_stand.py --stl` 是可靠的替代路径。
9. **未进行实体打印或承重测试**（再次声明）。

## 10. 校验与自检

```powershell
python 04_开发交付/_dev_selfcheck/selfcheck.py
```

覆盖：HTML 无外链/无外部 script/link、关键 id（`param-*`、`btn-preset-22`、`btn-reset-view`、`btn-export-stl`、`hud-*`）与参数常量、`buildStandGeometry` 存在、`(w - slot) / 2` 挡边推导；PNG 尺寸 ≥ 600×400 且像素标准差 > 8；STL 三角形数 > 0 且文件长度 = 84 + 50N；README 含"未进行实体打印或承重测试"声明。

```powershell
# 单独复核几何推导
python make_stand.py --print-params
# 期望：单侧挡边 = (82 - 20)/2 = 31.0 mm；左挡边 x ∈ [-41, -10]，右挡边 x ∈ [10, 41]
```

## 11. 回退 / 重生成

- **重生成**：`python make_stand.py --all`（PNG + STL）；页面为手写静态文件，无生成脚本。
- **回退**：删除 PNG/STL 后重跑脚本恢复；HTML 用版本库恢复。
- **切换预设**：页面按钮 `22° / 24mm 版`；脚本 `--preset 22_24` 或 `--tilt 22 --slot 24`。
- **清空旧图**：直接删除 `支架渲染图*.png` 与 `手机支架*.stl` 后重跑。
