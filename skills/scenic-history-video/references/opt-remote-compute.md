# 可选模块：远端算力分工、增量同步与并发保护（Step 2–5）

新正片执行 [2.3.4 逐句分镜与实帧复核](director.md)，按原审批顺序推进。仅在明确授权后按 [gflow 准入与复用](director.md#gflow-准入与复用)使用指定节点已有登录。禁止传密钥，结果不明不重发。

[独立老照片短片](archival-video.md)在同级 -archival 目录执行 archival run。只在核准选片后同步脱敏选片证据与已核验素材，限一首合规纯器乐。节点只开放 archival plan、batch、samples、render、master，预检不访问语音和 Blender。只回传本版文件，封面确认和文案留本机。下文有关独审、配乐、样张和逐段确认的步骤只用于正片。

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
2. **文件前缀白名单增量同步（严禁 `rsync --delete`）**：按[跨机复现规范](video-production/reproducibility.md)先核对输入摘要，仅推送渲染必需的白名单输入（本片 `design-tokens.json`、分段时间表、打码后入镜照片、古地图底图、OSM JSON 缓存、配音母带/BGM 与渲染脚本）；**并行期跨机同步必须指定精确文件路径或互不相交的前缀白名单执行 `rsync -av`，严禁对共享 `assets/` 或 `render/` 附加 `--delete`**，防远端实测地图与本机脱敏图互删。
3. **并发配额与常驻语音保护**：
   - **Stage 3.1 窗口**：锁死 **`1 CPU`（`Matplotlib`）+ `1 GPU`（单进程 `Blender --mode qc`）** 轻量配额，确保 `local.llm.tts`（`:8000`）与 `local.llm.asr`（`:8001`）的 `mlx_audio.server` 零抢占、零抖动；
   - **Stage 3.2 拍板后**：才放开双进程（上限 `≤ 2`）Blender 并发批渲；
   - **远端附加验收与收尾**：冻结输入先跑覆盖切镜/插片边界短样及 `Chunk 01` 实测中文字形与 CFR，逐段拍板后再总装；收尾仅在授权范围内清理本片临时拆分目录与 `preview` 文件（保留终版对应的 `chunks/chunk_0k_video.mp4` 与 `gongbi_assets/` 供秒级局部返修），并实测 `:8000` / `:8001` 端口健康在线。

## 2.0 节点使用与恢复

使用 [README](../README.md) 的命令。项目短名 `slug` 只用小写字母、数字和连字符。新片先用独立短名核对节点工作目录，禁止指向他片。SSH 用已有主机密钥与 BatchMode。配置只读取白名单项，不执行环境文件内容。

- `scenic_run remote preflight` 核对磁盘、Python 依赖、FFmpeg、Blender Metal、字体、配置的双猫及语音服务接口。上机前人工核对节点负载与可用空间。生产期维持两项常驻服务。
- `scenic_run remote push scenic.json design-tokens.json render-manifest.json research/资料阶段计划.md` 初次同步。先确认计划可跨机，只留必要资料。以后仅列明确的素材或输入路径。运行时白名单脚本及公共检查器随命令按 SHA-256 增量部署。节点不依赖本机历史项目、其他 Skill 或环境文件。工作清单已在远端更新后不要重复推送本机旧清单。
- 推送前先按 1 MiB 分块生成本机私有临时副本并计算 SHA-256。许可、登记、审批和元数据都核对待发副本。开始 SSH 前移除副本路径，保留只读文件描述符发送同一份字节。源文件在冻结途中变化会停止本次操作，冻结后更换源文件不会改变在途内容。为整批文件预留本机临时盘空间和可用文件描述符，不足时按明确清单分批。
- 引擎直接用 SSH 流传输逐个普通文件，限定可用根、扩展名、已登记母带和已核验净图。文本再检查常见凭据格式，二进制检查文件头。素材还查台账、授权、隐私、摘要和容器元数据。没有目录镜像或删除逻辑。唯一允许的链接为共享曲库下已确认的单曲。核对曲库同一性、总账商业复用状态与哈希、片内分账、bgm 数组中的 file 和 sha256，先取得 [music-序号 决定](../README.md#送审与证据)，再逐次用 `scenic_run remote push bgm/文件名` 发送单首实体。多跳链接、整库或一批多首会被阻止。节点计划读取普通文件，本地计划按摘要物化单首。不得把凭据写进照片元数据、代码、配置、素材说明或命令行。自定义代码和素材需先人工核查。
- `scenic_run remote run <阶段> ...` 只能运行 maps、assets video、sandbox、plan、render、master 或上列 archival 子命令。传输和阶段执行互斥。中断时先运行 `scenic_run remote status` 与 `scenic_run remote log`，核对锁和最近日志。排除在途任务后重跑同一命令。输入相同的三维逐帧核验，完整分段核验视频、预览、拼图后复用。重跑总装新建版本。
- `scenic_run remote pull render-manifest.json` 回传清单。其他输出逐个列完整的相对路径。若本机同名内容不同，生成带摘要前缀的副本，不能直接视为当前版。核对后按版本归档。三维批渲序列留在节点。每次均检查源、传输、目标摘要。
