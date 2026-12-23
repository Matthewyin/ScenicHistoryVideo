# 新片制作补充流程

仅用于本次升级后新立项的景点历史、文物拆解、烹饪视频。只做咨询、旧片补做、在制、冻结、续作、局部返修沿原路径，无需补表、迁移或重审。新片在原 DECISIONS.md 记启用范围，HANDOFF.md 记当前片单、阶段、摘要、未决项和复检范围。优先读对应 Skill，保留原生脚本、白名单、台账、版本、门禁、原件核验、字幕、水印、贴图和发布权限。附加文件只存在本机，禁止加入原跨机包或改写旧清单。

## 立项和收尾

先在本技能根目录执行 `export REEL_SKILL_DIR="$PWD"`，再进入单片目录运行以下命令。需要已有 Python 3.11+、NumPy、Pillow、ffmpeg 和 ffprobe。看板用 NotoSansSC-Bold.otf，封面另需 YouSheBiaoTiHei.ttf。字体目录默认是用户的 Library/Fonts，可通过 REEL_FONT_DIR 指定已授权的本地字体目录。工具只读本片非隐藏相对路径，输出写入新的 work/reel/批号，历史批号不可复用。每份 JSON 共用三个字段 `{"newFilm":true,"scope":"production","branch":"scenic"}`，其余分支为 archival、artifact、cooking。演练只用 fixture 和隔离副本。只在对应环节提供下文所列字段。工具不联网、不执行生成、不签发决定。

```sh
R="$REEL_SKILL_DIR/references/video-production/scripts/reel.py"
python3 -B "$R" find query.json
python3 -B "$R" archive recap.json
python3 -B "$R" find query.json
```

立项先按 `"query":{"topic":"城门"}` 查正反例、复盘和获准反馈，再按 `{"kind":"sound","use":"预演"}` 等查资产。topic 子串匹配，其他筛选按 kind、branch、source、era、license、use、version、project 等值求交。回看原件及 SHA-256，区分复用成本与新拍成本，记录选用、放弃及原因。旧事实、许可、人物偏好和报价不能转授或套用。命中仅作线索，无记录写“暂无”。访问撤回或权限失效即停用，回查最新原始台账。

收尾在原项目核对授权，隐去身份、凭据与敏感信息。仅获准时在 recap.json 加 `"publishIndex":"本片真实记录已脱敏且获准跨片检索"` 及 rows 数组。每行必填 kind、topic、version、source（来源定位）、evidence（片内证据文件）。按内容摘要追加到本机用户私有目录 `~/.local/state/video-production/library`（三包共用），重复原样不增写，样例分存本包 fixtures-index。索引保存路径和摘要，不搬运原件或批准。无授权只保留本片复盘。回查同主题与跨片筛选后才交接。

| kind | 附加字段 |
|---|---|
| case | verdict 正例或反例、original 原件、before 和 after 为可完整解码且画面不同的图片或视频片段（逐帧比较尺寸与 RGBA 像素，单改注释、音轨或封装不算变化）、reason（含时间码、差异与因果）、boundary 适用及禁用范围。origin 默认写“审查建议”，只有“主人明确”才另附 decision 决定原文文件、quote 逐字引语，核验本人、语境与范围。不可据点赞或审查建议推断偏好。 |
| retro | wins 成功镜号及证据、timeCause 工时及耗时原因、cost 各账实耗与单位、ruling 用户裁定、reuse 下片可复用办法、feedback 已授权真实反馈。未知各填 null。不为空的裁定须附 decision 原文件，反馈须附 consent 授权记录并能在 evidence 找到原句。 |
| visual / sound | original、sample 为原件与样例，era 年代、license 许可条件、use 用途、usage 实用片名镜号及效果或 null。含原件限制、署名和期限，复用时回本片核验文件、用途及费用。 |

## 定调与全片预演

规划在原策划中写观众情绪起伏、三个记忆点及对应镜号、开场、高潮、留白和结尾。审美在原定调节点先看参考与反例，明确取舍和适用条件，独立送审不看制作方自评。先做代表镜，定主体尺度、光色、质感和动作，确认一致才按原门禁批量。样张数量和原有顾问、用户确认照旧。无需用户额外确认。

沿用 [镜头任务书](shot-contract.md) 和本片 design-tokens.json。计划期在片单放 shots 数组，每行 id、start、end（整数帧左闭右开，从零连续）、source（事实或原料编号及依据）、action（口播或真实动作）、image（实际构图样张路径）。代表镜另填 role，三类各至少一张不同原图。可在定调阶段单独编排代表段，保留全片镜号。全片成轴后改用 timeline 和按镜号补列的 notes，无需重复填时间。

| 分支 | timeline 来源 | 定调 role |
|---|---|---|
| scenic | 原 plan 后的 render-manifest.json，逐段读 chunks[].spec。plan 前用全片逐句表的 shots | 全景、建筑细节、历史故事，城门全景辨清空间关系 |
| archival | 原 archival plan 标准输出 JSON 或 inputs.json 的 plan，按 photo_id 补列，无编号地图按全片序号 S01 等。自动取 path 并验摘要 | 不定调、不并审。古建与相关空间为主体，真照观察 120–180 帧，地图 60–90 帧。只确认选片及合成封面，间隔全自动，不加旁白或额外询问。 |
| artifact | timeline.json | 全貌、材质、结构揭示，保留 Blender 构件动作和遮挡 |
| cooking | timeline_manifest.json，沿用六列动作、源帧映射、食安和读速表 | 食材、烹制、成菜 |

```sh
python3 -B "$R" tone pilot.json tone1
python3 -B "$R" timing edit.json beats1
python3 -B "$R" frames edit.json inputs1
python3 -B "$R" mix edit.json sound1
python3 -B "$R" board look.json board1
```

board 的 preview 指同版全片动态预演文件。出分页 PNG 与 result.json，核对全部镜号、时长、缩略、依据、口播或动作。缺图标红并非零退出，缺说明先补原表。按原片帧率检查预演实解总帧和 PTS。用原生低成本连续动态预演，景点可用逐句表与短动态剪成全片粗剪，不预渲未批准章节。老照片只在自动 run 回传后对实际视频做内部核对，不改变自动链或审批。图板、原件、预演同看，不能用图板代替运动证据。

## 节奏和声音

timing 只在允许调整的草案期使用。music 指本片已核权的本地实际使用剪辑（从 F0 对齐，未选省略）。分析频谱变化、节拍相关性、实测重音和长间隔乐句候选，单位秒。低置信、无乐、老照片或未显式 locked=false 均保留原轴。每镜 minimum 填经校验的最短观察、动作及阅读帧数，protect 全片列出旁白、插片、接触、食安和字幕满亮等绝不可扫过的 [起,止) 区间。仅自由段填写如 `"cut":{"window":[86,94]},"camera":{"frame":45,"window":[43,47]}`，窗口两端含。cut 指本镜尾切点，camera 指自由运镜重音。景点、文物、烹饪最多分别移 3、2、4 帧。只取 result.json 的建议，回填原分镜或 [GSAP cues](motion.md)，重新核算动作、读速、总帧与相邻接点并重做预演。口播锁轴、物理运动、已冻结输入不动。曲目晚定不倒改已批段落。

mix 的 preview 指待配音的画面，**不保留输入音轨**。准备与画面对齐、已登记权利的独立源轨，含须保留的原声，切齐实际长度。不改原文件。示例补列如下。

```json
{"cues":{"落料":96},"sound":{"mode":"mix","speech":[[24,68]],"events":[
 {"kind":"voice","file":"voice.wav","sha256":"完整摘要","start":0,"end":96,"cue":"讲解","db":-3},
 {"kind":"foley","file":"drop.wav","sha256":"完整摘要","start":96,"end":108,"cue":"落料","db":-12}
]}}
```

ambient 环境音按场景，foley 对齐 cues 实际接触帧，music 从零对齐同一 music 文件。speech 逐段取实测口播和保留语言区间，非语言轨提前 50ms 避让至 20%，结束 150ms 恢复。输出 48k 双声道 mix.wav 和画面流拷贝的 preview.mp4，验事件采样点、峰值、AAC 声道、长度、实解帧和 PTS。无声用 `"sound":{"mode":"silent","events":[]}` 且省略 music。复听环境连续性、拟音落点和对白清晰度。实用时按原混音入口及许可核对每条素材，原生总装不接收新轨时只交独立预混和预演，不冒充曲库原件、不替换已审母版。交付必须重走专属整轨响度、独审和原速全看。老照片保留原自动选曲和混音，不走 mix。

## 逐镜生成输入

frames 只为拟生成镜在对应行附 generate，输出逐镜 plan。未附沿用原素材，文物一律 Blender，老照片、带 photo_id 或 archive=true 的真照禁止生成。景点保留原分段、原貌镜与本片 assets/manifest.json 的真照限制，按原件和净图路径、摘要核对，补列不得取消限制。镜头须先查素材台账，真照不得当生成输入。字段为 action、first、可选 last、prompt、model、seconds、resolution。比较解码像素、画幅及原始 SHA-256。先审前镜终态、动作方向、接触、落定和下镜起态。计划中 submit 永远为 false，出现生成请求会写结果并非零退出，**不得据此提交**。仅在独立验证下述原路径后回原入口按既有批准处理，能力、报价、余额、许可、授权任一不明即停。

- 景点“历史行动”单首帧，“历史定点复原”双帧均标 illustration 为“AI绢本示意”。双帧只能规划，本机原 gflow 0.121.0 不接尾图。单帧 receipt 指本片真实静图返回 JSON，核对 research/flow.json、同镜 history、原图媒体号和任务。仅 Omni 1.2 输出原 scenic.py flow risk 的本地核对参数，可再附 risk 委托文件回查绑定。按 [导演分册](../director.md) 核验已批计划、首图和整组、节点当前能力、逐单风险批准、两次实时报价和实际余额，其他路径不打开。不得试投、补造单据或重发不明原单。
- 烹饪“持续沸腾”“蒸汽”“流体”仅单首帧，持续运动禁同图锁尾。“落定”“转姿”双帧，尾图按原规则独立取材。输出 run_veo 原计次三元组及真实文件、提示和参数。只有实际项目已存在受核验调用器时才对接其原账本，按原四账、门禁二三、同因两轮止损。可填 capability 指本次脱敏核验 JSON，字段 backend=run_veo、version、modes（first/pair 支持集合）、request_sha256、expires（Unix 秒）、quote 和 remaining（同单位整数点）、evidence（path 和 sha256）。回查该版本真实参数、报价原件及有效期。未验证的接口只保留输入计划，禁止猜命令或声称支持。

## 并审和返修

只在原有适用节点，按已批分工使用。原独立终审、跨厂商去重、派发前人工选型和预算审批不合并、不代签。无授权不派发。老照片始终排除。项目经理选本次原节点，片单填 stage（pilot 定调或试拍、look 样张全片、C01 等实际段号、final 终审、cover 成图）、version、producer 实际执行身份、targets 本次全部待审文件相对路径数组。pilot 填 tone 指本批 tone 的 result.json，look 另填 board 指本批 board 的 result.json。先确定批号及这些路径，再用同一片单制板、冻结。看板与当前片单逐镜一致，定调按镜号、角色、图路径和原图摘要逐一匹配。换代表图须重制定调和看板，仅改无关镜可保留同图定调。若定调已在原节点合并，只走 look。

```sh
python3 -B "$R" freeze look.json review1
python3 -B "$R" check look.json work/reel/review1/result.json reviews/engineering.json reviews/visual.json
```

C01 等分段与 final 不自动搜集证据。targets 按原节点列全本段或本版视频、同版清单与分段 spec、预演、实帧拼板、机检报告和适用的原审核依据。终版还列各分段及接缝证据、母版、派生版和音轨检查记录。仅有视频不代表审查材料完整。

经理将同一冻结包 digest、范围、原件分别交审核和审美。两方互不看对方意见，只读独立取证。各自按 [分级复检](review-protocol.md) 出原报告，将整行 `REEL 岗位 PASS或BLOCK 冻结摘要` 写入报告（以实际值替换）。随报告各附 JSON 索引 role（工程 `engineering`、审美 `visual`）、reviewer 真实身份、provider 实际厂商、reference 原记录号、stage、version、digest、decision（PASS 或 BLOCK）、report 报告路径、sha256 报告摘要。保留原生批准和独审记录原格式，不改已签文件。check 只比对文件和索引，不证明身份、原文真实性或厂商独立性。经理还须核对真实来源、完整结论、厂商和原门禁。缺审、错版、未通过均不放行。合并位置、证据、依据、整改和复检条件，一次交执行，返修换版并对受影响范围重验。只在原规则允许时提交主人裁定，豁免单列，不篡改打回意见。

## 系列题签、片尾与封面

原三层标题和主题方案核准后才运行 `python3 -B "$R" covers packaging.json covers1`。片单的 cover 包含 title、series（本片已核准系列 JSON 的路径）及 layouts。系列记录 tag、end、theme、ink 和 background，色值为六位十六进制，片内底色优先读设计参数。片内只在现有章节签与收尾时窗复用 tag.png、end.png 透明层，沿用原标注字体要求、避让、读速与水印规则，先看实帧。禁止额外插卡、延长时长、压住构件或食安轨。

layouts 有 3x4、4x3、16x9 三项，分别交 1200×1600、1600×1200、1920×1080 无字底图，按同一主题在各画幅重新构图。每项如 `{"raw":"art/wide.png","subject":[884,50,1864,1030],"titleBox":[85,150,866,930],"lines":["城门为何","层层设防"]}`。坐标顺序为左上右下，subject 为关键主体包络，titleBox 为题签和主标的留白框。主标各行拼接须等于 title。输出保留无字底、SVG、优设标题黑 PNG、240 和 300 px 缩略图。检查真机认读、主题焦点、专名断行、对比度与裁区。特殊穿插、题签字体、强调色或母版细则以原专属合成为准，重排图仅作适配样张。

老照片另填 cover.city，题签固定“老照片里的”加城市，沿用原已核准照片、许可及原生封面生成，内部横向重排仅在许可覆盖时做。档案 3:4 以原命令生成并绑定的 cover.png 为唯一送审成图，不用通用样张替换，不在片内加题签或片尾。公众号贴图封面不走本工具。所有衍生画幅只按约定交付，不增加上传或公开权限。

## 验证范围

离线样件覆盖逐镜输入和同版报告匹配。首尾帧仅出计划，真实生成、报价、扣费、跨厂商双审与平台存稿均未联调。正式放行须核对原始来源、真实授权和原流程的逐项验收。案例去重按解码 RGBA 与尺寸识别连续重复画面，有损转码后的视觉相似性需人工判断。

在任意目录运行随包的离线回归。测试自行创建临时图像、测试索引和分镜，结束后清理。

```sh
python3 -B "$REEL_SKILL_DIR/references/video-production/scripts/test_reel.py" -v
```
