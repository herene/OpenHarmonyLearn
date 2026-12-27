# SimFire：端侧火情/人员识别 + 点云地图 + 虚拟地理坐标

独立实现目录：`F:\work\OpenHarmony\20261219\simfire`  
日期：2026-12-23  
目标：本地虚拟视频 → **D 板 XH2A NPU GroundingDINO** 识别火/烟/人 → 结合（模拟）点云/相机位姿/地图 → 输出 map 坐标/虚拟经纬度 → 可视化与事件 JSON。  
**没有改** `OpenHarmony_ClawMate`、DeepSeek 实验分支、已验收 HAP/tag 或之前的交付包；没有修改 D 板 student04 原服务文件（只读复制到临时目录运行）。

> **2026-12-24 真实视频补充（YOLO-search 版）**：`search_feed.mp4` 的人检改为 **A 板 RK3588 / RKNN YOLOv5s**，`fire_feed.mp4` 的 FIRE/SMOKE 仍由 D 板 XH2A DINO 检测；新录屏为 `screen_record_search_yolo_fire_dino.mp4`，旧版在 `backup_20261224_before_yolo/`。结果与路径见 **[REAL_VIDEO_RESULTS.md](REAL_VIDEO_RESULTS.md)**。真实视频仅输出2D检测框（无相机标定/点云，不伪造3D坐标）。

---

## 1. 最终状态

| 模块 | 状态 | 说明 |
| --- | --- | --- |
| Blender 合成场景 | **已完成** | Blender 5.3.1；640×360、2fps、12帧：两个人、中央明火+烟柱、托盘、箱子、警示线、橙色安全锥干扰物。 |
| 相机/几何真值 | **已完成** | `data/gt/camera.json`、`data/gt/gt.json`；Blender 与 numpy 投影一致性校验误差0.0000px。 |
| 合成点云/地图 | **已完成** | `data/map/map.pcd`（8,870点静态环境）、`data/scans/scan_000..011.npz`（每帧约9,000点，含人物点；火/烟故意不生成反射面），`scan_000.pcd`。 |
| **D 板真实 XH2A GroundingDINO** | **已完成** | 用 D 板现成完整服务包（tcim_lite+engine）启动真实 DINO 366p，跑真实12帧；见 §3、§4。 |
| 真实检测→2D→3D/地图/坐标 | **已完成** | `outputs_dino_http/`：真实 DINO 检出火/烟/两人，点云融合得到 map xyz + 虚拟 WGS84；事件 JSON/注释动画/俯视地图齐全。 |
| 真实 RKNN YOLOv5s 基线 | **已完成（部分NPU）** | `outputs_rknn_yolo/`：真实 RK3588 NPU 只识别 person_2，COCO无火/烟，作为对照/基线。 |
| Oracle 几何台架校验 | **已完成（非模型）** | `outputs_oracle/`：用 GT 框验证几何/跟踪/输出，仅台架，不是感知结果。 |
| GroundingDINO 服务来源 | **已解决** | 板上 5 个 HDC 目标中：`10.77.0.11`=A 无 DINO 权重；`.12/.14/.15/USB` 有 model+tokenizer；**D=10.77.0.14:8710** 独有完整 `tcim_lite` + `grounding_dino_infer` 服务包（student04 stage4 release）。 |
| DeepSeek API 备选 | 未使用（不需要） | 适配代码已完成并通过 mock；没有 Key。本地 DINO 已恢复成功，因此本次结果不依赖云端。 |

---

## 2. 合成数据（10分了解）

- 坐标：本地 ENU-like map（+X右/东，+Y远/北，+Z上，米）。
- 相机：位置 `(0,-5.6,1.8)`，看向 `(0,1.2,1.12)`；`fx=fy=560,cx=320,cy=180`，640×360固定机位；12帧、2fps、5.5s。
- 场景目标：
  - `person_1` 根 `(-2.45,1.35,0)`，橙背心黄帽；
  - `person_2` 根 `(2.20,2.55,0)`，绿背心白帽；
  - `fire_1` 基部 `(-0.15,3.15,0)`，火焰+烟+火星；
  - `smoke_1` 烟柱；
  - `cone_decoy` `(2.95,1.05,0)` 橙色交通锥（**不是火，误报诱饵**）。
- `fire_sparks` 火星单独分组，不计入火体 GT 框（避免飞行火星把 GT 框撑大）；火体 GT 只含火焰/托盘。
- 虚拟地理锚点 `lat0=31.230416, lon0=121.473701`，`status=simulated_anchor`，不是实测地理坐标。
- 数据文件：
  - `data/frames/frame_000..011.png`
  - `data/gt/{camera.json,gt.json}`
  - `data/map/{map.pcd,map_points.npz,map_meta.json}`
  - `data/scans/scan_000..011.npz`, `scan_000.pcd`
  - 原始 GIF：`outputs_dino_http/raw_demo.gif`

重新生成：

```powershell
$blender='C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
$py='C:\Users\63558\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
cd F:\work\OpenHarmony\20261219\simfire
& $blender --background --factory-startup --python scripts\generate_scene.py -- data
& $py scripts\build_cloud.py
```

---

## 3. 恢复真实 GroundingDINO 服务（D 板）

### 3.1 定位 D 板

`hdc list targets -v` 有 4 个 TCP +1 个 USB 目标。实测：

- `10.77.0.11:8710` 没有 `/data/local/workspace/models/GroundingDINO-tiny-360p`（A）。
- `.12`、`.14`、`.15`、USB 有 `model.hmm`+`tokenizer`。
- **`10.77.0.14:8710`** 独有 `/data/local/workspace/stage3/.../tcim_python/tcim_lite` 和 `/data/local/workspace/students/student04/stage4/releases/ea68433ee0023be0/model-services/grounding_dino_infer/`，即 D。
- D 的服务包包含：`engine.py`（无 ROS 依赖的 `Detector`/`Worker`）、`pipeline.py`、`bert_tokenizer.py`、`image_resize.py`、`tcim_python/tcim_lite`（aarch64-linux-ohos 编译）、`lib/libtcim_runtime_lite.so`、`lib/libc++_shared.so`、ROS 入口等。
- D 的 `ros_service.py` 是 ROS topic 服务（无HTTP端口）；原任务要求 `--backend dino_http`，因此我写了一个薄 HTTP `/detect` 包装器复用其 `engine.Detector`，不依赖 ROS，也不改学生原目录。

### 3.2 启动方式（已执行；当前已停止释放 NPU）

1. 把 D 板原服务**只读复制**到 `/data/local/tmp/simfire_dino_20261223/`（原 `students/student04/...` 未修改）。
2. 上传本项的 `scripts/dino_http_server.py` → `/data/local/tmp/simfire_dino_20261223/dino_http_server.py`；`run_dino_http_on_D.sh` → `run_http.sh`。
3. 在 D 的 `/data/local/tmp/simfire_dino_20261223/grounding_dino_infer` 内 `. ./dino_env.sh` 后运行 `python3 -u ../dino_http_server.py --host 127.0.0.1 --port 8083 --service-dir "$PWD" --model /data/local/workspace/models/GroundingDINO-tiny-360p/model.hmm --tokenizer .../tokenizer`。
4. PC：`hdc -t 10.77.0.14:8710 fport tcp:18083 tcp:8083`，`GET http://127.0.0.1:18083/health` → `200 {"ready":true,"provider":"ohos-xh2a-tcim-lite",...}`。
5. 服务加载 `SIMFIRE_DINO_READY load_s=1.47`；12 次请求全部 HTTP200。采集完成后已 `kill` D 上临时 python 进程、移除 18083 端口转发（原 27186 转发保留）。
6. D 上临时副本 `/data/local/tmp/simfire_dino_20261223/` 保留用于复现；不修改原 student04 release。

包装器只做：
- `POST /detect {image_base64,prompt,threshold}` → 调用 D 的 `engine.Detector.detect()` → 返回 `{width,height,detections,provider,board,timings,elapsed_ms}`。
- `GET /health`。
- 无密钥、无外网；输入仅本地图片，输出本地 JSON。

---

## 4. 真实检测结果（D 板 XH2A / GroundingDINO-tiny-360p）

配置：prompt `fire. flames. smoke. person.`，threshold 0.30；12 帧 640×360（DINO 内部按模型 native canvas resize/pad）；真实 provider `ohos-xh2a-tcim-lite`。

### 4.1 不经后处理的原始 DINO 输出（`outputs_dino_http_raw/`）

| 类别 | TP | FP | FN | Precision | Recall | 说明 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| fire | 12 | **12** | 0 | 0.50 | 1.00 | 真正的火每帧都检出；但橙色安全锥每帧也被判为 `fire flames`（score 0.37–0.40） |
| smoke | 12 | 0 | 0 | 1.00 | 1.00 | 稳定；score约0.48–0.50 |
| person | 24 | 0 | 0 | 1.00 | 1.00 | 两人每帧均检出；score约0.76–0.85 |

- 原始 DINO 事件5个：真实火、烟、两人 + 在安全锥处误报的第二个 fire 事件（估算 `(3.37,2.05)m`）。
- 这是真实模型的优点和真实弱点，完整保存在 `outputs_dino_http_raw/`（含原始标注动画与 metrics）。
- 12次请求的管线 `elapsed_ms`：mean **211.9ms**，P95 **230.2ms**，max **237.3ms**（真实推理只统计模型服务返回的 elapsed，不含抓帧/JPEG/网络额外开销；全程本机到 D HDC 转发）。

### 4.2 最终结果：增加合成场景专用“火焰核心像素”防误报（`outputs_dino_http/`）

DINO 把橙色安全锥误报为火；其混淆来自视觉颜色接近。我们**保留原始输出用于对比**，并加一个明确的、可关闭的后处理（`--flame-pixel-filter`）：

- 对每个 DINO `fire` 候选框，计算框内亮黄/白火焰核心像素比例：`(R>0.8 且 G>0.45)` 的像素占比；
- 合成场景中，真实火焰框比例约 **0.45–0.56**，安全锥约 **0.398–0.405**；阈值取 **0.43**。
- 比例 <0.43 的 fire 框记为 `suppressed_detections`（本合成场景逐帧都恰好只抑制安全锥的误报，共 **12** 个；没有抑制真实火焰）。
- 这是**针对合成渲染颜色/本场景调试的启发式门控，不是通用火检算法**；换真实视频/相机必须重新验证或关闭。原始未过滤结果保留了 DINO 的实际误报，不隐藏。

过滤后最终指标（`outputs_dino_http/metrics.json`）：

| 类别 | TP | FP | FN | Precision | Recall | 融合坐标误差 mean/max |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| fire | 12 | 0 | 0 | 1.00 | 1.00 | **0.351m / 0.493m**（地面/托盘支撑点；非火焰表面回波） |
| person | 24 | 0 | 0 | 1.00 | 1.00 | **0.0108m / 0.0113m**（点云深度簇质心） |
| smoke | 12 | 0 | 0 | 1.00 | 1.00 | 无直接3D坐标（LiDAR对烟无回波；关联火事件 EV-01） |

- 最终 12 次 `elapsed_ms`：**mean 216.2ms，P95 248.4ms，max 267.3ms**（约 4–5次/秒的单请求推理能力）。
- 融合事件（`outputs_dino_http/events.json`；`coordinate_status=simulated_scene`）：

| 事件 | 目标 | 帧数/均值置信度 | map xyz (m) | 虚拟 WGS84 | 位置来源 |
| --- | --- | --- | --- | --- | --- |
| EV-01 | fire | 12帧 / 0.414 | `(-0.15, 3.50, 0.00)` | `(31.2304474, 121.4736994)` | `pointcloud_ground_surface_inside_bbox` |
| EV-02 | smoke | 12帧 / 0.484 | 无直接3D | — | `no_direct_lidar_surface_for_smoke`；关联EV-01 |
| EV-03 | person | 12帧 / 0.847 | `(2.20, 2.54, 0.93)` | `(31.2304388, 121.4737241)` | `pointcloud_bbox_depth_cluster_centroid` |
| EV-04 | person | 12帧 / 0.782 | `(-2.45, 1.34, 0.92)` | `(31.2304280, 121.4736753)` | 同上 |

- GT 火源基部 `(-0.15,3.15,0)`，最终火源估计平均偏后约 **0.35m**；GT 人物落脚 `(-2.45,1.35)`、`(2.20,2.55)`，点云质心 XY 误差约 **1cm**。  
  火源误差来自 LiDAR 看不到火焰/烟、只能用检测框内地面/托盘支撑点近似；这是合理演示精度，不是消防级定位。
- 最终标注：`outputs_dino_http/annotated_demo.gif`、`overlays/frame_*.jpg`；点云+事件地图：`outputs_dino_http/map_view.png`。

### 4.3 其他对照（已与细化后的 GT 重跑）

- **Oracle**（`outputs_oracle/`，只用GT框，非模型）：fire/person/smoke 均 precision=recall=1；fire坐标误差0.213m，person0.0123m。用于证明几何链路。
- **真实 RKNN YOLOv5s**（`outputs_rknn_yolo/`）：板载 demo 每帧50次平均约30.4ms；person仅检出 person_2（TP12/FP1/FN12, precision0.923, recall0.5；坐标误差0.0118m），火/烟 recall=0（COCO无此类）。  
  说明传统 COCO 小检测器不适合本任务；XH2 DINO开放词汇路线有效。
- **DeepSeek API**：未用；若需要，`--backend deepseek` + ignored Key 可用（mock已验证解析），但云端非端侧。

---

## 5. 算法说明

1. **2D→3D 人物**：把点云按 `K,R,C` 投影到当前帧；取检测框内点；对深度做0.25m直方图，选峰值+相邻显著bin的深度簇，剔除人物后面的墙/地面；簇3D均值为人物位置。本场景质心 z≈0.92m，XY误差≈1cm。若无点，fallback到检测框底部射线∩地面。
2. **2D→3D 火源**：LiDAR对火焰/烟无有效回波；取框内 `z<0.16m` 的地面/托盘支撑点中位数作火源基部 `(x,y,0)`。这是近似，本场景误差约0.35m。无地面点则fallback到底部射线∩地面。
3. **烟**：不伪造3D点；`map_xyz=null`，`position_source=no_direct_lidar_surface_for_smoke`，并关联同帧火事件。
4. **跟踪/事件**：类内IoU greedy跟踪、最多2帧丢失、NMS；输出事件起止、均值置信度、平均坐标、坐标来源。
5. **虚拟地理坐标**：map XY 以模拟锚点 `lat0=31.230416,lon0=121.473701,heading=0` 近似换算 ENU→WGS84；输出 `status=simulated_anchor`；**不是实测经纬度**。
6. **点云**：静态地图 PCD+人物动态点+小噪声；火/烟不生成点。真实点云/相机标定替换方式见下。

---

## 6. 运行命令

```powershell
cd F:\work\OpenHarmony\20261219\simfire
$py='C:\Users\63558\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
# 已保存结果的真实主路径（需 D 上 HTTP 服务与 fport 18083->8083）
& $py scripts\run_pipeline.py --backend dino_http --dino-url http://127.0.0.1:18083 --flame-pixel-filter --out outputs_dino_http
# 未过滤原始 DINO 对照
& $py scripts\run_pipeline.py --backend dino_http --dino-url http://127.0.0.1:18083 --out outputs_dino_http_raw
# 几何台架（仅GT）
& $py scripts\run_pipeline.py --backend oracle --out outputs_oracle
# 真实RKNN YOLOv5s部分NPU基线
& $py scripts\run_pipeline.py --backend rknn_yolo --out outputs_rknn_yolo
```

D 板 DINO 服务启动/停止脚本在本目录：
- `scripts/dino_http_server.py`、`scripts/run_dino_http_on_D.sh`
- 已复制到 D：`/data/local/tmp/simfire_dino_20261223/`（含 wrapper+原服务副本+`ros_env.sh`）。
- 复测时在 D 上执行 `run_http.sh`，PC 上 `hdc -t 10.77.0.14:8710 fport tcp:18083 tcp:8083`。测完请重置 port forward，避免占用 D 的 XH2 NPU。
- D 上原 `students/student04/.../grounding_dino_infer` 数据未被修改；本次临时进程已停止，`18083` 转发已移除，其他板（包括 USB 目标）未修改。

---

## 7. 输出清单

```text
simfire/
├── README.md
├── .gitignore
├── scripts/
│   ├── scene_spec.py / generate_scene.py / build_cloud.py
│   ├── geometry.py / detectors.py / visualize.py / run_pipeline.py
│   ├── dino_http_server.py / run_dino_http_on_D.sh
├── upstream/dino_service/          D 板服务源文件只读副本（Apache-2.0 LICENSE 随附）
├── data/                           frames, gt, map, scans
├── outputs_dino_http/             ★真实DINO最终结果（过滤安全锥误报）
│   ├── annotated_demo.gif, raw_demo.gif, map_view.png, overlays/frame_*.jpg
│   ├── detections.json, events.json, metrics.json
├── outputs_dino_http_raw/         真实DINO未过滤原始结果（含安全锥误报）
├── outputs_oracle/                几何台架（GT框，非模型）
├── outputs_rknn_yolo/             真实RKNN YOLOv5s部分NPU基线
├── outputs_deepseek/              仅Key缺失证据（未使用）
└── logs/                          渲染/点云/DINO请求/实验/pipeline日志
```

---

## 8. 局限与后续

- **合成场景专用**：所有RGB/点云/位姿/GT/锚点均模拟；人员/火为风格化Blender物体。DINO结果与阈值/门控仅对本场景验证，不能当作真实火场精度。
- **火焰核心像素门控非通用**：0.43阈值针对本合成渲染调过（真实火图/相机需重新校准或去掉），未过滤的原始DINO误报保存在 `outputs_dino_http_raw/`。
- **火源位置是近似**：LiDAR看不到火焰/烟；用地面/托盘点估计误差≈0.35m；真实烟雾无回波时无法仅靠点云给出火点。真实测量需要相机-雷达外参标定、时间同步、可能的深度/RGB-D/热成像或射线-场景求交。
- **虚拟地理坐标**：经纬度由模拟锚点换算；真实经纬度需GNSS/RTK/已知地图原点与朝向。
- **实时性**：本板真实DINO单请求约0.20–0.27s（约4–5fps，不含取帧/传输/排队）；离线视频抽帧演示足够，高速摄像头需跳帧/跟踪或专门微调检测器。DINO与Qwen等大模型共享XH2时并发性能未测，建议串行/错峰。
- **未接入 ClawMate**：这是一个独立端侧原型；尚未把 DINO HTTP 结果接入 ClawMate 的 Agent/UI，也没有改原交付包/HAP。
- **依赖 D 板的临时副本**：D 上 `/data/local/tmp/simfire_dino_20261223/` 可复现；别的板只缺 tcim_lite 包/权重，如迁移需从 D 复制相应运行时或通过 D 服务；不要破坏 student04 原 release。
- **DeepSeek**：适配代码已具备但未真实调用（无Key）；云端延迟/网络/成本/框质量均不适合作为端侧NPU主链路。
