# 真实视频边缘检测与录屏结果（2026-12-24，YOLO-search 版）

输入：`F:\work\video_prase\search_feed.mp4`（1920×1080/30fps/19.9s）与 `F:\work\video_prase\fire_feed.mp4`（1920×1080/30fps/14.87s）。

本轮按角色修正模型：**搜索人用 A 板 RK3588 内置 NPU 的 RKNN YOLOv5s；火/烟仍用 D 板 XH2A 的 GroundingDINO-tiny-360p**。没有 PyTorch/Transformers，没有云端。

## 先看新录屏

- **`screen_record_search_yolo_fire_dino.mp4`**（1920×1080 / 15fps / 58s，本播放窗口的实际桌面录屏）  
  左边：`search_feed` 用 YOLOv5s 的真实 PERSON 框 + YOLO 方形放大输入；约在录屏 30s 后（源视频 t≈10s）开始出现，42s 处可见 **PERSON 0.51**，后面持续到结尾。  
  右边：`fire_feed` 的 DINO FIRE（橙）+ SMOKE（白）框，完整循环。
- 完整时长逐帧标注视频（30fps、原1080p）：
  - [search_feed_yolo_annotated.mp4](real_runs/search_feed/search_feed_yolo_annotated.mp4)：YOLOv5s 人框（42/100个5fps样本，9.8–19.8s）
  - [fire_feed_annotated.mp4](real_runs/fire_feed/fire_feed_annotated.mp4)：DINO 火框+烟框（75/75样本，0–14.8s）
- 预览静帧：
  - [search_feed/result_preview_yolo.jpg](real_runs/search_feed/result_preview_yolo.jpg)
  - [fire_feed/result_preview.jpg](real_runs/fire_feed/result_preview.jpg)
- JSON：
  - [search_feed/final_detections_yolo.json](real_runs/search_feed/final_detections_yolo.json)（当前搜索路）
  - [fire_feed/final_detections.json](real_runs/fire_feed/final_detections.json)
  - [final_summary.json](real_runs/final_summary.json)

## 旧版已备份

`backup_20261224_before_yolo/` 保存了改动前的文件：

- `screen_record_search_fire_dino.mp4`（旧版录屏：搜索也是 DINO）
- `real_runs__search_feed__search_feed_annotated.mp4`（旧版 search DINO 完整视频）
- `real_runs__search_feed__result_preview.jpg`
- `real_runs__search_feed__final_detections.json`
- `REAL_VIDEO_RESULTS.md`

旧的 `real_runs/search_feed/search_feed_annotated.mp4` 以及旧 `final_detections.json` 也保留在原处，没有被覆盖。新 YOLO 结果是独立文件（文件名带 `_yolo`）。

## search_feed：A 板 RK3588 / RKNN YOLOv5s

- 板：**A = `10.77.0.11:8710`，角色 search/drone_01**，运行的是内置 `/vendor/bin/rknn_yolov5_demo` + `/vendor/etc/models/yolov5s-640-640.rknn`（COCO80）。
- 抽样：5fps，共100个样本。
- 重要发现：这个人很小，全帧1920×1080直接给YOLO、DINO式640×360中心放大、96/128等更紧裁剪都**没有检测框**；最后使用 **192×192 方形中心裁剪（原图 x864..1055, y444..635，围绕960,540），放大到640×640**（人约放大3.33倍、保留上下文）后，YOLOv5s 才能检出。模型/运行时/阈值都没有换；这是输入预处理（局部放大）。
- 映射：YOLO返回640×640框，映射回原图 `orig = (864,444) + box*(192/640)`。
- 真实YOLO输出（demo自带阈值，未额外人为加框）：
  - **42 / 100 个样本**有人框
  - 时间 **9.8–19.8 s**（前9.8s无输出；9.8s后仍有9个样本因demo未输出而无框）
  - 置信度范围 **0.163–0.875**，平均 **0.471**
  - demo自身50次循环平均推理 **32.39 ms/图像**（30.15–35.04ms；仅模型运行，不含启动/加载/HDC）
- **局限**：YOLO只覆盖后约一半视频，且输出不连续；前10秒没有人框是真实模型没检出，不是漏画。没有人工GT，不能报准确率/召回率。若要让YOLO更早/更连续，需要更强模型、多尺度/多裁剪融合或专门微调，不能靠画假框。
- 复现：
  - `scripts/run_yolo_search_real.py`：A板跑100帧真实 `rknn_yolov5_demo`
  - `scripts/render_yolo_search_video.py`：把YOLO框和640×640方形放大输入叠回原1080p视频
  - 日志：`logs/real-yolo-search-full.log`、`logs/real-yolo-variants.log`、`logs/real-yolo-sq192-selected.log`、`logs/real-render-yolo.log`

## fire_feed：D 板 XH2A / DINO（保持不变）

- Prompt：`fire. thick smoke.`；DINO返回阈值0.20；显示取每帧最高分fire、最高分smoke且score≥0.30。
- 75个样本全部有框：fire 75/75（均值0.459，范围0.337–0.589），smoke 75/75（均值0.606，范围0.359–0.796）。
- 平均DINO elapsed约223.4ms/帧（仅模型服务返回的推理统计）。
- 真实结果原样显示，无分数美化；原始响应在 `real_runs/fire_feed/raw_dino_final_prompt.json`。

## 通用边界

- 真实视频只做2D bbox；没有相机内参/位姿/深度/点云，因此没有伪造3D坐标或经纬度。
- 没有人工标注GT，上述均检出覆盖与置信度统计，不是准确率/召回率。
- 原用户DroneRescue窗口未修改；我的播放窗口已关闭。D上临时DINO服务与18083端口已停止/移除；A上仅通过HDC `file send` 临时传输测试图片并调用厂商demo，未重启/改动A的模型文件。
