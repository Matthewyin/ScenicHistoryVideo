---
name: scenic-history-video
description: 策划和制作景点历史、古建与人文地理科普短视频。适用于按地名或白塔、城门系列做一期，挖掘文化与集体记忆、设计老照片互动、联动往期、从评论中挖掘新选题、比较叙事方案和开场，撰写口播、核验历史画面，单独补做无口播老照片短片，或完成配音、地图、三维沙盘、分段渲染、封面发布稿、公众号老照片贴图草稿及审核后的视频号和小红书视频草稿。
---

# 景点历史科普视频全链路（Scenic History Video）

古建完整制作默认用一次考证交付正片、独立无口播老照片短片和公众号贴图。正片按下述阶段送审。老照片短片只请用户看两次，先看入选照片及地点、年代，最后看合成好的封面。两支视频各有封面与发布文案。贴图按正片终审结果独立处理，上传仍须在原授权范围内。只咨询或只做一项时不触发整套制作。旧片补做直接读[老照片短片](./references/archival-video.md)，不要求重建正片或配音。

将一座或多座历史景点、古建或地标，从零产成可直接发布到小红书、视频号等平台的 `9:16` 竖屏科普视频、三层标题、`3:4` 封面与上架文案包。 成片终审通过后，按首次出场顺序整理老照片，再补充未入片的相关馆藏照片，写入 `发布稿.md` 并在本机存入微信公众号贴图草稿箱。

> **正片顺序**：史实一审 → 创作策划与用户选向 → 口播二审 → 配音锁轴 → 分镜与样张核真 → 按章节分段渲染、独立审核与用户逐段确认 → 全部通过后无损流拷贝总装。

只给地名（如「来吧，朝阳门」）也按新片流程启动。按 Phase 0 确认缺少的立项信息，主动找故事和往期，不要求用户先写大纲。只要策划时交付到 Step 1.5 为止，明确标出未经一审的初步判断。单项咨询、指定稿件润色、评论复盘、已定稿续制或成片贴图只走相关环节，不重开选题。

### 2.4.2 古建新片

涉及城门、古塔、寺观、官式木构、复原或构件辨认时，先按[古建分册](references/architecture.md)选择专题、核对原件。同级已安装的 `chinese-architecture` 可辅助定位资料。新正片初始化加 `--architecture`，结构镜再加 `--with-3d`。短片独立配置加 `"architecture":true`。按单体分期核实来源，把设计功能和故事纳入原选向，沿事实号、可见细节、动作词点跟到样张和解码实帧。现有项目和非古建不自动开启。

### 可执行入口

新正片从 Step 1.5 开始执行[逐句分镜与实帧复核](references/director.md)。新建目录自动设置 director 为 true，先预判六类画面，保留原首屏和正文结构，按语义句及动作编号，锁轴后逐词定位。历史事件显标 AI 绢本示意，严禁长地图替代人物行动。北京覆盖区用 1750《乾隆京城全图》，非覆盖区用相应年代史图。新三维镜头 Stage 3.2 同看静态和短动态，关键运动原生 30 fps。正片实帧证据纳入原逐段独审和用户确认。老片不自动迁移。

先读当前阶段分册里的命令。统一入口 [scripts/scenic.py](scripts/scenic.py) 在本片目录运行，按需加载 [引擎模块](scripts/engine)。各审批点先按 [送审与证据](README.md#送审与证据) 绑定原始决定和本版文件。部署、回归与迁移见同页。新片补全初始化的 scenic.json，旧版字段见 [续制配置](examples/scenic.json)，专属镜头放本片 `custom.py`。正片的原初始化、独立审核、选声、样张、逐段确认、版本保护、微信本地整理和终审门禁继续生效。禁止用测试模式制作生产片。

### 仅升级后新立项的完整制作

按[新片制作补充流程](references/video-production/reel.md)在原节点运行 [reel.py](references/video-production/scripts/reel.py)。在制、冻结、续作、旧片补做及单项任务沿旧流程，不迁移、不补审。
- 立项 find 同类案例、实耗、可复用视听素材及获准反馈。Step 1.5 写情绪、三个记忆点、开场、高潮与留白。批量前用代表镜定调。城门用全景、建筑细节和历史故事。历史复原先查档案与许可，再跑 frames，gflow 只走原逐单许可和实时核价的同项目首图，双帧仅规划。
- 用本片参数和分镜，草案期有配乐才按需 timing，只调自由窗。mix 预演核对事件与口播避让。Stage 3.2 将代表镜 tone、全片 board 和低成本动态预演一并送原审看，保持 3–7 张样张。Step 4 每章单独冻结、并审、用户逐段放行，前段未过绝不启动下段。
- 原适用节点按已批分工 freeze 同版，工程和审美各自独立，经理 check 合并意见，执行返修。保留原跨厂商选型审批、预算、独立终审和用户确认，不增加用户审看。Step 6 在原主题、优设标题黑和系列题签下用 covers 重排 3:4、4:3、16:9，实看缩略图，不扩大发布范围。收尾 archive 并 find 回查。独立老照片短片只用 archival 自动核对选片原件、分镜、时长与系列版式，古建和相关空间为主体。只确认选片和成品封面两次，中间全自动，不定调送审、不派独审、不并审、不生成、不改自动配乐和原成图。公众号贴图独立照旧。

### 制作时按阶段查阅

用户当前指令优先于 Skill。原初始化命令同时建立[本片设计参数](references/video-production/design-tokens.md)、`render-manifest.json`、`DECISIONS.md`、`HANDOFF.md`，已存在的文件保留。只做咨询、考证或文案时无需初始化。Step 1–4 用事实编号串起出处、口播、词点、地图锚点和成片帧。每段确认绑定实际审看的版本，变更只重审受影响部分。

**可选 GSAP 动效 1.0**　正片 Step 3 锁轴后给 scenic.json 的目标镜加 motion。定位镜沿用地图图钉与核准折线，原貌镜只叠可核实的指示，不改原照。沿用原 plan、样张、逐章 domcheck、实帧取证与总装。老照片短片及 gflow 逐单授权照旧。将 S 指向本技能目录，在片内运行 `python3 -B "$S/scripts/motion.py assets/move.json`，见[七项动效、适用边界和复验命令](references/video-production/motion.md)。未选镜头不填该字段。

按需查[公共规范](references/video-production/README.md)。分镜或获批派发时补齐[任务书](references/video-production/shot-contract.md)，跨机装配前[冻结输入](references/video-production/reproducibility.md)，分段与续渲前[检查清单](references/video-production/render-manifest.md)，送审时[分级复检](references/video-production/review-protocol.md)，切换阶段或中断时[记录决定与恢复点](references/video-production/handoff.md)。沿用本流程的预算、审批和审核分工。

---

## 全局默认约定（用户当前明确指令可随时覆盖）

- **成片背景色**：每部新片立项时，从城砖青灰 `#254F60`、墨灰 `#333330`、深茶褐 `#654020` 中等概率随机选一款。每款底色搭配固定的主字幕字色和描边色。初始化脚本将三项配色一起写入 `research/资料阶段计划.md`。制作样张、渲染各段和返修时均读取该色值，用于素材四周、顶栏、字幕区和上下避让区的底板。照片、地图和视频素材保留自身色彩。
- **项目目录与版本保护**：`projects/<project-slug>/`；成片按 `v1 / v2 / v3 ...` 递增命名（**绝不覆盖历史版本**）；封面二次合成必须保留原始底图 `*-raw.png`。
- **正片配音选择**：每部有旁白的新片开工先问「本片旁白用人声还是 AI声？」本次请求已明确类别时直接采用。收到「人声」或「AI声」后，在工作区根目录运行 `python3 <skill-dir>/scripts/pick_voice.py "<已确认类别>"`。脚本从 `tts-voice-library/<类别>/` 的直属合格样本中等概率抽取一条。将返回的相对路径记入 `research/资料阶段计划.md`，同一部片的分段、续作和返修沿用该记录。
- **音频声道**：TTS 克隆参考使用 **24 kHz、16 位 PCM、单声道 WAV**，配同名 UTF-8 逐字稿。有声成片统一输出 **48 kHz AAC 立体声（2 声道）**，旁白居中，配乐及环境声保留原有的左右声场。
- **成片硬规格**：`1080×1920`（`9:16`），严格 CFR **`30 fps`（`30/1`）**，`h264 yuv420p tv/bt709/bt709/bt709`，`AAC 48000 Hz stereo`，整轨两遍线性 `loudnorm` 至 `EBU R128 -14.0 ± 0.5 LUFS`、`True Peak ≤ -1.0 dBTP`、`LRA 3.5–7.0 LU`。
- **默认水印**：`@项目账号`，半透明可商用免费艺术字体（如霞鹜文楷 `LxgwWenKai`），置于顶栏右上 **`x: 645..1040, y: 208..260`**（单镜净空，Step 5 在干净母版之上单独压制并支持插片时段动态避让）。
- **本机与远端算力分离**：读取工作区 `.env` 与 `AGENTS.md`（零硬编码私有 IP/密钥）；外置公版库检索、口播定稿、照片净边打码、**所有云端 API 请求（云端 API Key 严禁外传远端）**、各阶段目视审核、用户拍板与 Step 6 封面文案留在本机；当配置了 `REMOTE_COMPUTE_SSH` 时，常驻 TTS/ASR、Blender 工笔 3D、OSM 三层 LOD 栅格化、视频清洗、Step 4 分段渲染与 Step 5 无损总装迁往远端执行（**严禁擅自本机装 Blender 或将 3D 沙盘降级为 2D 纸片动画**），启用时读取 [opt-remote-compute.md](./references/opt-remote-compute.md)。仅在本片明确授权后，通过[远端既有 gflow](references/director.md#gflow-准入与复用)核账、生成日配额单图或同项目首帧视频。新版编辑器默认关闭，按[逐单风险批准](references/director.md#新版编辑器逐单风险批准)另签限时委托后只允许本次视频调用。结果不明只查原单。
- **跨 Provider 异构盲审与派发前人工审批**：技能内不预设固定宿主、模型或推理强度；Step 1 一审、Step 2 二审（满足**“执笔 ≠ 一审 ≠ 二审”**三方底层 Provider 家族异构）、Step 3 ④ 路三维子 Agent 与 Stage 3.2 独立视觉盲审，**每次派发前均须实时拉取可用模型并停下交用户人工确认（严禁自动选型、静默派发或同模型自审）**，统一遵循 [orchestration-and-audit.md](./references/orchestration-and-audit.md)。

---

## 竖屏黄金甜区硬约束（`1080×1920`，全片强制执行）

默认面向**视频号 / 小红书**全宽甜区构图（仅当具体项目显式声明发抖音并需右侧交互避让时，才例外启用窄栏）：

| 纵向区间 (`px`) | 分区 | 硬性规范 |
| --- | --- | --- |
| `y: 0 .. 200` | 顶部平台避让区 | 手机状态栏/搜索栏区；仅底图延展，**`0` 文字 / `0` 水印 / `0` 关键主体** |
| `y: 205 .. 265` | 顶栏统一区 | 左上章节签 `x: 42..560`（连载专题可带轻量进度如`北京内九门 · 第3站`）；右上账号水印 `x: 645..1040`（单镜净空） |
| `y: 280 .. 1410` | **核心视觉甜区（`x: 36..1044`，`1008×1130`）** | 默认全宽满幅**单画面仅 `1` 图或 `1` 视频**，底边锚定 `y ≈ 1380..1410`；**除年代演进镜外一律删除白底/红顶多行 PPT 总结文字卡**；分格等宽对齐 `x: 36..1044` |
| `y: 1420 .. 1490` | 底部主字幕甜区 | 使用本片底色对应的浅色字、深色外描边与柔投影，无底框（粗体 `41px`，居中 `y = 1455`，**单行 `≤ 16` 字（含标点）、停留 `≥ 0.9s`**）；画面文字禁入 `y >= 1412` |
| `y: 1500 .. 1920` | 底部平台避让区 | 平台文案栏与进度条区；仅背景延展，**`0` 字幕 / `0` 正文 / `0` 图源注脚** |

---

## 按需加载路由表（进入对应阶段时再读取，未启用分支零加载）

| 阶段 / 触发条件 | 必读参考分册 | 配套确定性脚本 |
| --- | --- | --- |
| **Phase 0 立项建目录** | 本文件 Phase 0 | [scripts/init_project.py](./scripts/init_project.py) |
| **所有子 Agent / 跨 Provider 盲审派发与验收** | [references/orchestration-and-audit.md](./references/orchestration-and-audit.md) | `shasum -a 256` + 各阶段校验脚本 |
| **Step 1 史实考证、公版库检索与坐标图文反校** | [references/step1-research.md](./references/step1-research.md) | [scripts/check_coords_and_commons.py](./scripts/check_coords_and_commons.py)  · `assets search` |
| **Step 1 调研文化与往期、Step 1.5 选择创作方向** | [references/step1-5-creative.md](./references/step1-5-creative.md) | 主会话整理 `research/创作策划-v1.md`，决定记入 `DECISIONS.md` |
| **新片互动设计、老照片辨认、民谚对照、置顶草稿或评论复盘** | [集体记忆与评论互动](./references/audience-memory.md) | Step 1–2 随选向设计，Step 3–5 核验画面，Step 6 拟追问。有真实反馈时再复盘 |
| **Step 2 口播写稿、首屏钩子绑定与分段 TTS** | [references/step2-script-and-tts.md](./references/step2-script-and-tts.md) | [scripts/check_subtitles_and_copy.py](./scripts/check_subtitles_and_copy.py)  · `voice` |
| **Step 3 双路并行、素材净边打码与双地图 LOD** | [references/step3-assets-and-maps.md](./references/step3-assets-and-maps.md) | `assets prepare · assets video · maps` |
| *└─ 按需：含已毁/剧变古建演变或结构沙盘* | [references/opt-3d-sandbox.md](./references/opt-3d-sandbox.md) | `sandbox` |
| *└─ 按需：配置了 `REMOTE_COMPUTE_SSH` 远端节点* | [references/opt-remote-compute.md](./references/opt-remote-compute.md) | `remote` |
| **Step 4 分段渲染确认 & Step 5 无损总装终审** | [references/step4-5-render-and-master.md](./references/step4-5-render-and-master.md) | [scripts/qc_video_master.py](./scripts/qc_video_master.py)  · `plan · render · master` |
| *└─ 按需：含 Citywalk 实地漫步路线段落* | [references/opt-citywalk-cats.md](./references/opt-citywalk-cats.md) | `maps · render` |
| **古建完整制作 Step 1、1.5、5.5、6 或单补老照片短片** | [references/archival-video.md](./references/archival-video.md) | `archival import · plan · selection · run · publish` |
| **Step 6 三层标题、A–H 封面与发布文案包** | [references/step6-cover-and-publish.md](./references/step6-cover-and-publish.md) | [scripts/check_subtitles_and_copy.py](./scripts/check_subtitles_and_copy.py)  · `cover` |
| **Step 1、3–5 登记老照，终审后生成公众号贴图** | [references/wechat-photos.md](./references/wechat-photos.md) | [scripts/wechat_photos.py](./scripts/wechat_photos.py) |
| **Step 7 视频号和小红书草稿箱** | [双平台视频草稿](references/video-production/platform-drafts.md) | 本机 `$ego-browser` |

---

## 标准状态机与阶段门禁（Phase 0 + Step 1–7）

### Phase 0：立项与目录初始化
1. 与用户确认选题范围、景点清单、**成片档位**（`slice 60–90s` / `standard 2.5–3.5min` / `deep 4–5min`）及短名 `<project-slug>`。
2. 运行 `python3 <skill-dir>/scripts/init_project.py --slug <project-slug> --tier <tier> [--with-3d]` 初始化标准目录树与 `research/资料阶段计划.md`，补齐检索范围、T1/T2/T3 分工与当前执笔模型标识（一审/二审模型留待各自派发前实时拉取供用户确认）。

### Step 1：历史考证、素材快筛与独立一审（读取 `step1-research.md` + `orchestration-and-audit.md`）
- **执行**：并行推进 **T1**（查一级文保批文逐字原名、区分现行/历史门牌、摸清近 2 年开放现状、锁定绑定 OSM 建筑本体的 WGS84 坐标并跑 `check_coords_and_commons.py coords`）与 **T2**（扫 `PD_MATERIALS_ROOT` 剔除 `EXCLUDE / NONCOMMERCIAL / RESTORED` 导出 `research/pd-previews/` RGB 预览，外部缺镜跑 `check_coords_and_commons.py commons` 前置验活，一手古图/原印题签双向反校空间形制）。
- **产出**：`research/资料笔记.md`（含 `4–12` 条《史实防错红线清单》）+ `research/本地素材盘点与缺镜清单.md` + `research/审核记录-资料阶段.md`。 真老照片按[贴图规范](./references/wechat-photos.md)登记原始出处、拍摄时间、作者和单图转载许可。同步核实短片所需的地点、方向、底片号、视频使用、裁切与署名，分别留证。
- **门禁**：同步按[策划分册](./references/step1-5-creative.md)查文化原件、往期和易混对象。按[互动分册](./references/audience-memory.md)找 3–5 条生活记忆，核对老照片细节、民间异文和可用的往期留言线索。**经用户人工确认跨 Provider 模型**派发 **T3** 盲审。原稿 `SHA-256` 未变且 T3 三大维度全 `PASS`（新发现错标项由主会话回写 `EXCLUDE.md`）后，进入 Step 1.5。

### Step 1.5：创作策划与选向
- 同期短片内部比较时间演变、空间漫游、市井生活，依据首图和可见细节安排观察主线，不另请用户选向。短片可无互动，最多一处。
- 按[创作策划](./references/step1-5-creative.md)提交最有价值的 10 个知识点、3 条不同叙事路线与对应的 3 个首屏开场、推荐理由、特色素材与往期联动、建议舍弃项。每条路线说明观众可以补充什么，随选向优先留 1–2 处自然互动，不适合时说明理由并省略。证据不足时说明缺口，不凑数。
- 新片在此等用户选择，未确定方向不写完整口播、不启动 TTS。已明确指定方向或授权代选的，按原指令执行并留据，不重复询问。选向不代替后续任何审批。

### Step 2：口播共创、独立史实二审与分段 TTS 锁轴（读取 `step2-script-and-tts.md` + `orchestration-and-audit.md`）
- **执行**：沿选定主问题选用 A/B/C 骨架写 `口播稿-v1.md`。首句与 `【首屏 0–3s 画面】` 共同引出悬念，按分册绑定四类画面之一。以行动和证据推进，回收主问题，给插片和往期留出时长。用本期场景引出亲历，先讲清史实，再请观众补充个人记忆，不把互动全压到片尾。多景点模式 B 用客观标尺，漫步段用路过场景切入，严守双端出行琐事与廉价惊叹词禁令，跑 `check_subtitles_and_copy.py copy --require-hook-screen` 自检。
- **二审门禁（送 TTS 前硬阻断）**：同时剔除执笔与一审两个 Provider 家族，**经用户人工确认二审模型**派发盲审产出 `research/审核记录-口播阶段.md`；拿到 `PASS` 后正式冻结 `口播稿-v1.md`（**冻结后严禁改正文**）。
- **TTS 锁轴门禁**：剥离编导标记，按 `30–65` 字分段合成 `tts/segments/seg_XX.wav`（常规 `1.1x`、`climax` 降回 `0.95x–1.0x` 插气口），调用 `ForcedAligner` 二次拆短为单行 `≤ 16` 字（含标点）、`≥ 0.9s` 的 `.srt` 并跑通 `check_subtitles_and_copy.py subtitles`；**经用户试听确认母带与节奏**后冻结 `tts/manifest.json`。

### Step 3：双路并行资产制备与单一汇合门禁（读取 `step3-assets-and-maps.md`，按需加 `opt-3d-sandbox.md` / `opt-remote-compute.md`）
- **视觉核真**：建模或选图前核对对象、年代和结构。Stage 3.2 将易混对象的原件和样张并排送审，Step 4–5 按实际成片帧复核。比对细则见[资产分册](./references/step3-assets-and-maps.md#对象核验)。
- **Stage 3.0 开工门禁**：锁定真老照（`100%` 保留禁 3D 替代）/现代打码图清单、唯一 2 套地图空间框与 3D `SHOT_SPECS`；启用 ④ 路 3D 沙盘时**先向用户提交「子 Agent 规划」获批**。
- **老照片台账**：在 `assets/manifest.json` 将真老照的净边副本和署名关联到稳定 `photo_id`。同一底片的不同裁切共享编号。
- **Stage 3.1 双路并行**：主会话跑 `② 古地图先行出局部去缝底图 → ③ OSM 三层几何 LOD 实测图 → ① 照片裁净白边边框、现代实景图可辨人脸与车牌 100% 打马赛克、实景空镜静音去台标、核准原声插片保留完整语义、视频统一 30/1 CFR`；④ 路子 Agent 独立写 `render/sandbox_3d/` 单进程跑 `--mode qc` 并读图自修 `≤ 2` 轮（并行期同目录按前缀写隔离，**严禁 `rsync --delete`**）。
- **Stage 3.2 汇合门禁**：主会话拼装 `3–7` 张静态样张 → **提交审核「子 Agent 规划」获批**后执行 `1` 次跨供应商独立视觉盲审（`research/审核记录-视觉资产阶段.md` `PASS`）→ **`1` 次用户拍板确认样张** → 启动远端双进程全量 3D 批渲。

### Step 4：按口播章节分段渲染与逐段拍板（读取 `step4-5-render-and-master.md`，含漫步段加 `opt-citywalk-cats.md`）
- **执行**：锁定总帧数 `N = round(T_total * 30)`，按口播自然章节在段间气口切分 `4–5` 段（短切片 `2–3` 段，左闭右开 `[f_start, f_end)`），严守单主体、去 PPT 卡、原位直标 `spot-label` 禁长引线、双地图屏幕空间语义缩放（及 Citywalk 双猫贴路跑抵 5 层 Z 序）；每段产出无音无水印 `chunk_0k_video.mp4`（段首 IDR）+ 带声 `chunk_0k_preview.mp4`。
- **逐段三重门禁（一段不过，绝不做下段）**：① 本段 `--domcheck`、`qc_video_master.py --chunk-only` 与 `Chunk 01` 首画首音联检通过 → ② 独立抽帧甜区复核 `PASS` → ③ **向用户交付 `chunk_0k_preview.mp4` 与拼图并收到明确通过回复**，再启动下一段。
- **出场记录**：各段用实际渲染时间轴记录每次老照首次可见的全局帧和素材路径。删镜、重排、插片或返修时同步更新 `render-manifest.json` 的 `old_photos.appearances`。

### Step 5：无损流拷贝拼接、混音水印与终审（读取 `step4-5-render-and-master.md` + `orchestration-and-audit.md`）
- **执行**：全部 `chunk_0k_video.mp4` 经 `ffmpeg -f concat -safe 0 -c:v copy` 秒级无损拼接；在**整条连续音轨上一次性**合流插片 + 口播母带 + 经用户确认的分段 BGM（枚举三级候选（`.env` `BGM_LIBRARY_ROOT`、`./bgm-library/`、Git 主仓 `../bgm-library/`）并经任意多级命中 `realpath`/`samefile` 防分裂校验定位唯一共享库 `bgm-library/` 并先查共享总台账 `<库根>/AUDIO_CREDITS.md`，**同步**去 `https://pixabay.com/zh/music/` 实查无 Content ID 新备选合并拍板，新下载外部完整 BGM 去重独占存入共享库并登记总台账，单项目 `bgm/` 引用软链并维护本片分账 `bgm/AUDIO_CREDITS.md`；或 `--no-bgm` 纯干声）并跑两遍线性 `loudnorm`（严禁分段压 AAC / 分段 `loudnorm` 硬拼），产出无水印母版 `*-成片-v1.mp4`，再单独压制右上动态避让水印版 `*-水印版.mp4` 与 `.srt`（局部微调按清单重渲受影响段并复核接缝）。
- **终审门禁**：跑通 `qc_video_master.py` 全项机检与甜区绿框抽帧，独立终审落盘 `审核记录-成片-vN.md` 全项 `PASS`，在已授权范围内清理本次临时预览（保留定稿 `chunk_0k_video.mp4` 缓存）后交付。
- **终审通过即处理老照片**：在本机对照母版核准出场表，并从跨语种检索和关联馆藏中补选未入片的相关真老照。入片图按首次出场排序，补充图排在后面。贴图正文每行只写序号、画面内容和拍摄时间，来源、作者及许可信息仅留内部台账，按[公众号老照片贴图](./references/wechat-photos.md)运行 `wechat_photos.py` 整理与核对，再加 `--draft` 保存 `newspic` 并回读。只存草稿，不群发、不公开发布。失败时保留本地交付并说明卡点。

### Step 5.5：独立老照片短片
正片终审后贴图不等短片。短片按[专册](./references/archival-video.md)独立选片、用真照开场和纯器乐锁轴，默认约 49 秒，图少缩短，缺图阻断。先用 `archival selection` 展示入选净图与地点年代，取得本组选片确认才可推送或制作。用 `archival run` 自动选合规配乐、出样、分段渲染、整轨混音、双版机检、写文案和合成封面，全程无中间人工审核或独审。只把成品封面给用户确认，之后 `archival publish` 本地定稿。换图重审选片，单改封面只重审封面。不得复用正片审批、调用语音或生成空字幕。

### Step 6：三层标题、`3:4` 封面与发布文案包（读取 `step6-cover-and-publish.md`）
- 古建交付两套标题、封面、平台正文和置顶草稿。下列 A–H、旁白字幕与正片发布包要求用于正片。短片按专册使用真实老照片和“老照片里的某城”系列字，独立写入发布稿标记区，保护正片、人工文字和微信区。
- **门禁 1（先拍板标题）**：产出互补不重复的三层标题（封面主标 `8–12` 字单点信号色切词 / 视频号 `≤ 16` 字 / 小红书 `≤ 20` 字），跑 `check_subtitles_and_copy.py copy` 实核字数与禁词，交用户拍板锁定封面主标。
- **门禁 2（确认风格再出 `3:4` 封面）**：按“已定主标钩子 × 现有最佳素材”从 `A–H` 母版池推荐 `1` 主推 + `2` 备选供用户确认；A–H 主标统一以本机优设标题黑（`YouSheBiaoTiHei`）合成（AI 底图必留 `*-raw.png`、现代实景人脸车牌打码、手书碑刻裁 `3–5` 行像素级嵌回），通过 `240–320px` 双列缩略可读性目检。
- **本地交付**：汇总含 Step 1 核实官方门牌地址且过禁词脚本的小红书正文包、`3:4` 封面、三层标题、水印版/无水印母版与 `.srt` 可点击路径清单。 在项目根 `发布稿.md` 保留已生成的贴图标题和文案，补齐其他平台内容及分平台置顶评论草稿，互动只写在贴图标记外。附老照片目录、数量和草稿核验状态。
- **按需复盘**。有已授权的评论或数据时，按[互动分册](./references/audience-memory.md)评估参与情况，筛选待核线索带回下期 Step 1。未获授权不代发、不置顶。

### Step 7 视频号和小红书草稿箱

完整制作按作品分别放行。正片须有本版 Step 5 独立终审 `PASS` 和 Step 6 定稿，默认取已验收的水印版。老照片短片须通过选片、双版机检和成品封面确认，执行 `archival publish` 本地定稿后用 `archival final` 核验。沿用原两次确认，单补短片不要求正片通过。

每支片只取自己的成品封面和 `发布稿.md` 对应区，短片两端保留完整署名。按[双平台视频草稿](references/video-production/platform-drafts.md)调用本机 `$ego-browser`，新建工作区，登录并核对两个账号，分别保存草稿并回读。禁止公开或定时发布。公众号贴图按 Step 5 独立办理，不计入视频草稿。
