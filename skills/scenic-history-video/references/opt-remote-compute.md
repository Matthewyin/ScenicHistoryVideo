# 可选模块：远端算力分工、增量同步与并发保护（Step 2–5）

> **加载条件**：当工作区 `.env` 或 `AGENTS.md` 配置了 `REMOTE_COMPUTE_SSH` 远端算力与常驻语音节点时加载。所有连接地址、工作根目录与工具路径一律从工作区 `.env` / `AGENTS.md` 读取，**严禁将私有 IP、账号或个人挂载盘符写进技能文件，严禁向远端拷贝云端 API Key（如 `OPENAI_API_KEY`）或外置公版素材总库**。

---

## 一、本机“留”与远端“迁”边界

- **留在本机**：
  1. 立项考证、`PD_MATERIALS_ROOT` 外置/本地公版库 `rg` 检索与 `research/pd-previews/` 候选小图裁切；
  2. 口播文案定稿、向远端常驻语音服务发起 HTTP 合成/对齐请求；
  3. **所有调用云端 API 的请求**（历史古地图云端去缝设色/生成宏观 `LOD-0`、Step 6 可选生成 `3:4` 封面无字底板 `*-raw.png`；若宏观 `LOD-0` 云端较慢，主会话先用本地确定性脚本秒出局部去缝底图推远端解锁 ④ 路 `--mode qc`）；
  4. 入镜静态图净边与现代实景图人脸/车牌马赛克脱敏；
  5. 各阶段独立目视审核、Stage 3.2 样张拍板、Step 4 用户逐段审看 `chunk_0k_preview.mp4` 拍板、Pixabay 选曲确认及 Step 6 标题/文案/封面真迹嵌回与终版归档。
- **迁往远端算力节点（`REMOTE_COMPUTE_SSH`）**：
  1. **常驻语音服务（Step 2）**：`TTS_BASE_URL`（`:8000`）与 `ASR_BASE_URL`（`:8001`）；
  2. **Blender 工笔 3D 全流程（Step 3–4）**：`REMOTE_BLENDER_BIN` 执行单进程 `--mode qc`（仅拉回接触总表）、Stage 3.2 拍板后双进程（`≤ 2`）批渲及 `--shot <shot_id>` 单镜返修——**序列帧 `gongbi_assets/` 直接驻留远端磁盘就地消费，不跨网拉回本机**；
  3. **OSM 三层 LOD 矢量栅格化（Step 3）**：`REMOTE_PYTHON_BIN` 跑 `Matplotlib` 输出分层高分底图；
  4. **视频静音去台标与 `30/1` CFR 清洗（Step 3）**：`REMOTE_FFMPEG_BIN` 执行，本机仅拉回抽帧验真图；
  5. **分段 2D 多进程渲染与 `--domcheck`（Step 4）**：远端逐段产出 `chunk_0k_video.mp4`（留远端待拼）与 `chunk_0k_preview.mp4`（**每段仅拉回轻量 `preview.mp4` 与甜区抽帧拼图供审片**）；
  6. **无损流拷贝总装、整轨 `loudnorm`、压水印与客观机检（Step 5）**：远端就地完成并跑 [qc_video_master.py](../scripts/qc_video_master.py)，本机终审 `PASS` 后拉回干净母版、水印版与 `.srt`。
- **算力路线约束**：不在 `64GB` 统一内存主机上硬跑 `14B` 级本地视频扩散模型（如 `Wan2.1 FLF2V`，耗时长易 swap 且古建形制失真），远端 GPU 聚焦零成本、形制 `100%` 可控的 Blender `Cycles + Freestyle`。

---

## 二、环境预检、增量同步与常驻服务保护

1. **开工预检与阻塞即停**：读取 `REMOTE_COMPUTE_SSH`、`REMOTE_COMPUTE_WORK_ROOT`、`REMOTE_BLENDER_BIN`、`REMOTE_PYTHON_BIN`、`REMOTE_FFMPEG_BIN`、`REMOTE_FFPROBE_BIN`（HyperFrames 路径可用 `HYPERFRAMES_FFMPEG_PATH / FFPROBE_PATH / BROWSER_PATH`）；核验免密登录（不绕过主机密钥检查）、磁盘空间、GPU 渲染、中文字体（`NotoSansSC-Bold`、`LxgwWenKai`）与双猫精灵资源，在 `$REMOTE_COMPUTE_WORK_ROOT/projects/<project-slug>/` 建独立项目目录。**本机未装 Blender 且远端任一环节阻塞时，直接停在当前步骤报告卡点，严禁擅自本机安装 Blender 或降级为 2D 纸片动画**。
2. **文件前缀白名单增量同步（严禁 `rsync --delete`）**：按[跨机复现规范](./video-production/reproducibility.md)先核对输入摘要，仅推送渲染必需的白名单输入（本片 `design-tokens.json`、分段时间表、打码后入镜照片、古地图底图、OSM JSON 缓存、配音母带/BGM 与渲染脚本）；**并行期跨机同步必须指定精确文件路径或互不相交的前缀白名单执行 `rsync -av`，严禁对共享 `assets/` 或 `render/` 附加 `--delete`**，防远端实测地图与本机脱敏图互删。
3. **并发配额与常驻语音保护**：
   - **Stage 3.1 窗口**：锁死 **`1 CPU`（`Matplotlib`）+ `1 GPU`（单进程 `Blender --mode qc`）** 轻量配额，确保 `local.llm.tts`（`:8000`）与 `local.llm.asr`（`:8001`）的 `mlx_audio.server` 零抢占、零抖动；
   - **Stage 3.2 拍板后**：才放开双进程（上限 `≤ 2`）Blender 并发批渲；
   - **远端附加验收与收尾**：冻结输入先跑覆盖切镜/插片边界短样及 `Chunk 01` 实测中文字形与 CFR，逐段拍板后再总装；收尾仅在授权范围内清理本片临时拆分目录与 `preview` 文件（保留终版对应的 `chunks/chunk_0k_video.mp4` 与 `gongbi_assets/` 供秒级局部返修），并实测 `:8000` / `:8001` 端口健康在线。
