# Step 5.5 独立老照片短片

[古建新片](architecture.md)　新古建短片在独立 scenic.json 加 `"architecture":true`，逐张登记主体、辨认构件、保护框与焦点。只沿用本册两次确认。

古建完整制作默认交付正片、独立老照片短片、公众号贴图。共用一次考证。Step 1 同步建候选台账，Step 1.5 在内部确定短片的观察主线。正片终审通过后，按[原贴图流程](wechat-photos.md)立即办理，授权、顺序和正文格式不变。短片在独立目录制作，只请用户确认选片与成品封面，Step 6 分别交两套封面和文案。旧片补短片可以直接从下文开始。仅咨询、选片、单做贴图、口播片段或单做封面只处理所问范围。禁止自动发稿。

## 本机登记、选片与讲法

古建老照片短片以本期古建筑及其相关街巷、城墙、门洞、河道等空间为视觉主体。逐张查看原图与实际裁切画面，排除以人物肖像、合影或人物活动为主要表现对象、而古建和相关空间无法辨认或只是背景的照片。画面中的行人、车马和市井活动可作为环境细节，前提是古建或相关空间仍是观看重点且与本期地点关联已经核实。选片、封面及运镜取景均遵循此要求，人物不能因运镜裁切而变为主要主体。不能确认画面主体或地点时暂不选用，记录原因并重新寻找合适素材。

在工作区创建同级独立目录 `projects/<正片短名>-archival/`，短名与目录名一致。已有目录先查身份、版本和恢复点。保留旧项目不动，在副本放已核验的 `design-tokens.json`、必要净图和 `assets/manifest.json`。新片继承正片三色，城门经选定可设 `brick:true` 切城砖青灰。无设计文件的旧片从公共 scenic 模板和旧版制作记录补齐，核对底色。不要复制凭据、回执、旧决定、原片、语音、缓存或执行历史脚本。

```bash
skill="$HOME/.agents/skills/scenic-history-video"
export SCENIC_ENV="$PWD/.env"
cd projects/example-archival
scenic_run() { python3 -B "$skill/scripts/scenic.py" "$@"; }
scenic_run archival import
# 旧版只有图册时，显式传入隔离的旧清单
scenic_run archival import --legacy 清单.json
```

- `import` 只读快照。可加正片 `render-manifest.json`，关联 `old_photos.appearances` 中的 path、original_path 和 supplements。未出场的馆藏同样进入盘点。结果在 `research/archival-摘要.json`，按路径检索，绝非故事顺序。无图、摘要冲突、净图与带字版差异、拍摄年代冲突须先查原始证据。旧清单 captions、sample_frames 和缺少原片号的项仅作线索，绝不生成授权、帧号或补写正片出场表。只提供旧清单时按核查结果另建短片素材台账。
- 核对[原片号与出处](wechat-photos.md)、馆藏档号、摄影者、原卡日期、地点、方向、建筑形制、周边和许可条款。用同一底片号关联裁切，选片前并排比对不同版本的翻印和裁切。引擎按 photo_id、original_id、净图摘要与 source_sha256 拦截重复。original_id 必须是原件级的馆藏号或底片编号。不同原件可共享馆藏页和 DOI。source_ref 指向具体原件时在台账另标 `source_ref_kind:"original"`，与原件号一起查重。同组只要一条把该来源标为原件，所有同值的旧条目都按原件处理，先后顺序不影响结果。缺失原始标识的旧资料先考证。不编造日期，保留约数、范围和存疑项。喜仁龙的 1924 年是书的出版年，东直门、宣武门旧脚本的“1921”要回查原件与后续台账“约1921–1922年”，宣武门铁铺“1912”同样回查“1912–1913年”。不把这些范围批量套给其他照片。
- 短片台账沿用 historical_photo、photo_id、path、sha256、credit.name/source/time/author/attribution、license、source_ref、license_checked、privacy_checked 或已核准的 privacy_exempt。执行原公版库排除、净边打码与元数据核查。每个镜头再单独核验真照、商业视频、裁切、改编、署名方式，留许可原页和核验日期。单图转载 `redistribution_ok` 与短片权利分开。需图内署名时用已有完整署名净图、`credit.attribution_on_image:true`、`credit_mode:"image"` 和归一化 `credit_box`。明确允许正文署名才选 description，CC BY 还填写 modification 和完整署名（包括许可链接）。不能兑现署名时换图或停下。不擅自上色、补绘、伪造运动、拼接不存在的机位、循环复用或拿现代实景冒充。
- 台账、署名条款与镜头操作矛盾时停止。素材、credit 和镜头里的 license、license_evidence、rights、restrictions 逐项按完整分句核对视频、封面、改编和裁切。保留已核实的标准许可名（如 CC0、Public Domain、CC BY、CC BY-SA）。许可原页链接或“馆藏记录 #123”这类索引仅用于定位证据，不能解除限制。比如“不得用于短视频”“禁止用于商业视频”都拦截视频用途。“允许商业短视频，但禁止用于视频封面”只允许前者。任一条款有条件、含义不明或不符合明确许可句式时暂停核原文，不靠改写、删掉限定词或勾选放行。禁止裁切、禁止改编、BY-ND、单图限制等不能靠勾选放行。确有独立许可时，按原件核对授予方和适用操作，在素材台账该项的 independent_license 内登记 issuer、reference、original_id、sha256（净图）、excerpt（可安全跨机的单行原文摘录）、proof_sha256（摘录 UTF-8 字节的 SHA-256，无末尾换行）、scopes 和 checked。scopes 明列 video 或 cover 以及冲突涉及的 crop、adapt，不能拿视频权限代替封面权限。
- 摘录必须明示当次用途和需要另授的操作，scopes 可缩小、不可扩大原文。例句“允许用于商业短视频及封面，允许裁切和改编”支持 video、cover、crop、adapt。仅写“允许用作封面”不能填 video，“允许用于视频封面”也只指封面。若原条款“禁止用于商业短视频”，另授须在同一对象明确覆盖商业和短视频两个限定，如“明确允许用于商业短视频”。“一般视频”“商业视频”“短视频”单项均不够，也不能拼接不同对象或分句的许可。没有相应禁令时仍按原核验范围处理。“商业视频使用权未授予”或“授权用于一般视频，不包括商业短视频”均停止待核。制作、封面生成前和净图推送前执行同一核验。签署人、授权范围和原文须独立回查，无法脱敏或不能跨机时停止。不得解除排除项、商业禁用或署名保护。
- 依[短片示例](../examples/archival.json)写 `archival.json`。示例是未授权的字段模板。授权开关只能按真实证据填写。缺图或缺证列出原因与检索建议，勿承诺出片。另建精简 `scenic.json`，先填 `{"slug":"example-archival","archival_version":"v1"}`。用 `scenic_run archival plan` 查看路线、推荐、首图细节和全局帧。无需重新制作正片、旁白审批、TTS、ASR 或 SRT。
- 五项逐张打 0–5 分，附具体观察。稀缺看同构图存量，清晰看放大后的可读性，建筑看关键构件，生活看真实活动，构图看推拉空间。待比较但暂未入选的合格照片放 `alternates`。时间演变用 landmark 串起同一地标的不同拍摄时期。首尾相接、重叠或链式重叠的日期归入同一 periods 组，组内不排先后，ids 每组仅列一张代表照。只有一组时不推荐时间演变，空间漫游按已验证的 station 编排站点，市井生活用 life 记录可见的人物、工具或交通。程序给出候选顺序和每组五项总分，选片前对照证据、观察连贯性和首帧吸引力。材料弱时只提单张细节，缺项直说。把开场、取舍和证据保留在内部策划记录。确定后存好比较稿，移除 alternates，按故事重排 shots，写清 thread，再跑 plan。
- 朝阳门可以先看车头轮廓，再拉远看旁边已经可见的箭窗，转向河上的船与城门外的车马。即使照片在贴图列第 13 张，也能用作短片首帧。先确认木崎所摄列车照片的档号、1939 年 8 月、出典、许可和修改说明。不承诺辨清车号或显露被机车遮住的细节。禁止让观众裁定年代、地点或史实。

## 分镜和音轨

| 输入 | 要求 |
| --- | --- |
| shots | 首帧直接给最有吸引力的真照。默认约 49 秒，通常 30–60 秒。每张 120–180 帧。六张默认 30 秒，图更少时继续缩短。不要用重复图凑时长 |
| focus、subject | 净图左上为原点，焦点 [x,y] 与必须保留的 [左,上,右,下] 均用 0–1。画面按横竖比例等比适配，保护框限制逐帧取景。没有移动余量时会拒绝静止运镜。可改用 pull 加 whole_pull=true，整张从满幅缩至 88% 并留边，不能放松署名保护 |
| move | push 缓推、pull 拉远、horizontal 水平、vertical 垂直、reveal 局部揭示、return 全景到细节再回全景。平移按焦点朝向。match 要求上一张有同一 landmark、相同方向、match_evidence 和终起帧焦点偏差不超过 18 px。不能对位就取消匹配 |
| 双焦点拉远 | reveal 或 pull 可设 end_focus。从 focus 向 end_focus 平滑移动，from_height 和 to_height 为起止视野占原图高度比例，view_height 是屏上高度（至多 1130 px），屏宽 1008 px。按原图比例确定视野宽度，主体框必须全程可见。H16 示例以车头边缘为保护区，箭窗作为稍后进入画面的观察点 |
| transition | 默认 cut。fade 在新镜头前 9 帧内只交叠照片，不缩短时间轴。开场只用 cut |
| 古地图 | 默认无。确需定位时仅中间一次，台账 historical_map，单独核权，map 为 true，写 reason，图注明示“古地图”，60–90 帧，不填 photo_id、不计入照片 |
| 上屏 | 顶栏左侧放年代和地点，右侧固定保留水印区。图注 41 px 单行至多 16 字。画面留在 x36–1044、y280–1410。自动生成首中末样张，按甜区规则逐镜校验布局和取景 |
| 互动 | 默认 interaction 为 null。仅一处可选，例如 `{"where":"xhs_pin","photo_id":"H16","detail":"车头","text":"你还记得这样的车头吗？"}`。where 仅 screen、channels、xhs、channels_pin、xhs_pin。问题和照片 detail 必须同时含这个可见细节。其他标题、图注、正文和置顶不用问句或另索互动。选片前核对语义，记忆不能用作史实证据 |

## 第一次只看入选照片

按实际顺序排好 shots，移除 alternates。运行 `scenic_run archival selection`，展示 `research/selection-摘要.png` 和必要的地点、拍摄年代，可打开对应净图查看细节。只问是否采用这组选片。按 [README](../README.md#送审与证据) 将真实决定绑定到命令给出的 `archival-selection` 摘要，保留脱敏文件 `reviews/archival-selection-user.md` 和同名 JSON。未获明确同意，不推送、不制作。换图、增删、重排、地点或年代改动均须重新展示并确认。选片未变时，视频递增版本无需重问选片。

## 确认后连续制作

由执行者按[曲库规范](step4-5-render-and-master.md)核查唯一共享库总账和 Pixabay 无 Content ID 备选，维护来源原页、许可、总账、本片分账和 SHA-256。短片不要求人工选曲。只把已核验可商用、可同步到短视频、可截取和淡入淡出、允许跨机的纯器乐放入 `scenic.json` 的 bgm 候选数组，按适配优先级排列。共享库完整原曲用同名单层软链。片内派生音轨用普通文件。脚本不联网购曲、下载或臆断授权。

每项填写 file（如 bgm/song.wav）、sha256、instrumental、license_checked、commercial_video_ok、no_content_id、evidence 和 offset（起点帧，默认 0）。四项核验布尔须为真，evidence 填脱敏可追溯凭证。无需署名须明确 attribution_required 为 false，须署名填 attribution，程序将其附到两平台署名段。含未解决的 restrictions、冲突许可、非 OK 状态、元数据异常、摘要不符或长度不足的曲目不可用。没有合格候选即报告原因，不以循环、空轨、旁白或未经核准的新曲替代。

```bash
scenic_run archival run
```

- 按顺序自动选择首个合规且足长的候选。自动从标有 `cover_ok:true` 并通过封面许可核验的入选真照取封面。提前检查文案，缺图、缺证或其他阻断只报告具体原因。不请求任何中间审批，不派独审，不签发或代写决定。
- 配置 REMOTE_COMPUTE_SSH 时自动执行[节点预检与增量传输](opt-remote-compute.md)，使用 SSH、Python、FFmpeg、ffprobe、NumPy、Pillow 和两种本片字体。本机先对冻结副本整批核验。只推必要配置、脱敏台账、入选静态净图、选片决定脱敏对、单首实体及运行脚本。不得推原件、视频、动画、测试替身、备选表、正片清单、语音或凭据。节点按本机完整计划摘要匹配唯一入选曲目，忽略节点上其他候选的缓存。重查选片、曲目文件摘要、许可、时长与整份计划。入选曲目缺失或核验失败即停止，不自动换曲。
- 节点 `archival batch` 连续生成首中末运镜样张，按整镜缓存一至两段，机检各段，流拷贝拼接，整轨截取淡入淡出、两遍线性归一，另压水印。自动检查双版 1080×1920、30/1 CFR、H.264 yuv420p 限幅 BT.709、48 kHz 双声道 AAC、音频流一致、帧数、接缝、黑帧、−14±0.5 LUFS、真峰值 ≤−1 dBTP、LRA 3.5–7 LU。无独立试听、样张、分段或整片审批。
- 按 delivery.json 自动拉回本版双版、输入、机检、响度与甜区抽帧，核对摘要和结果。机检通过只记 awaiting_cover。本机自动生成三层标题、正文、话题、置顶和署名草稿至 `output/archival/vN/drafts/`，并用真实照片合成封面。勿把中间材料发给用户逐项选择。
- 中断查 remote status、remote log 后重跑同一 run。复用时核对摘要，已占用的失败版原样保留，递增 archival_version。换图使用新文件名、保留旧台账，重新取得选片决定。samples、render、master 仅供技术排障，均受选片约束。

## 第二次只看合成好的封面

展示命令输出的 `cover.png`，只问是否确认这张成品封面。保留 1200×1600 无字底图、成图、240 和 300 px 缩略图与 layout.json。系列字为“老照片里的”加 city。封面需改时可用本地 `archival-copy.json` 覆盖字段，再运行 `scenic_run archival cover`。指定照片时须填写 cover_id 及其已核准的 cover_ok。示例只说明字段，不构成授权。

```json
{
  "cover_id":"H16", "cover_ok":false, "signal":"火车",
  "cover_title":"火车驶过朝阳门箭楼",
  "channels_title":"车头后面露出半座箭楼",
  "xhs_title":"从护城河边看老北京的朝阳门",
  "channels":"先看车头，再看它后面那排箭窗。",
  "xhs":"沿着护城河找一找箭楼留下的轮廓。",
  "topics":"#老北京 #朝阳门 #老照片",
  "channels_pin":"沿车头轮廓能看到箭窗。", "xhs_pin":"箭楼在车头后面。"
}
```

改版成图存入 `cover-image/archival/vN/revisions/摘要/`，原版保留。只改封面无需重审选片、换视频版本或重渲。再次展示实际成图。按 README 将第二条真实决定绑定到本版 `archival-vN-cover-image` 送审摘要，原件编号不可与选片相同。旧版独审、配乐、标题、风格或 proof 不能抵用。替换成图字节会使旧证据失效。严禁直接改写交付物或清单。

```bash
scenic_run archival publish
```

publish 自动重验选片、许可、双版机检和成图决定，写入本版 final 记录及本地 `发布稿.md`。仅核对定稿可用 `scenic_run archival final`，同样缺一不可。仅明确需要合并时使用 `scenic_run archival publish --project-copy`，只替换同级对应正片的 archival 区。共用 .scenic-publish.lock，遇并发、区内手改或标记冲突停止，保护正片和微信区。两平台正文须含完整署名。以上均不上传、不发稿、不群发、不置顶。

完整制作或受托补存时，本地定稿后按 [Step 7](../SKILL.md#step-7-视频号和小红书草稿箱) 单独办理短片的视频号与小红书草稿。只做本地定稿时到此结束。
