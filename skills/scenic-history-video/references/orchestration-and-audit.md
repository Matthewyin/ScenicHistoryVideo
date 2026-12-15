# 多子 Agent 协作、跨 Provider 盲审调度与阶段核对表

本文件是全流程**子 Agent 审批、跨底层模型厂商（Provider 家族）盲审派发、原稿防篡改校验与四阶段独立审核清单**的唯一规范源。技能内不预设任何固定宿主、具体模型名称或推理强度。

---

## 一、跨 Provider 异构选型与人工确认硬门禁

1. **实时拉取可用目录并按底层 Provider 家族去重**：
   - 解析 Orca 可执行命令（优先环境变量 `$ORCA_CLI_COMMAND`，未注入时用 `orca`，下称 `ORCA`），严禁用主会话内置同模型 `subagent` 自审；
   - 每次发起子 Agent 或盲审前，实时执行 `ORCA agent installed --json` 与 `ORCA agent models --environment local --agent <id> --json`；
   - **必须按底层大模型厂商（Provider 家族）判定异构**，不能只看 `--agent` 宿主名（同一宿主如 `antigravity` 或 `codex` 下可能同时路由 Google Gemini、Anthropic Claude、OpenAI GPT、DeepSeek、Kimi、xAI、Z.ai 等不同厂商）：
     - **Step 1 资料与图源一审（T3）**：剔除**执笔方**所属 Provider 家族；
     - **Step 2 口播稿送 TTS 前史实二审**：同时剔除**执笔方**与 **Step 1 一审方**已使用的两个 Provider 家族，形成“执笔 ≠ 一审 ≠ 二审”三方盲审；
     - **Step 3 双路并行与综合视觉盲审**：主会话、④ 路三维执行子 Agent 与 Stage 3.2 独立视觉审核子 Agent **均须支持高清图像读取与视觉细节核验**（禁用纯文本通道）；**Stage 3.2 视觉审核方的底层 Provider 须同时异于主会话与 ④ 路执行方**。
2. **派发前强制人工确认（严禁自动默认选型或静默派发）**：
   - 在 **Step 1 派发一审前**、**Step 2 派发二审前**、**Stage 3.0 派发 ④ 路三维子 Agent 前**、**Stage 3.2 派发独立视觉盲审前**，主会话**必须停下**向用户提交本次运行的候选清单 /「子 Agent 规划」（列明已用模型标识、任务分工、过滤后候选 `--agent`、`--model`、底层 Provider 与建议 `--effort`）；
   - **收到用户明确回复确认后方可派发**（非 Orca 环境同样须先由用户确认跨 Provider CLI 与模型，再以只读沙箱调用）。

---

派发时将[镜头任务书字段](./video-production/shot-contract.md)补入现有任务书。审核报告按[缺陷分级与动态验收](./video-production/review-protocol.md)记录全局帧、证据和复检条件。P0–P3 表示处理优先级，独立审核的 `PASS / BLOCK`、用户确认和交付状态分别记录。选型审批、盲审隔离与同审核员复核按本文件执行。

## 二、原稿 `SHA-256` 防篡改、派发与同审核员复核闭环

1. **记录被审文件哈希**：派发前先对被审原稿/脚本计算 `shasum -a 256`（一审：`research/资料笔记.md` 与 `research/本地素材盘点与缺镜清单.md`；二审：`口播稿-v1.md` 与 `research/资料笔记.md`；Stage 3.2：关键清洗/建模脚本与入库资产）。
2. **落盘自包含任务书并启动受监管 Worker**：
   - 用写文件工具写入 `projects/<slug>/research/_orca_spec_stepX_audit.md`（**严禁使用 `<<` heredoc 或 `<<<` here-string**）；
   - 任务书硬边界：**盲审 Worker 仅允许创建/覆盖对应的 `research/审核记录-*.md`（或成片 `审核记录-成片-vN.md`），严禁修改任何被审原稿、项目素材或 `PD_MATERIALS_ROOT`**，不采信实施方自评；末行写明 `Placement: this machine (local), the user named it.`；
   - 非 Git 文件夹工作区固定传 `--environment local --worktree current`：
     ```bash
     ORCA orchestration worker-start \
       --environment local --worktree current \
       --agent <user-confirmed-agent> --model <user-confirmed-model> \
       [--effort <user-confirmed-effort>] \
       --task-title "<阶段审核标题>" \
       --spec-file projects/<slug>/research/_orca_spec_stepX_audit.md
     ```
   - **派发后立即结束当前回合**（严禁轮询 `check` 或直接读终端），等待 Worker 调用 `worker_done` 自动唤醒主会话。
3. **唤醒核验与 `BLOCK` 同审核员闭环**：
   - 唤醒后先复算被审文件 `shasum -a 256` 确认零越权改动，再核查审核报告头部是否完整记录各方 `--agent / --model / Provider`、原稿哈希及总结论（`PASS | BLOCK`）；
   - 若为 `BLOCK` / `FAIL`：主会话按行号修订（Stage 3.2 涉及 ④ 路问题则定向发回原三维子 Agent 返修）并重算哈希，将返修说明写入临时文件后执行：
     `ORCA orchestration send --to dispatch:<dispatch_id> --subject "复核返修项" --body-file <path>`
     唤醒**同一个审核 Worker** 闭环复核（无需更换模型）；同一分歧连续 **`2` 轮**未过即停止循环，汇总交用户裁决；
   - 拿到 `PASS` 后仅在已授权范围内删除临时 `_orca_spec_*.md` 与消息文件。

---

## 三、四阶段独立盲审核对表（Auditor Checklists）

### 表 A｜Step 1 资料与图源一审（输出 `research/审核记录-资料阶段.md`）
- [ ] **史实、门牌与坐标**：独立联网复核政府文保批文逐字原名（异体/错字引号保留、正文统一标准正字）、现行导航门牌与历史旧门牌区分、近 2 年开放/修缮/腾退现状、全部参考直链可达性；运行 [check_coords_and_commons.py](../scripts/check_coords_and_commons.py) 核实 OSM 建筑本体绑定、Haversine 间距与四象限零偏移。
- [ ] **图源合规与亲眼读图**：核查已一票否决剔除 `status=EXCLUDE`、`status=NONCOMMERCIAL` 与一切 `RESTORED` 衍生图；调用读图工具逐张亲眼核验 `research/pd-previews/` 裁切图、画册原印题签与外文古图原始图例（Legend），外部补缺图已过 API 像素与商用许可实测。
- [ ] **跨文档与图文一致性**：反向比对《资料阶段计划.md》、T1 笔记与 T2 素材表，确认断代（建筑史 vs 寺院史）、空间形制（瓮城、闸楼、庙宇角位、石桥连体/分立、檐层开间）与一手古地图/测绘图 `100%` 吻合。

### 表 B｜Step 2 口播稿送 TTS 前史实二审（输出 `research/审核记录-口播阶段.md`）
- [ ] **首屏画面绑定、防夸大与禁惊叹词**：运行 [check_subtitles_and_copy.py](../scripts/check_subtitles_and_copy.py) `copy --require-hook-screen`；确认头部已标可兑现的 `【首屏 0–3s 画面】`，`hook` / `climax` 无脑补因果、无定性夸大（如文献记载说成考古出土、工匠手书/纸条渲染成“遗书”）、无“炸裂/逆天/求你必看”等营销套话。
- [ ] **参数零漂移与零剧透**：逐句核对年代、尺寸、空间方位、标准正字与一审已 `PASS` 的《资料笔记.md》及《史实防错红线清单》 `100%` 一致，正文与片尾零剧透未入选景点。
- [ ] **拦截未核实新增细节**：凡口播润色新引入笔记未载的典故、人物或数字，必须独立联网查一手出处；无法证实或存疑一律判 `BLOCK`。
- [ ] **出行琐事零触线**：游览/漫步段只讲向哪走、有什么看点，零步行距离（米/公里）、零门票/免费金额、零公交路线、零预约要求、零开闭馆时间。

### 表 C｜Stage 3.2 视觉资产与静态样张盲审（输出 `research/审核记录-视觉资产阶段.md`）
- [ ] **照片净边与现代实景 `100%` 隐私打码**：全部入库新老照片已裁净留白、扫描边、相纸框与书页印刷图注边；**全部现代实景图（含满幅图、列举分格与 Citywalk 点位小图）中可辨认的人脸五官与机动车车牌号已 `100%` 打细密马赛克零遗漏**（且未误打公有领域老照片与古画人物）。
- [ ] **视频与双地图质量**：清洗视频已静音（`-an`）、`30/1` CFR、无错景/台标/烧录字幕/主持人；古地图与实测地图满足三层 LOD 清晰无麻点噪斑、无印章擦伤城垣。
- [ ] **工笔 3D 沙盘（启用时）与静态样张**：对照 Step 1 史实红线放大核查 `--mode qc` 关键帧总表——建筑檐层/窗孔/瓮城/桥拱/庙宇角位 `100%` 准确、真老照未被 3D 覆盖、零穿模、沉降帧零地下白色残留线框、人物与脚手架免粗墨线不发黑、火场零发光球体与外露方块、`anchors_qc.json` 精准；`3–7` 张静态样张符合全宽甜区、字号红线与去 PPT 卡规范。

### 表 D｜Step 4 分段复核 & Step 5 成片独立终审（终审输出 `审核记录-成片-vN.md`）
- [ ] **客观机检全绿**：[qc_video_master.py](../scripts/qc_video_master.py) 与 `--domcheck` 通过（`1080×1920`、`30/1` 严格 CFR、`h264 yuv420p`、精确总帧数 `N = sum(f_end - f_start)`、跨段接缝零黑帧零跳闪、整轨 `-14.0 ± 0.5 LUFS` / `TP ≤ -1.0 dBTP` / `LRA 3.5–7.0 LU` 禁砖墙、母版与水印版音频流 MD5 一致、`--no-bgm` 停顿气口底噪 `≤ -60 dBFS`、历史版本完好）。
- [ ] **甜区构图、去 PPT 化与隐私复核**：审阅抽帧总表（每段 `6–10` 帧 / 成片 `16–30` 帧含接缝帧）与甜区绿框图——单画面单主体（列举镜与 Citywalk 跑抵嵌图除外）；除年代演进镜外**零白底/红顶多行 PPT 文字卡**；全宽对齐 `x: 36..1044`、底边锚定 `y ≈ 1380..1410`；零字卡挡图、零图挡图、零角落 `floating-tag`；`spot-label` 原位直标无长引线、不遮牌匾、互不重叠；新老照净边且现代实景人脸/车牌零漏打码。
- [ ] **双地图 LOD、声画同步与首屏兑现**：地图推拉覆盖 `LOD 0 / 跨阈值过渡 / LOD 2` 三态 `smoothstep` 平滑叠化、屏幕空间恒定字号零随图缩放；古地图单点推进至特写（核心建筑群占视口宽 `30%–45%`）且空间变迁动态标出；3D 生长拆改严格踩词点零提前剧透；**`Chunk 01` 首帧 `00:00–00:03` 严格兑现 Step 2 绑定的高反差钩子画面且无熟悉唱词/台词地点误导**；连续静态微动 `≤ 12–15s`。
- [ ] **字幕、水印与听感**：主字幕字色与描边色符合本片底色对应的配色，跨段一致；单行 `≤ 16` 字（含标点）、停留 `≥ 0.9s`、稳落 `y: 1420..1490`；无底部小字图源条，零 `S01 / MY-01 / 待补 / 暂代 / 气口 / 原照运镜 / 严禁` 等工程词上屏；水印稳处 `x: 645..1040, y: 208..260` 且插片时段动态避让；高潮段降速气口与 BGM 切换层次分明。

- [ ] **证据与版本一致**。按成片帧回查镜号、原声插片偏移、词点与事实出处，核验古今图源、地名、锚点、路线落点和年代一致。分段实片及预览与审核记录的摘要相符，受改动影响的章节已复审并获相应确认。
