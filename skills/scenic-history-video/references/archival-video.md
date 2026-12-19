# Step 5.5 独立老照片短片

古建完整制作默认交付正片、独立老照片短片、公众号贴图。共用一次考证。Step 1 同步建候选台账，Step 1.5 随正片选向。正片终审通过后，按[原贴图流程](wechat-photos.md)立即办理，授权、顺序和正文格式不变。短片在独立目录制作、送审和终审，Step 6 分别交两套封面和文案。旧片补短片可以直接从下文开始。仅咨询、选片、单做贴图、口播片段或单做封面只处理所问范围。禁止自动发稿。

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
- 核对[原片号与出处](wechat-photos.md)、馆藏档号、摄影者、原卡日期、地点、方向、建筑形制、周边和许可条款。用同一底片号关联裁切，人工并排复核不同版本的翻印和裁切。引擎按 photo_id、original_id、净图摘要与 source_sha256 拦截重复。original_id 必须是原件级的馆藏号或底片编号。不同原件可共享馆藏页和 DOI。source_ref 指向具体原件时在台账另标 `source_ref_kind:"original"`，与原件号一起查重。同组只要一条把该来源标为原件，所有同值的旧条目都按原件处理，先后顺序不影响结果。缺失原始标识的旧资料先考证。不编造日期，保留约数、范围和存疑项。喜仁龙的 1924 年是书的出版年，东直门、宣武门旧脚本的“1921”要回查原件与后续台账“约1921–1922年”，宣武门铁铺“1912”同样回查“1912–1913年”。不把这些范围批量套给其他照片。
- 短片台账沿用 historical_photo、photo_id、path、sha256、credit.name/source/time/author/attribution、license、source_ref、license_checked、privacy_checked 或已核准的 privacy_exempt。执行原公版库排除、净边打码与元数据核查。每个镜头再单独核验真照、商业视频、裁切、改编、署名方式，留许可原页和核验日期。单图转载 `redistribution_ok` 与短片权利分开。需图内署名时用已有完整署名净图、`credit.attribution_on_image:true`、`credit_mode:"image"` 和归一化 `credit_box`。明确允许正文署名才选 description，CC BY 还填写 modification 和完整署名（包括许可链接）。不能兑现署名时换图或停下。不擅自上色、补绘、伪造运动、拼接不存在的机位、循环复用或拿现代实景冒充。
- 台账、署名条款与镜头操作矛盾时停止。素材、credit 和镜头里的 license、license_evidence、rights、restrictions 逐项按完整分句核对视频、封面、改编和裁切。保留已核实的标准许可名（如 CC0、Public Domain、CC BY、CC BY-SA）。许可原页链接或“馆藏记录 #123”这类索引仅用于定位证据，不能解除限制。比如“不得用于短视频”“禁止用于商业视频”都拦截视频用途。“允许商业短视频，但禁止用于视频封面”只允许前者。任一条款有条件、含义不明或不符合明确许可句式时暂停核原文，不靠改写、删掉限定词或勾选放行。禁止裁切、禁止改编、BY-ND、单图限制等不能靠勾选放行。确有独立许可时，按原件核对授予方和适用操作，在素材台账该项的 independent_license 内登记 issuer、reference、original_id、sha256（净图）、excerpt（可安全跨机的单行原文摘录）、proof_sha256（摘录 UTF-8 字节的 SHA-256，无末尾换行）、scopes 和 checked。scopes 明列 video 或 cover 以及冲突涉及的 crop、adapt，不能拿视频权限代替封面权限。
- 摘录必须明示当次用途和需要另授的操作，scopes 可缩小、不可扩大原文。例句“允许用于商业短视频及封面，允许裁切和改编”支持 video、cover、crop、adapt。仅写“允许用作封面”不能填 video，“允许用于视频封面”也只指封面。若原条款“禁止用于商业短视频”，另授须在同一对象明确覆盖商业和短视频两个限定，如“明确允许用于商业短视频”。“一般视频”“商业视频”“短视频”单项均不够，也不能拼接不同对象或分句的许可。没有相应禁令时仍按原核验范围处理。“商业视频使用权未授予”或“授权用于一般视频，不包括商业短视频”均停止待核。制作、封面生成前和净图推送前执行同一核验。签署人、授权范围和原文须独立回查，无法脱敏或不能跨机时停止。不得解除排除项、商业禁用或署名保护。
- 依[短片示例](../examples/archival.json)写 `archival.json`。示例是未授权的字段模板。授权开关只能按真实证据填写。缺图或缺证列出原因与检索建议，勿承诺出片。另建精简 `scenic.json`，先填 `{"slug":"example-archival","archival_version":"v1"}`。用 `scenic_run archival plan` 查看路线、推荐、首图细节和全局帧。无需重新制作正片、旁白审批、TTS、ASR 或 SRT。
- 五项逐张打 0–5 分，附具体观察。稀缺看同构图存量，清晰看放大后的可读性，建筑看关键构件，生活看真实活动，构图看推拉空间。待比较但暂未入选的合格照片放 `alternates`。时间演变用 landmark 串起同一地标的不同拍摄时期。首尾相接、重叠或链式重叠的日期归入同一 periods 组，组内不排先后，ids 每组仅列一张代表照。只有一组时不推荐时间演变，空间漫游按已验证的 station 编排站点，市井生活用 life 记录可见的人物、工具或交通。程序给出候选顺序和每组五项总分，人工再对照证据、观察连贯性和首帧吸引力。材料弱时只提单张细节，缺项直说。把选择、开场、取舍和证据纳入 Step 1.5 同一份决策记录。确定后存好比较稿，移除 alternates，按故事重排 shots，写清 thread，再跑 plan。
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
| 上屏 | 顶栏左侧放年代和地点，右侧固定保留水印区。图注 41 px 单行至多 16 字。画面留在 x36–1044、y280–1410。开场联审第一幅真照和音乐起音，按原甜区规则逐镜对照 |
| 互动 | 默认 interaction 为 null。仅一处可选，例如 `{"where":"xhs_pin","photo_id":"H16","detail":"车头","text":"你还记得这样的车头吗？"}`。where 仅 screen、channels、xhs、channels_pin、xhs_pin。问题和照片 detail 必须同时含这个可见细节。其他标题、图注、正文和置顶不用问句或另索互动。人工复核语义，记忆不是史实证据 |

执行[配乐双轨选曲和曲库规范](step4-5-render-and-master.md)。先查唯一共享库总账，同步实查 Pixabay 无 Content ID 新备选，合并推荐，等用户选定，留原页许可、两级台账和 SHA-256。只选足长的纯器乐，试听确认无唱词、旁白、突兀节拍和长静音。单曲放 `scenic.json` 的 bgm 数组，字段为 file（bgm/曲名）、sha256、instrumental、license_checked、no_content_id、evidence、offset（取用起点帧，默认 0）。三项布尔须为真。整轨一次截取并淡入淡出，两遍线性归一，禁用干声或空轨。短片清单不纳入语音轴。

## 节点与审查

先在独立目录运行 `scenic_run remote preflight`，只需 SSH、工作根、Python、FFmpeg、ffprobe、NumPy、Pillow 和两种本片字体。触网前核对本片目录、短名、版本、入参和拉回范围。按[增量同步](opt-remote-compute.md)核对节点负载。遵守[独立审核与派发审批](orchestration-and-audit.md)。以下各阶段分别执行，命令之间不可连续跳审。所有决定按 [README](../README.md#送审与证据) 留成对原件与摘要。短片范围是 `archival-v1-阶段`，换版使用新范围。执行者不代填决定。缺决定时读取报错摘要，逐一回查原人、原消息和对应文件。

1. 本机确认 `archival-v1-music` 的用户决定（输入为 bgm 数组里唯一的对象）。短片只推已入选、已登记且摘要相符的静态净图。正片 videos.source 不提供短片传输资格，未入选原件、动画、测试替身及视频不能作为短片图像推送。整个批次在首次 SSH 前核验，任一项不合格则整批停止。推送前核对所有文本无敏感信息，净图和音乐已获准跨机。用 `scenic_run remote push scenic.json archival.json design-tokens.json assets/manifest.json assets/train.jpg`，按清单显式列出其余入选净图。再用 `scenic_run remote push bgm/song.wav reviews/archival-v1-music-user.md reviews/archival-v1-music-user.json` 单独同步一首。勿推正片清单或语音材料。
2. `scenic_run remote run archival samples` 冻结输入。按 `render/archival-work/v1/samples.json` 清单逐项 remote pull 首中末 PNG 和 board.jpg，对照原件、方向、年代范围、首画、授权、署名与隐私。samples 必须独审通过并获用户明确确认。按白名单推送两方成对证据。
3. `scenic_run remote run archival render --chunk C01 --domcheck`。按 C01.json 回传 preview、board、甜区抽帧、机检，本段独审和用户看样均确认后推送 C01 证据，才可把命令中的 C01 换成 C02。每条短片按整镜分两段，单镜只有 C01。接缝、跨段叠化和匹配切换逐一核实。分段静音视频只作缓存，预览音轨不得用于总装。
4. `scenic_run remote run archival master` 回查全部决定和文件，流拷贝视频拼接，保留整轨配乐，单独压制水印。调用原机检全项检查两版 1080×1920、30/1 CFR、H.264 yuv420p 限幅 BT.709、48 kHz 双声道 AAC、音频流一致、帧数、接缝、黑帧、−14±0.5 LUFS、真峰值 ≤−1 dBTP、LRA 3.5–7 LU。机检成功只记 pending_review。
5. `scenic_run remote pull output/archival/v1/delivery.json`，按 files 逐项回传本版文件到本机隔离目录供审看。独立终审复检两版、首中末、转场、甜区、音乐和来源，存 `审核记录-老照片短片-v1.md` 与 final 独审证据。运行 `scenic_run archival final`，通过才交付。旧片和正片 PASS 不可移用。
6. 中断先查节点 status 和 log。阶段未完成且未落目标可重跑，已完成的阶段按摘要核对，残缺或已占用版本保留，递增 archival_version。前版中依赖一致的分段可复用，重新绑定新版审核，任何变更都须复核受影响镜头和接缝。失败版不得冒签。切勿删除或覆盖历史目录。

## 本机封面和发布稿

与正片分开按 [Step 6](step6-cover-and-publish.md) 先审标题再定风格。短片只能用已核准封面权的入选真实老照片，保留完整画面和署名，系列字为“老照片里的”加 city。用 `archival-copy.json` 保存独立三层标题和两平台草稿，示例字段如下。实际内容以照片核实结果为准。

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

- `scenic_run archival cover` 依次核对 title 和 cover 用户决定，输出 `cover-image/archival/v1/` 的 1200×1600 无字 raw、成图、240 和 300 px 缩略图以及 layout.json。实际打开两幅缩略图核字、信号词、署名和主体，按 proof 用户决定留据。仅做封面可单跑，不重做主片或旁白。
- `scenic_run archival publish --project-copy` 在终审、封面确认和文案检查后只写同级对应正片 `发布稿.md` 的 archival 区。独立补做而不需合入时去掉参数，留短片目录。同一内容重跑不重复。短片与贴图对同一个目标目录共用 .scenic-publish.lock。并发写入会明确停止，等另一方完成后重试，锁内重读并只替换本区。区内手改和标记冲突须保留原稿，人工核对。正片及微信标记区不得改写。署名段随两平台正文使用，置顶仅为草稿。此命令不会上传、公开、群发或置顶。
