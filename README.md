# scenic-history-video（景点历史科普视频全链路 Skill）

当前版本 **2.4.2**。制作命令、示例及运行条件见[使用指南](skills/scenic-history-video/README.md)。

将一座或多座历史景点、古建或城市遗迹，按确定性门禁从零产成可直接发布到小红书、视频号等平台的 **`9:16` 竖屏科普视频（`1080×1920`, `30/1` CFR）、三层标题、`3:4` 封面与发布文案包**。

新正片默认启用逐句分镜、逐词锁轴和成片实帧复核，在制旧片保留原流程。仅在本片明确授权并完成相应审批后，才可使用指定节点已有的 gflow 0.121.0 生成单图和同项目首帧视频。新版编辑器默认关闭，须另取三十分钟内有效的逐单风险批准并显式启用。旧计划不能直接提交，结果未知禁止重发。操作步骤见[导演流程](skills/scenic-history-video/references/director.md)。

古建正片用 `--architecture` 显式启用分期建筑卡，结构镜可加 `--with-3d`。同一单体、时期和立面的证据共同约束故事、口播、三维模型和画面。两层各六孔可据实讲成共十二孔，只有总数时不能推定每层均分。精确叠图须用 A 级米制实测模型。随包分册列出五个考证专题，可选用同级 `chinese-architecture` 辅助查阅。独立老照片短片在自己的配置启用古建辨认，沿用选片、成品封面两次确认。见[古建制作分册](skills/scenic-history-video/references/architecture.md)。

## 核心特点

新片在史实一审后进入 [Step 1.5 创作策划](skills/scenic-history-video/references/step1-5-creative.md)。先挖掘文化素材、查找往期作品，比较三种讲法和开场。用户选定方向后再写完整口播，选图、建模和审片时对照原件核验。

[集体记忆与评论互动](skills/scenic-history-video/references/audience-memory.md)把老照片辨认、民间说法与亲历问题融入故事。发布稿按平台附置顶评论草稿，真实反馈经核验后可用于下期选题。公众号老照片贴图仍只列画面内容和拍摄时间。

- **史实与配音锁轴先行**：写稿前完成两层史实检索、OSM 建筑本体 WGS84 坐标球面/象限核验、本地公版库排雷及 Wikimedia Commons 免验证 API 图源验活；支持“执笔 ≠ 一审 ≠ 二审”跨底层模型厂商（Provider 家族）盲审与 `SHA-256` 防篡改闭环。
- **渐进式按需加载架构**：主入口 `SKILL.md` 仅承担全局甜区契约与状态机路由；阶段与可选分册（含零成本 Blender `Cycles + Freestyle` 工笔 3D 历史演变沙盘、双地图三层 LOD 语义缩放、Citywalk 双猫 5 层 Z 序、远端算力分离）按触发条件懒加载。
- **按口播章节分段拍板与无损总装**：按自然章节切分左闭右开 `[f_start, f_end)` 帧区间，逐段过机检与人工确认后再进入下一段；终局 `-c:v copy` 秒级无损流拷贝拼接 + 整轨两遍线性 `loudnorm`（`-14.0 LUFS`，`LRA 3.5–7.0 LU`），局部返修无需重渲全片。
- **内置制作与校验脚本**：覆盖目录初始化、坐标/图源 API 验活、单行短字幕与三层标题精确字数/禁词拦截、成片 `ffprobe / ebur128 / blackdetect` 机检与全宽甜区参考线抽帧。

## 微信公众号老照片贴图

成片终审后按首次出场顺序整理老照片，再补充核验过的相关馆藏。正文按“序号｜照片内容｜拍摄时间”排列。来源和作者留在素材台账，必要署名保留在图片上。

按[贴图操作说明](skills/scenic-history-video/references/wechat-photos.md)准备清单。默认只生成本地图片和发布稿。确认授权后，在本机配置 `WECHAT_APP_ID` 与 `WECHAT_APP_SECRET`，加 `--draft` 写入草稿箱并回读核验。不会公开发布。不要提交凭据、素材或回执。

[可选离线动效 1.0](skills/scenic-history-video/references/video-production/motion.md) 支持多轨定时、路径运动、轮廓渐绘、局部聚焦、跟随标注、遮罩与逐帧缓存。制备端需自备 GSAP 3.15.0 和两项插件，设置 `GSAP_DIST` 并指定或自动查找 Chrome。无动效项目与冻结后的合成端无需浏览器和 GSAP。

[新片制作补充流程](skills/scenic-history-video/references/video-production/reel.md)包含案例对照、代表镜定调、分镜板与动态预演、检索复盘、同版双审核对、节拍建议、资产复用、混音与无声预演、首尾帧输入规划及多画幅封面。仅供新立项完整制作。首尾帧、真实服务和双审派发均未联调。

## 安装

```bash
npx -y skills add Matthewyin/ScenicHistoryVideo -g --all
```

## 快速开始

安装后在支持 Agent Skills 的客户端（Claude Code、Codex、Antigravity、Orca 等）中调用：

> 使用 `$scenic-history-video` 做一期北京朝阳门，考证后先给我三种讲法和对应的开场。

每部新片开工先问「本片旁白用人声还是 AI声？」 确定配音类别后，技能从工作区音色库对应类别中随机选取一份单声道参考，全片沿用。有声成片输出 48 kHz AAC 立体声。

## 仓库结构

```text
ScenicHistoryVideo/
├── README.md
└── skills/
    └── scenic-history-video/
        ├── SKILL.md                                 # 主入口：竖屏甜区契约、按需加载路由表与阶段确认
        ├── examples/                                # 示例工程输入
        ├── tests/                                   # 离线回归测试
        ├── agents/
        │   └── openai.yaml                          # Agent UI 元数据
        ├── references/
        │   ├── orchestration-and-audit.md           # 跨 Provider 异构选型人工审批、SHA-256 防篡改与表 A–D 盲审清单
        │   ├── step1-research.md                    # 两层检索、公版库排雷、6 类高发史实坑与古图题签双向反校
        │   ├── step1-5-creative.md                  # 选题策划、文化素材、往期联动和开场方案
        │   ├── audience-memory.md                   # 集体记忆、老照片辨认、自然互动与评论复盘
        │   ├── step2-script-and-tts.md              # A/B/C 口播骨架、首屏 0–3s 声画绑定与分段 TTS 锁轴
        │   ├── step3-assets-and-maps.md             # 双路并行微 DAG、照片净边/人脸车牌打码与双地图三层 LOD
        │   ├── step4-5-render-and-master.md         # 五大排版铁律、分段逐段拍板、-c:v copy 无损总装与混音水印
        │   ├── video-production/                    # 随包提供的制作规范与初始化工具
        │   ├── wechat-photos.md                    # 公众号贴图流程
        │   ├── step6-cover-and-publish.md           # 三层标题、A–H 八套 3:4 封面母版池智能推荐与发布文案包
        │   ├── opt-3d-sandbox.md                    # [按需] 零成本 Blender 工笔 3D 演变沙盘五大 NPR 防坑工艺
        │   ├── opt-citywalk-cats.md                 # [按需] Citywalk 贴路禁飞线、双猫跑抵嵌图与 5 层 Z 序
        │   └── opt-remote-compute.md                # [按需] 本机与远端算力分离、前缀白名单同步与常驻语音保护
        └── scripts/
            ├── scenic.py                            # 制作引擎入口
            ├── engine/                              # 制作模块
            ├── init_project.py                      # 初始化 projects/<slug>/ 标准目录树与资料阶段计划
            ├── pick_voice.py                        # 从用户确认的类别中随机选择单声道参考音频
            ├── check_coords_and_commons.py          # OSM 坐标 Haversine/象限核验 + Commons API 批量验活
            ├── check_subtitles_and_copy.py          # SRT 单行/时长/零编导词校验 + 标题字数与双端禁词门禁
            ├── wechat_photos.py                    # 整理照片并保存草稿（macOS / Linux）
            └── qc_video_master.py                   # 成片 CFR/帧数/音频 MD5/ebur128/零黑帧机检与甜区绿框抽帧
```

## 运行依赖

完整引擎按阶段使用 Pillow、NumPy、FFmpeg、ffprobe 和 Blender，具体要求见随包使用指南。

- 支持 Agent Skills 的客户端
- **Python 3.10+**（运行 `scripts/` 下的确定性校验工具）
- **FFmpeg & FFprobe**（含 `libx264`、`loudnorm`、`ebur128`、`blackdetect`、`drawbox` 滤镜）
- **可选扩展**（按项目启用模块按需配置于工作区 `.env`）：
  - `PD_MATERIALS_ROOT`：本地只读公版历史影像库路径
  - `TTS_BASE_URL` / `ASR_BASE_URL`：本地或远端语音合成与字级强制对齐服务端点
  - `REMOTE_COMPUTE_SSH` / `REMOTE_BLENDER_BIN`：**Blender 4.x/5.x**（启用工笔 3D 历史演变沙盘时使用）
