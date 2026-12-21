# 新正片制作与复验（2.3.4）

新正片通过 init_project.py 在新建或空目录自动写入 `"director": true`，北京古建另据图幅明确 `beijing_covered`。既有片保持原配置、原引擎签名与拍二缓存。改版只在新副本重新冻结口播、锁轴和审核。下文命令均从本片根目录执行，入口是 `python3 -B <skill-dir>/scripts/scenic.py`。不把本流程套到老照片短片或公众号。

## 从选题到分镜

1. Step 1.5 用 `director forecast research/故事句.txt`，输出 research/forecast.json。预判可讲清的动作、可证素材与缺镜成本，写进原三种选向。关键字只做初筛，跨朝代、同句多动作、转折和代词要拆开核定。没有授权先写备选，不占用生成额度。
2. Step 2 保留原七段、首屏 0–3 秒与编导附录。按原流程备好 tts/tts_script.json 的纯口播各段。将预判清单核成 [句镜清单](../examples/direction.json) 后运行 `director mark 口播稿-v1.md --rows research/句镜.json`。只写新文件口播稿-分镜.md、tts/directed.json。每个 text 必须是原文连续片段，不能跨 seg，整张表按序拼回正文。一句话可拆多镜，连标点一起保留。首屏第一镜同样编号。使用真实事实编号与可验证的导演要求，不把导演字样写进 display_text、tts_text 或 subtitle_lines。
3. 本版二审 script 绑定带标记稿的 source_sha256 和 tts/directed.json 摘要。原 `voice` 命令自动核对标记位置、去标记正文、字幕、读音和强制对齐。在 tts/manifest.json 的 direction 查段落、段号、偏移、句片、事实、导演动作、词点 word 和镜头起点 start。段首含自然气口，其余切在完整词边界。交原 voice 锁轴确认。分镜表 shots 的 id 和 start 可都写画面编号，也可将 start 写为锁轴整数帧。插片另填 facts 和 direct，原净增量仍由 audio.shift 统一处理。
4. 每镜 history 至少含 period、costume、objects、structure、direction、evidence、facts。分别记时代、服饰、器物、建筑形制、画中朝向、出处与事实号。逐项写具体依据，无人物的镜头注明无人。核对谁进谁出、箭楼是否开洞、原貌与复建的时间。史料有分歧时分开写并在画面标示存疑。审核人逐镜查证，程序只能识别缺项与绑定冲突。

| 类型 | 选择和约束 |
|---|---|
| 定位 | 用 history 地图，填 history.map_year、map_version、coverage、map_sha256，caption 明标年代。北京覆盖区用 1750《乾隆京城全图》，发生年代不同要交代时差。出幅用适合当地的另一张史图。两种情况均须原幅证据，见下方说明。 |
| 事件 | 人物行动和战事优先用既有合格 gflow 绢本，缺件暂停并调整选向。caption 明标「AI绢本示意」。严禁把生成物当史料。 |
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

本版默认不允许真实调用。禁止传密钥、换工具或手工绕过。此前 submit 和 audit 旧入口只拒绝，不作为生产命令。没有可用旧件时回到原选向，不占额度。

- 静图入口 `flow image I01`。0.120.0 的 image t2i 无已证实的零点硬上限，报价为零不能证明不会扣费，调用前拒绝。[旧格式](../examples/flow.json) 仅供 2.3.1 测试替身使用，预留单和 lookup 从未被当作真实服务能力。
- 视频入口 `flow video V01`。完整 [video 计划](../examples/flow-video.json) 置于 research/flow.json。脚本先查固定版本支持表。现无经核实的稳定账户解析器，ACCOUNT_READERS 为空，不能由项目字段解锁。仅待另获真实操作授权、核实 CLI 与稳定账户及跨档案限额后，方可据实实现对应版本解析器。不要用 profile 代替付费账户。
- 仅限指定远端既有登录 gflow，SSH 仅传必要非密字段。以同项目可追溯媒体 UUID 作为 --initial-frame，不发送原图。每个 frames 条目与同序 job 一一对应，绑定原图摘要、脱敏静图返回摘要、项目、镜号、模型、史证、商业和生成许可。flow-budget 绑定完整计划，flow-first 绑定首张记录，flow-group 绑定全组。原额度内追加只保留不可变前缀并重审。逐单报价放 reviews/flow-quote-V01.json，含 identity、credits、Unix 秒 at、evidence、sha256，原凭证摘要须等于已批 job.quote_sha256。identity 用 common.key([scope,job,frame])，scope 由 slug、project、profile、account、version 组成。报价有效期最长 300 秒。
- 每单限一件，Veo Lite 显式 4/6/8 秒，Omni 1.2 显式 3–15 秒、720p。账户无时长控制则停，不回退默认。--max-credits 限 CLI 报价，不承诺服务端封顶。本地 assets/flow/videos.sqlite 与节点 flow-accounts 下按账户共锁共账，核对版本、身份、前后余额、账本和报价。原始响应缺项目或首帧回显时单独保留请求绑定与可证实字段，状态为 unverified，禁止导出或放行。
- `flow recover V01` 只读回节点已完整保留且具有唯一媒体 ID 和摘要的原件。若已记录 ID 但后置核账中断，只可继续核账，禁止重新生成。缺 ID、错账、无本地原件或返回不确定，封存待核。不推断支持自定义键查单。用户需另行决定是否在证据齐全后授权接口验收。不得把预算批准当作身份或额度证明。
- 已有合规原单用 flow reuse 复核，导出 reviews/release-画面号.json 和 assets/flow/任务号.identity.json。原单、清洗源摘要、history、flow_identity、独审和用户原文共同绑定。脱敏单据及对应两方 md 和 json 随配置按白名单核对，原台账与原图留本机。新片 plan 在本机重查原件，节点查同版单据、批准原文及净件台账。
- 旧档用 `flow legacy V001`，将已获准使用的片内首图、视频、脱敏依据及其摘要分别记为 research/legacy-V001.json 的 frame、video、evidence、evidence_sha256。expected 与 actual 分别列本片需求和原件记录，逐项比较 shot、period、direction、facts、model、frame（首图摘要）、sha256（视频摘要）、rights、source。actual 还须有 approved 为真、dispute 为假。另列本片 history 和 license_record，后者含 slug、shot、原视频 sha256、commercial 和可回查编号 reference。以整份记录作 flow-legacy-V001 独审和用户确认输入。无可回查授权、超限争议、旧版方向与新稿不符、片段与原件间缺少派生记录都不得直接放行。0.117.0 的历史档案只作复核，不能启动旧客户端。

### 逐单报价与状态

仅接受本地离线核对格式，不能证明服务端承诺。索引、计划、首图回执、报价正文、批准记录均须无重复 JSON 键。索引 evidence 为片内原文路径，原文是单一 JSON 对象，以下字段必须齐全且不得扩展。

- schema 固定为 scenic/quote/1，reference 等于已批准的 job.quote_reference，组内唯一。scope 完整绑定 slug、account、project、profile、version。job_id、shot、mode、model、duration、resolution 对应已批任务，prompt_sha256 为提示文本 UTF-8 字节摘要。
- count 为整数 1，unit 为 credits，credits 为正整数，与计划和索引一致。frame_id、frame_sha256、origin_sha256 分别绑定已核首图 UUID、图像字节与脱敏静图原单。issued_at 等于索引 at，expires_at 为到期 Unix 秒。新受理仅允许签发后、到期前。过期后仅可核对冻结原单。
- 沿用原审批角色和原文规则，JSON 只含 scope、role、decision、signature、reference、sha256。签名摘要绑定原计划及其报价原文摘要、原图范围、预算与次数，决定原文末行绑定编号、角色、决定、范围和摘要。缺失、冲突或改动均拒绝。签名摘要用于一致性检查，原决定真伪由原审复查。
- 报价或审批校验失败不会受理。本机传输未启动才可记 not_sent。跨越传输边界后为 unknown，禁止重发。节点已取得编号但未通过核验为 identified，已留存原件及摘要待核账为 received，缺回显为 unverified。只有 done 可交原复用审核。已核原单若本机缺件，只能从节点对应原单取回并重新核文件和首帧。节点缺件或原单冲突立即停止。媒体在同目录私有临时文件中完成写入、同步、长度和摘要核对、完整解码及首图比对，以不覆盖的硬链接交付，再登记 done。文件系统不支持时停止。中断后只可凭同一原单 recover。同名完整同摘要文件可复用。旧版未记录文件身份，单凭前缀或 received 不能认领旧残件。异摘要、无归属文件原位保留，核明并另存移开后再按原单恢复。
- 这里没有原生报价解析依据、稳定账户解析器、服务端最终扣费封顶或自动重试保证。未证明这些能力前不启用真实提交和查账。离线测试中的完整回显与身份解析均为合成条件。


## Stage 3.2 和 Step 4–5

用 `python3 -B <skill-dir>/examples/district.py` 导出 sandbox 字段样例。坐标单位米，东 +X、北 +Y。样例是相对尺度验证，不能替代本期考证。shots 内填 year、period、evidence、quality、frames 和 camera。quality 为 preview、standard、fine。qc 使用半尺寸 3 spp 预演，后两档 batch 分别为 20、48 spp，关键运动按 30 fps 原生逐帧。相机 views 为起止帧、眼位起终点、目标点或 track、焦距。将锁轴全局帧减去本序列起点再加一得到局部帧。复用一段连续序列时各镜 sequence_offset 从零连续累加，插片另注 sequence_length。单静帧明确 still。

- parts 的 years 控制分期。可用 rows 和 side_windows 分开定义箭窗。district 填驳岸、水系、街巷范围、年份和圆弧，地形仍用 terrain。ground 以 MPP 标定，另给至少三个 ties（图像横纵像素、世界东向北向米数），map_transition 指定地图移向立体场景的起止帧。点须非共线且无重复，另给独立 holdout 复测点，不得复用标定点，偏差最多一米。examples/experiments.py 的 overlay、section、evolution 和 fine 分别导出合成底图、独立剖面、演变和精品样例。overlay 另备 1024 方形标定图 synthetic.png，不能拿合成图代替古图。
- traffic 以年份范围、局部路径、方向段、完整穿越 passages 和必填 deck 平路标高检查车马。joins 可列成对端点作接缝检查。当前车马只允许平路，速度上限 2.5 米/秒。traffic.cuts 必须对应相机切点和相邻路径帧，明确标示省略路程。passages 要求同一相机镜段且无省略切口，车、人、马从门墙外侧单调穿过同一券口，直至整组完全离开。逐帧及帧间核包络、横向净空、券高和方向，防撞独立运行。仅展示一段时写 partial 并显标省略，完整穿越用 south_run 和 east_run。侧视 side 有 rig_sample，留存 16 骨蒙皮快照。桥岸按本例东西河道和南北桥轴校核。inspect 逐项列名称、起止帧、主体点和边缘点，检查手机缩图至少 3 像素、投影不出框、视线遮挡不超半米。检查只覆盖指定点和简化包络，审核人逐帧看脚步滑移、轮缘、穿模、跟拍遮挡、地面接缝和画面方向。
- cuts 指定构件的局部剖面。phases 为构件、起止帧、位移、build/remove/explode。先拆檐瓦与梁架，再拆台基，拆下件移至画外或留在分解图。works 的 rail、flyover、tunnel 逐段就位，地下层须给 subsurface_source 和负标高，配合场地剖开使用。所有工程均须注明依据与示意，真照另接原貌镜。
- `remote run sandbox --mode qc --shot route` 同出静图、probes.json 与 motion.mp4。preview_start 选关键动作，连续取 18 帧，每个省略路程切点也取最多 18 帧，短镜取全长。声明完整穿越的技术镜取全长，motion_frames 记录实际帧号，支撑脚点逐帧查滑移。原 visual-route 盲审和用户确认一次绑定 signature、board、全部帧号对应摘要、motion 与 probes 摘要。再进入原 batch。无需新增人工节点。
- `remote run plan`、`remote run render --samples --chunk C01`、`remote run render --chunk C01 --domcheck` 沿用原顺序。每镜首中尾、口播动作词点自实际编码文件解码另存 actual-全局帧.png，actual.json 记镜号、事实、动作、帧号、摘要。逐帧比对画心下采样差异，预览与母版对照旁白波形。C01 等原逐段决定输入增加 actual 清单摘要，独审查语义和偏移，用户通过后才开下一段。master 重验每段与实帧记录，按原规定做无损拼接检查、响度和终审。母版逐帧对照已审分段的完整 YUV 解码摘要。水印版依据冻结的字幕、插片和避让区间从已核母版独立复压，再逐帧比较，见 master-frames.json。须同一编码环境，结果不确定时停止。少量样张用于原逐段与终审的语义判断。近似图和安静区的语义偏差仍需人工看听。
