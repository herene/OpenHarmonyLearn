# 真实视频 DINO 检测与录屏结果（2026-12-24）

输入由用户提供：

- `F:\work\video_prase\search_feed.mp4`：1920×1080 / 30 fps / 19.9 s（航拍森林，后段可见一个人）
- `F:\work\video_prase\fire_feed.mp4`：1920×1080 / 30 fps / 14.87 s（航拍火场：明火 + 浓烟）

模型仍是 **D 板 `10.77.0.14:8710` 的 XH2A NPU + GroundingDINO-tiny-360p**，使用 D 板已有 `tcim_lite` 推理服务；本轮没有安装任何 PyTorch/Transformers，也没有使用云端。

## 直接看结果（最推荐）

1. **桌面录屏**（1920×1080 / 15 fps / 24 s，gdigrab 实际录屏）  
   [screen_record_search_fire_dino.mp4](screen_record_search_fire_dino.mp4)  
   画面左边 `search_feed`：人框（绿色）+ 人像局部放大框；右边 `fire_feed`：火框（橙色）+ 烟框（白色）。  
   注：录屏是结果播放窗口的前 24 秒实际桌面采集；完整覆盖请看下面的两个完整标注 MP4。
2. **完整 30 fps 标注视频**（全时长、原 1080p 视频上叠加真实 DINO 框）  
   - [search_feed_annotated.mp4](real_runs/search_feed/search_feed_annotated.mp4)（19.9 s；绿色 PERSON 框 + 右上局部放大）
   - [fire_feed_annotated.mp4](real_runs/fire_feed/fire_feed_annotated.mp4)（14.87 s；橙色 FIRE 框 + 白色 SMOKE 框）
3. 预览静帧：
   - [search_feed/result_preview.jpg](real_runs/search_feed/result_preview.jpg)
   - [fire_feed/result_preview.jpg](real_runs/fire_feed/result_preview.jpg)
4. 逐帧检测 JSON / 事件：
   - [search_feed/final_detections.json](real_runs/search_feed/final_detections.json)
   - [fire_feed/final_detections.json](real_runs/fire_feed/final_detections.json)
   - [final_summary.json](real_runs/final_summary.json)

## 怎么跑的

- 两路视频均按 **5 fps 抽帧**（30 fps 源每 6 帧取 1 帧）：
  - fire_feed：75 个样本（0.0–14.8 s）
  - search_feed：100 个样本（0.0–19.8 s）
- 真正调用 D 板 HTTP `/detect`，模型是板载 **GroundingDINO-tiny-360p W8A8**（provider `ohos-xh2a-tcim-lite`）。
- 模型输入为 **640×360**（模型原生画布；把 1080p 输入缩到640×360再送给 DINO，避免板端重复处理大图，单次约220 ms）。

### fire_feed

- Prompt：`fire. thick smoke.`
- DINO 返回阈值：0.20；最终每帧取 **1 个最高分 fire 框 + 1 个最高分 smoke 框**，显示阈值 **≥0.30**。
- 检测覆盖（按抽取的75帧统计）：
  - **FIRE：75 / 75 帧**，0.0–14.8 s 全程，平均置信度 **0.459**（0.337–0.589）
  - **SMOKE：75 / 75 帧**，0.0–14.8 s 全程，平均置信度 **0.606**（0.359–0.796）
- 平均模型 elapsed：**223.4 ms/帧**。
- 说明：原始 DINO 同时会输出多个重叠的烟框/火框；最终视频只显示每类最高分的主框。原始响应保留在 `real_runs/fire_feed/raw_dino_final_prompt.json`。真实视频没有人工标注 GT，这里“75/75”是检出覆盖，不是准确率/召回率。

### search_feed

此人非常小（1080p 中约十几到几十像素高）；直接把整帧缩到 DINO 的640×360画布时，DINO 前面漏检、后半段才可靠检出人。因此同一个模型做了**中心局部放大**：

- 从原始1920×1080裁出 `x=640..1280, y=360..720` 的 640×360 中心区域（原比例1:1，人相对全帧放大约3倍），送 DINO。
- Prompt：`person.`；DINO 返回阈值 0.20，候选 score≥0.25；每帧取最高分框；用 IoU 跟踪保留最长一条连续轨迹（允许2样本短暂丢失），过滤早期低置信度、不连续的背景误检。
- 结果：
  - **PERSON：86 / 100 样本**，时间 **2.8–19.8 s**（从视频约第14个样本起），平均置信度 **0.617**（0.293–0.933）
  - 画面上只在这86个采样时刻画绿框；前2.8 s显示“SEARCH ZOOM | scanning…”，不画框。
  - 右上角是**人像局部放大**（取原帧围绕检测框的方形区域放大到360×360），方便看清小框确实框住人；主画面上的框是真实模型框映射回1920×1080后的坐标。
- 平均模型 elapsed：**222.7 ms/帧**。
- 原始全帧直跑结果保留在 `real_runs/search_feed/raw_dino_responses.json`；原始中心放大响应在 `raw_dino_center_zoom.json`。没有人工GT，86/100是“有框的样本覆盖”，不等于准确率。

## 重要限制

- 本轮是**真实视频的2D检测**：**没有**这路真实视频的相机内参/位姿/深度/点云，所以**没有伪造3D map或经纬度**。只输出原图像素 bbox、类别与置信度。
- 没有人工标注GT；不能给出precision/recall。DINO 对橙色物体/复杂背景仍可能误报；search_feed 全帧直跑的低阈值结果中就存在整帧/背景误报，所以用了分数+时序轨迹筛选。
- 置信度整体不算高（fire 0.34–0.59，smoke可到0.80，person后段可达0.93）；这是实际结果，不做分数美化。
- 24 s桌面录屏是实际屏幕捕获，不是把视频文件改名；但录屏中播放器帧调度比实时慢，主要展示前段；完整时间轴以两个 annotated MP4 为准。
- 运行完成后已停止 D 上的临时 Python DINO 进程并移除 `18083->8083` 端口转发；未修改用户原有的 DroneRescue 窗口/工程。

## 复现脚本

- `scripts/prepare_real_video.py`：OpenCV 抽5fps原帧 + 640×360模型输入
- `scripts/finalize_real_results.py`：真实 DINO 原始响应的阈值/主框/局部放大映射/时序轨迹 → final_detections.json
- `scripts/render_real_videos.py`：把最终检测框叠回原始1080p/30fps视频，写 annotated MP4 与 preview JPG
- `scripts/play_result_dashboard.py`：Tkinter 两路并排播放窗口（用于录屏）
- 日志：`logs/real-raw-sweep.log`、`logs/real-fire-final-sweep.log`、`logs/real-search-center-zoom-sweep.log`、`logs/real-render.log` 等
