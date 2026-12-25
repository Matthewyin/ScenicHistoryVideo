# 新正片制作与复验（2.3.7）

[古建新片](architecture.md)　古建新片从 director forecast 到 architecture prompts 共用同版建筑卡，逐镜核验，保留原首图和逐单批准。

新正片通过 init_project.py 在新建或空目录自动写入 `"director": true`，北京古建另据图幅明确 `beijing_covered`。既有片保持原配置、原引擎签名与拍二缓存。改版只在新副本重新冻结口播、锁轴和审核。下文命令均从本片根目录执行，入口是 `python3 -B <skill-dir>/scripts/scenic.py`。不把本流程套到老照片短片或公众号。

## 从选题到分镜

1. Step 1.5 用 `director forecast research/故事句.txt`，输出 research/forecast.json。预判可讲清的动作、可证素材与缺镜成本，写进原三种选向。关键字只做初筛，跨朝代、同句多动作、转折和代词要拆开核定。没有授权先写备选，不占用生成额度。
2. Step 2 保留原七段、首屏 0–3 秒与编导附录。按原流程备好 tts/tts_script.json 的纯口播各段。将预判清单核成 [句镜清单](../examples/direction.json) 后运行 `director mark 口播稿-v1.md --rows research/句镜.json`。只写新文件口播稿-分镜.md、tts/directed.json。每个 text 必须是原文连续片段，不能跨 seg，整张表按序拼回正文。一句话可拆多镜，连标点一起保留。首屏第一镜同样编号。使用真实事实编号与可验证的导演要求，不把导演字样写进 display_text、tts_text 或 subtitle_lines。
3. 本版二审 script 绑定带标记稿的 source_sha256 和 tts/directed.json 摘要。原 `voice` 命令自动核对标记位置、去标记正文、字幕、读音和强制对齐。在 tts/manifest.json 的 direction 查段落、段号、偏移、句片、事实、导演动作、词点 word 和镜头起点 start。段首含自然气口，其余切在完整词边界。交原 voice 锁轴确认。分镜表 shots 的 id 和 start 可都写画面编号，也可将 start 写为锁轴整数帧。插片另填 facts 和 direct，原净增量仍由 audio.shift 统一处理。
4. 每镜 history 至少含 period、costume、objects、structure、direction、evidence、facts。分别记时代、服饰、器物、建筑形制、画中朝向、出处与事实号。逐项写具体依据，无人物的镜头注明无人。核对谁进谁出、箭楼是否开洞、原貌与复建的时间。史料有分歧时分开写并在画面标示存疑。审核人逐镜查证，程序只能识别缺项与绑定冲突。

| 类型 | 选择和约束 |
|---|---|
| 定位 | 用 history 地图，填 history.map_year、map_version、coverage、map_sha256，caption 明标年代。北京覆盖区用 1750《乾隆京城全图》，发生年代不同要交代时差。出幅用适合当地的另一张史图。两种情况均须原幅证据，见下方说明。 |
| 事件 | 人物行动和战事优先用既有合格 gflow 绢本，缺件先确认生成范围与额度，未批则调整选向。caption 明标「AI绢本示意」。严禁把生成物当史料。 |
| 原貌 | 先找真馆藏照，按 historical_photo 登记。无照片时先核改叙事和镜型。 |
| 结构 | sequence 配同一 period 和示意标。原貌有真照时在演变节点接原貌镜，不能用整段下降表现拆除。 |
| 现状 | 已授权实景视频优先，照片补缺写 history.video_gap。按原有台账、许可和隐私要求核验。 |
| 漫步 | OSM 路线配至少一段同 history.route、同 history.stop 的沿途实景，实景台账也记 route 和 stop，站点须属于实际 OSM 路线，核对街口、走向和步行连通性。 |

长于 6 秒的单个地图镜头须写 map_reason。故事回到人物行动，不按类别凑时长。对每条事件核对衣冠、甲胄、旗械、马具、门洞、队列、前后景朝向及与下一镜的连续性。

### 图幅、叠合和漫步

- 先在 assets/manifest.json 登记原幅与入镜图。每条含 path、sha256、category 为 historical_map、year、version、source_ref、解码 size 和原有许可及来源记录。history.map_scope 填 region、catalog（所选图 source_ref）、basis、source（入镜图摘要）、covered 和 sheet。sheet 填 file、sha256、version、reference（对应 1750 原幅 source_ref）、size、point、uncertainty、locator。按原幅像素标点和不确定半径，不能将局部图或补白图当原幅，误差范围跨界即拒。覆盖内用派生图时还须登记原幅 source_sha256 与 derivation。出幅另用独立图源，须核年代、真实出处与适用范围。
- maps.history.file 和 maps.osm.file 都要指向相应的登记文件。正常运行 maps 后将 assets/history_bounds.json 或 assets/osm_bounds.json 的文件 SHA-256 填入地图镜头 bounds_sha256。记录绑定参数、底图及三层图文件摘要，后续修改须重新冻结。旧表未存这些信息时回到原件核对，不从待验产物反填审批。古图 pixels 用原图像素，先减裁切左上角。locations 用标定矩阵变换到裁片坐标。两套图钉不能重名，route 按名称依次取点。首次规划和分段、总装复用前均从配置重算，图钉和站序须与实际绘图数据一致。
- 覆盖只表示在图内。精确叠合须有至少三个不共线 controls 和独立 holdout，各列 pixel 与 lonlat，变换由控制点计算，像素残差限差与一米限差同时生效。三维 map_transition 的 ground 另需所用图 sha256、reference、version 和实测 width、height。超差时分别显标图名年代与三维示意，硬切，禁止伪称测绘复原。
- 漫步要有已登记的 osm_data 源。maps.osm.route_id、源登记 route、实景登记 route 和 history.route 同值，实景登记 stop 与 history.stop 和地图站点同值。视频清洗时 route 和 stop 一并转入净件台账。至少两个站点，按原路网重算各段和站位。实景地点和许可仍由原审查验。

## gflow 准入与复用

只接受指定节点已登录的 gflow 0.121.0。未获本片明确授权时禁止查账、生成或创建项目。原有 submit、audit 和 0.120.0 离线计划均不能激活真实调用。检查远端版本和自带的 `gflow docs usage`，发生变化先复核，严禁静默切换版本、档案或模型。

1. 按批准的项目 UUID 准备 [生产计划](../examples/flow-native.json)，放在片内 research/flow.json。slug 与片目录、scenic.json 一致。仅在节点内存核对 `auth list --json` 的 name 和 google_account、`auth status --profile` 实际验证的邮箱及 `credits user --profile … --json` 的 profile、email 和余额。profile 填档案名原文 UTF-8 的 SHA-256，account 填邮箱 casefold 后 UTF-8 的 SHA-256。不得保存原始输出、凭据或签名下载地址。project show 和 data list 的项目归属来自节点目录。配置沿用 REMOTE_COMPUTE_SSH、REMOTE_COMPUTE_WORK_ROOT、REMOTE_PYTHON_BIN，CLI 固定为节点 `~/.local/bin/gflow`。JPEG 缺回执恢复依赖 macOS 节点的 `~/Library/Application Support/gflow-cli/gflow.db`。缺少同版目录证据时停止。
2. 逐项填写事实依据、提示、商业与生成许可。每个 job 数量固定为 1，limit 是本项目图和视频合计次数。图的 quote 固定为 0，视频的 quote 是获批的单次点数上限。所有上限之和不得超过 budget，account_cap 是该节点账户跨项目累计上限，含历史已记账消费。按 README 将完整计划绑定 flow-budget 的用户决定。计划只能在原额度内保留原前缀追加，再送审。
3. `flow image I01` 只使用 Flow nano-3、9:16 和日配额，不做升格、放大或其他付费加项。日配额余量未知，不能当作服务端提供了零点硬限额。核对余额没有下降。文件按原始编码存为 JPEG 或 PNG。对首张返回的整份脱敏单据完成 flow-first 独审与用户确认后才生成后续图。按计划顺序汇总全部图单据数组，完成 flow-group 独审与用户确认。
4. `flow video V01` 只接受本计划同 shot、同 history，且已在本机和节点核对的原图。通过媒体 UUID 传 --initial-frame，不上传原图。Omni 1.2 Flash 明示 3–15 秒、720p，Veo Lite 明示 4/6/8 秒。每次显式 --count 1 --max-credits N。由现版 CLI 在提交前读取报价，未知或超限拒绝，不使用本地推算报价。上限约束提交前报价，无法保证服务端最终结算。完成后核对 quoted_credits、余额差、项目目录、尺寸、时长、完整解码与首帧图像差异，仍须目检。frame_id 和 project 是绑定的请求值，catalog 为节点目录，server 为 CLI 实际返回的选定字段，request 为 CLI 报告的请求参数。未回显的项目、首帧不补写。order 取媒体 UUID，不能据此推断存在独立账单接口。
5. 先用节点 `gflow doctor --composer <项目 UUID> --profile <档案> --json` 只读查看 composer.served。如果显示 direct_command，普通调用会在读价前默认拒绝。需要新版编辑器时，请在首次生成视频前走下方逐单批准，不要先发一条试单。禁止改全局设置。只有明确拒绝且余额不变时记录 refused，原任务不能重发。
6. 本地 assets/flow/videos.sqlite 和节点 flow-accounts 下账户共账。节点持锁确认从未预登记并返回完整身份、请求摘要证明时才可记 not_sent，修正后按原计划执行。传输开始后结果不明立即停提。`flow recover I01` 或 `flow recover V01` 只能核原单、补交付，不生成。已取回的同摘要原件直接复用。无编号、文件冲突、扣费不一致、证据不足均停，保留现场。JPEG 静图若在记录媒体号后中断，且回执为 SQL NULL 或精确的空对象占位，须有唯一媒体号和指定项目、提示摘要、模型、原文件摘要等节点目录证据。缺失的回执保留为空。历史没有证据的残件不认领。
7. 验收用途不得替代正片审批。独立验收目录的 scenic.json 只有 slug 和 purpose（validation），计划同用途，不填商业字段。仍须绑定本次完整计划的 flow-budget 用户决定。限一图和同镜一条 3 秒 Omni 视频，上限 10 点。目检后 reviews/flow-inspection.json 必须为 plan、image、decision 三字段，前两者为 common.key(计划) 及 common.key(本次静图完整单据)，最后为 PASS。验收单禁止 reuse、check 和成片放行。任何新项目都需另获授权。

- 已有合规原单用 flow reuse 复核，导出 reviews/release-画面号.json 和 assets/flow/任务号.identity.json。原单、清洗源摘要、history、flow_identity、独审和用户原文共同绑定。脱敏单据及对应两方 md 和 json 随配置按白名单核对，原台账与原图留本机。新片 plan 在本机重查原件，节点查同版单据、批准原文及净件台账。
- 旧档用 `flow legacy V001`，将已获准使用的片内首图、视频、脱敏依据及其摘要分别记为 research/legacy-V001.json 的 frame、video、evidence、evidence_sha256。expected 与 actual 分别列本片需求和原件记录，逐项比较 shot、period、direction、facts、model、frame（首图摘要）、sha256（视频摘要）、rights、source。actual 还须有 approved 为真、dispute 为假。另列本片 history 和 license_record，后者含 slug、shot、原视频 sha256、commercial 和可回查编号 reference。以整份记录作 flow-legacy-V001 独审和用户确认输入。无可回查授权、超限争议、旧版方向与新稿不符、片段与原件间缺少派生记录都不得直接放行。0.117.0 的历史档案只作复核，不能启动旧客户端。

旧版 [0.120.0 视频计划](../examples/flow-video.json) 的逐单报价、完整回显仅为离线合同。旧档复核继续按旧约束执行，不接受自填报价升级成真实授权。

### 新版编辑器逐单风险批准

仅适用 gflow 0.121.0 和 production 计划中的新 Omni 1.2 Flash 单条图生视频。以 V01 为例，所有命令从当前片目录执行。以下操作不继承旧片或验收授权。若原单已拒绝、已生成、在途或结果未知，不能重新提交。禁止改编号规避原单。

1. 先完成前述 flow-budget、首图和整组审批。调用 `flow risk V01` 在标准输出获取本单风险说明。保存为 reviews/flow-risk-V01.json，原有文件先留存。此步只核本地原件和已批计划，不启动 SSH，不授予权限。确认账号、项目、原图、提示、模型、时长、分辨率、同组计划和点数上限均正确。
2. 向用户展示这份委托及 statement 全文，明确界面限价不能保证最终实扣。必须收到本单独立、明确接受超额风险的决定，拒绝或未答不得执行。按 README 的原审批机制另存 reviews/flow-risk-V01-user.md 与同名 .json，scope 为 flow-risk-V01，输入为上一步完整 JSON，签名为 `common.key([slug,"flow-risk-V01",terms])`。原始决定编号不能与预算、首图或整组共用。程序校验绑定和摘要，原决定来源和真实意图仍须人工回查。风险说明自出具起 1800 秒内有效，节点启动生成子进程前再次检查。过期须重新取说明、取得新决定，不能自行续期。
3. 仅在本次委托仍有效时执行 `flow video V01 --agent-centric`。常规 `flow video V01` 保持新版编辑器开关关闭，即使环境中预设开关或存在审批文件。标记仅对本条视频子进程生效，强制使用 ui_automation，保留 --count 1 和本单 --max-credits，不自动重试。随版 CLI 在发送前两次读价，缺失、歧义、变化、超限均停止。Skill 另核 CLI 的读价、规格、唯一点击记录、成功回执和余额。日志不具备服务端封顶效力。
4. 在本机开始发送前，用户撤销时执行 `flow revoke V01`，以原决定编号对该片本地账本登记撤销。保留原决定，切勿从旧副本执行。该操作不能撤回已发送或正在执行的请求。即使已明确 not_sent，原风险决定也不可重复使用。如确需继续，须重新核实和独立批准。普通生产审批仍按原约束执行。
5. 扣点不符将保留两次余额、差额、报价及媒体号，状态 disputed，冻结不导出。状态不明只可用 `flow recover V01` 恢复有凭证的原件，不带开启标记。恢复不会启动生成，不要求为了核旧单而重新授权扣费。报价争议、无编号或证据不完整时停止，保留本机和远端账本。

## Stage 3.2 和 Step 4–5

用 `python3 -B <skill-dir>/examples/district.py` 导出 sandbox 字段样例。坐标单位米，东 +X、北 +Y。样例是相对尺度验证，不能替代本期考证。shots 内填 year、period、evidence、quality、frames 和 camera。quality 为 preview、standard、fine。qc 使用半尺寸 3 spp 预演，后两档 batch 分别为 20、48 spp，关键运动按 30 fps 原生逐帧。相机 views 为起止帧、眼位起终点、目标点或 track、焦距。将锁轴全局帧减去本序列起点再加一得到局部帧。复用一段连续序列时各镜 sequence_offset 从零连续累加，插片另注 sequence_length。单静帧明确 still。

- parts 的 years 控制分期。可用 rows 和 side_windows 分开定义箭窗。district 填驳岸、水系、街巷范围、年份和圆弧，地形仍用 terrain。ground 以 MPP 标定，另给至少三个 ties（图像横纵像素、世界东向北向米数），map_transition 指定地图移向立体场景的起止帧。点须非共线且无重复，另给独立 holdout 复测点，不得复用标定点，偏差最多一米。examples/experiments.py 的 overlay、section、evolution 和 fine 分别导出合成底图、独立剖面、演变和精品样例。overlay 另备 1024 方形标定图 synthetic.png，不能拿合成图代替古图。
- traffic 以年份范围、局部路径、方向段、完整穿越 passages 和必填 deck 平路标高检查车马。joins 可列成对端点作接缝检查。当前车马只允许平路，速度上限 2.5 米/秒。traffic.cuts 必须对应相机切点和相邻路径帧，明确标示省略路程。passages 要求同一相机镜段且无省略切口，车、人、马从门墙外侧单调穿过同一券口，直至整组完全离开。逐帧及帧间核包络、横向净空、券高和方向，防撞独立运行。仅展示一段时写 partial 并显标省略，完整穿越用 south_run 和 east_run。侧视 side 有 rig_sample，留存 16 骨蒙皮快照。桥岸按本例东西河道和南北桥轴校核。inspect 逐项列名称、起止帧、主体点和边缘点，检查手机缩图至少 3 像素、投影不出框、视线遮挡不超半米。检查只覆盖指定点和简化包络，审核人逐帧看脚步滑移、轮缘、穿模、跟拍遮挡、地面接缝和画面方向。
- cuts 指定构件的局部剖面。phases 为构件、起止帧、位移、build/remove/explode。先拆檐瓦与梁架，再拆台基，拆下件移至画外或留在分解图。works 的 rail、flyover、tunnel 逐段就位，地下层须给 subsurface_source 和负标高，配合场地剖开使用。所有工程均须注明依据与示意，真照另接原貌镜。
- `remote run sandbox --mode qc --shot route` 同出静图、probes.json 与 motion.mp4。preview_start 选关键动作，连续取 18 帧，每个省略路程切点也取最多 18 帧，短镜取全长。声明完整穿越的技术镜取全长，motion_frames 记录实际帧号，支撑脚点逐帧查滑移。原 visual-route 盲审和用户确认一次绑定 signature、board、全部帧号对应摘要、motion 与 probes 摘要。再进入原 batch。无需新增人工节点。
- `remote run plan`、`remote run render --samples --chunk C01`、`remote run render --chunk C01 --domcheck` 沿用原顺序。每镜首中尾、口播动作词点自实际编码文件解码另存 actual-全局帧.png，actual.json 记镜号、事实、动作、帧号、摘要。逐帧比对画心下采样差异，预览与母版对照旁白波形。C01 等原逐段决定输入增加 actual 清单摘要，独审查语义和偏移，用户通过后才开下一段。master 重验每段与实帧记录，按原规定做无损拼接检查、响度和终审。母版逐帧对照已审分段的完整 YUV 解码摘要。水印版依据冻结的字幕、插片和避让区间从已核母版独立复压，再逐帧比较，见 master-frames.json。须同一编码环境，结果不确定时停止。少量样张用于原逐段与终审的语义判断。近似图和安静区的语义偏差仍需人工看听。
