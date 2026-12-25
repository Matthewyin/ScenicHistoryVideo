# 景点历史视频引擎 2.4.2

古建新片按[建筑证据与实帧](references/architecture.md)使用 `architecture check / setup / prompts`。复用原沙盘专属脚本接口。已冻结的正片与短片渲染模块保持原摘要。

[SKILL.md](SKILL.md) 管制作顺序、授权和验收。脚本在**一个项目的根目录**运行。公共制作规范随本包放在 `references/video-production/`。制作节点由本机推送必要脚本、公共检查器和明确列出的项目文件。历史项目、私有素材、账号凭据和外部库均未随引擎分发。

## 选择当前阶段

古建完整制作共用一次考证，默认交付正片、独立无口播老照片短片、公众号贴图。正片终审后贴图照常处理，短片只确认选片与成品封面，两套封面和文案互不覆盖。单项任务只走对应步骤，旧片可直接补短片。按[专册](references/archival-video.md)在独立短名目录操作，短片配置见 [archival.json](examples/archival.json)。

新片一审后先按[Step 1.5 创作策划](references/step1-5-creative.md)选择叙事方向，再写口播。策划是主会话与用户的创作决定，记录在项目决策表，不是引擎 `plan` 命令或新的签名类型。选图和建模前及样张阶段按[对象核验](references/step3-assets-and-maps.md#对象核验)对照原件。

| 阶段 | 命令 | 输入与输出 |
| --- | --- | --- |
| 素材与授权 | [assets search / prepare / video](references/step3-assets-and-maps.md) | 检索候选、净图、隐私框、联系表、片内素材台账与标准化插片 |
| 选声与锁轴 | [voice](references/step2-script-and-tts.md) | 复用选声脚本与逐字稿，生成单句、母带、字幕、字级对齐报告 |
| 地图与漫步 | [maps](references/step3-assets-and-maps.md) · [双猫](references/opt-citywalk-cats.md) | 实测投影、真实路网、古图控制点与分层视口 |
| 真三维 | [sandbox](references/opt-3d-sandbox.md) | 工笔构件、相机、墨线、演进、关键帧、动态预演与原生 30 fps 序列 |
| 样张、分段与总装 | [plan / render / master](references/step4-5-render-and-master.md) | 依赖、插片、逐章确认、补镜、混音、水印与复检 |
| 本机封面 | [cover](references/step6-cover-and-publish.md) | A–H、底图、避让框、缩略图和逐版留存 |
| 跨机 | [remote](references/opt-remote-compute.md) | 工具与服务预检、显式文件传输、日志及恢复 |
| 独立老照片短片 | [archival import / plan / selection / run / publish](references/archival-video.md) | 一次考证，独立选片、运镜和器乐时间轴、自动机检与双版、真实照片封面和本地文案 |
| 品牌与老照 | [公众号本地衔接](references/wechat-photos.md) | 账号、字体、精灵、素材库、首帧出场表和原脚本 |

在工作区运行原 `scripts/init_project.py`。新正片在新目录自动生成启用 director 的 scenic.json。保留该文件并补充配置，再放 [tts/tts_script.json](examples/tts_script.json)，需要定制时放 [custom.py](examples/custom.py)。通用配置只引用本片文件。[旧模式配置](examples/scenic.json) 仅供续制查阅，不可覆盖新片配置。新片照 [导演流程](references/director.md) 编排句镜，示例 evidence 必须换成本片一审依据。不要把示例虚构几何、题名、配音类别或调音参数当作真实项目批准结果。项目输入受信任时才执行定制代码。

- 配色、画幅、安全区和字幕来自初始化后的 `design-tokens.json`。默认字体由设计文件指定，品牌字体只在明确选定时覆盖。默认水印保留原账号，示例用虚构账号。库路径由 `PD_MATERIALS_ROOT`、`pick_voice.py --library` 和工作区 `BGM_LIBRARY_ROOT` 规则确定。完整外部曲目先遵守原选曲、去重和台账门禁，远端只用已核准的单曲或片内派生轨。
- `tts/manifest.json` 是旁白轴，`assets/manifest.json` 保留素材和授权字段，`render-manifest.json` 记录成片轴与版本。分镜输入按摘要冻结在 `render/inputs/`，不在配置里复制审批状态。跨机后用渲染节点的清单和摘要核对，退回本机时保留原清单快照，核对后采用该版。
- 命令按阶段导入。脚本不选审核员，不代替用户确认，不触发任何发布。正片的初审、二审、试听、样张、逐段确认、终审、标题和封面确认仍按原分册逐项执行。机械检查成功不会把交付状态写成 PASS。

## 送审与证据

正片先完成相应分册要求的独审、抽听或看样。老照片短片只使用下表前两项，两次决定须有不同原件编号。每次交给决定人时写明项目短名、范围、送审文件和本版摘要。首次运行下游命令会在缺证处停止并打印送审摘要，未获明确决定时停在此处。原始消息或审查单留本机，负责人逐一回查身份、消息编号、结论与附件。禁止由执行者编造、用旧版确认或把有条件的反馈改写为通过。

对每个范围和角色，保存一对同名文件 `reviews/<scope>-<role>.md` 和 `.json`。MD 摘录不含私密信息且可回查的原始明确决定，末行按空格依次写 `reference role decision scope signature` 的真实值。JSON 填写同名五个字段和 `sha256`（完整 MD 文件的 SHA-256，用 `shasum -a 256` 核实）。reference 是可回查的原件编号，限 6–100 位英文、数字、下划线和短横线，两种角色各用自己的编号。signature 是命令给出的送审摘要，覆盖短名、范围和以下输入，由 `engine.common.key` 计算。独审用 `independent` 与 `PASS`，用户用 `user` 与 `APPROVED`。缺项、否决、占位、过期或换图均需停下核实。机器核对内容和摘要，人员身份、附件归属与授权范围由负责人员回查。

决定正文只接受角色与范围匹配的完整明确决定句，末尾可有句号。独审可用“审核通过”或“PASS”，用户可用“同意”“批准”或“APPROVED”。样张可用“本批样张审查通过”与“同意按此样张继续”。这些句子仍须与本次送审文件、原件编号、角色、决定和绑定行同时匹配。仅收悉、待定、疑问、拒绝、占位、混合多项决定或有附加条件的原文均停止办理。实际决定无法匹配时，回到原对话取得本范围的明确决定，不得靠截取关键词、删减条件或代写决定放行。

| scope | 角色 | 送审范围 |
| --- | --- | --- |
| archival-selection | 用户 | 按实际顺序展示净图与地点、年代。绑定短名、城市、底片号、照片编号、路径、实际摘要、地点、核定时间及地图标志 |
| archival-vN-cover-image | 用户 | 仅展示合成好的 cover.png。绑定短名、本版范围、选片和成图字节摘要 |
| script | 独审 | 冻结口播原稿与 tts_script.json |
| voice | 用户 | 实际试听的 WAV、SRT 和语音清单 |
| visual-镜号 | 两者 | 三维输入签名、QC 拼图与首中尾 PNG |
| samples-C01 等 | 两者 | 分段签名、samples.jpg 与每镜首中尾 PNG |
| C01 等 | 两者 | 分段签名、预览、无声段与 board.jpg |
| music-0 等 | 用户 | 从零计数的单曲配置，含曲目哈希和使用区间 |
| title、cover-款式 | 用户 | 确认的主标、具体风格和底图、字体、遮罩等输入 |

只向制作节点同步阶段所需的经过脱敏的成对文件。例如送审 C01 时显式列出 `reviews/C01-independent.md`、`reviews/C01-independent.json`、`reviews/C01-user.md`、`reviews/C01-user.json`。脚本和封面确认只留本机。正片总装后仍须按原分册独立终审、核对机检报告和交付文件，再由有权人员登记结果。封面成图也须另行目检。引擎不签发任何决定。

## 旧项目迁移

只读检查旧项目并保留全部交付物。在独立工作副本使用新短名，复制旧清单、已核验设计文件和必要输入，另按当前镜号填写 scenic.json，逐项补齐语音锁轴、素材授权和摘要。不要带入旧成片、审批或渲染缓存。对缺分段签名的清单运行 `scenic_run plan --migrate`（节点用 `scenic_run remote run plan --migrate`）。旧清单和设计参数按原清单 SHA-256 原样存入 `render/history/`，新版本递增，重建分段和依赖，重新执行公共检查。核对 legacy 摘要、章节帧区间和所有 planned 状态后重新送审。已带签名的版本只用 `--revise`。不得在原项目试迁移。

## 可运行的独立小样

仅用于已配置本地语音和 Mac Studio 的隔离回归。先进入含节点配置的工作区。以下唯一使用 `fixture` 的路径由空目录生成，限定测试短名，跳过真实项目的外部人员确认步骤，仅写 `output/test/` 和 test 状态，微信提交被阻止。严禁在生产片启用。使用单进程 QC、一张静帧、两个短章节和无配乐总装。无需历史项目或外置盘。

```bash
set -e
skill="$HOME/.agents/skills/scenic-history-video"
export SCENIC_ENV="$PWD/.env"
work=$(mktemp -d)
slug="scenic-demo-$(date +%s)"
mkdir "$work/$slug"
cd "$work/$slug"
python3 -B "$skill/examples/prepare.py"
scenic_run() { python3 -B "$skill/scripts/scenic.py" "$@"; }
scenic_run remote preflight
scenic_run voice
scenic_run cover C F H
scenic_run remote push scenic.json custom.py assets/paper.png assets/manifest.json tts/manifest.json tts/narration.wav tts/narration.srt design-tokens.json render-manifest.json research/资料阶段计划.md
scenic_run remote run sandbox --mode qc
scenic_run remote pull render/gongbi_assets/qc/gate.jpg
scenic_run remote run sandbox --mode batch --shot gate
scenic_run remote run plan
scenic_run remote run render --samples
scenic_run remote run render --chunk C01 --domcheck
scenic_run remote run render --chunk C02 --domcheck
scenic_run remote run master --no-bgm
scenic_run remote pull output/test/v1/qc.json output/test/v1/render-manifest.json "output/test/v1/$slug-成片-v1.mp4" "output/test/v1/$slug-成片-v1-水印版.mp4" "output/test/v1/$slug-成片-v1.srt"
```

生成式配音每次可能不同。若字级切点不足 0.9 秒，按对齐报告改短句分行或语速。若短片动态范围超限，检查 `loudnorm.json` 和原机检报告，试听调整 `voice_gain` 后同步配置，运行 `plan --revise`，重做提示涉及的章节，递增版本重验。示例第二句降低 4.5 dB 仅适用于演示。失败目录保留，不覆盖同版重试。

## 独立短片的隔离回归

在已配置节点的私有临时工作根 `projects/scenic-demo-<唯一编号>/` 空目录用节点 Python 执行 [archival_demo.py](examples/archival_demo.py)。仅生成几何图与合成音。把 scenic.json、archival.json、design-tokens.json、assets 和 bgm 测试数据原样取回本机同名私有空目录，保留节点原件。用工作区 SCENIC_ENV，并将 REMOTE_COMPUTE_WORK_ROOT 指向此次节点临时工作根。不要推送测试替身、真实素材或凭据。

```bash
skill="$HOME/.agents/skills/scenic-history-video"
scenic_run() { python3 -B "$skill/scripts/scenic.py" "$@"; }
scenic_run archival selection
scenic_run archival run
scenic_run archival publish
```

仅 fixture 小样跳过用户决定，视频与草稿在 output/test，禁止生产定稿和正片合并。生产时在 selection 后和 run 后按[专册](references/archival-video.md)分别取得真实决定。中间无需分段操作。

## 版本与复验

2.4.0 加入按单体和分期考证、故事选向、声画绑定、三级模型与五种屋顶、构件拆解复位、离线生成提示、真老照辨认及原审核点的实帧核对。2.4.1 校验同范围证据冲突、口播单位和米制叠图。2.4.2 区分每层数与合计数，数字表述不明时须回查原件。独立使用与虚构样例见[古建分册](references/architecture.md)。

2.3.7 新增[新版编辑器逐单风险批准](references/director.md#新版编辑器逐单风险批准)。默认关闭，需单独签核再显式选择。不得重用原审批或重发旧单。常规生成、原件复用及正片和短片审批不变。

2.3.6 仅对节点预登记前、无同单并返回完整绑定证明的失败记 not_sent。JPEG 的 SQL NULL 与空对象占位须查同一项目的唯一原件后才能恢复。

2.3.5 恢复[远端 gflow 0.121.0 单图与同项目首帧视频](references/director.md#gflow-准入与复用)。须逐项目批准，旧版离线计划不能直接提交。正片渲染协议保持 2.3.4。release.py 的摘要已变，旧片原冻结环境保留，需采用新版时在副本重新核定受影响范围。

2.3.4 新正片用 [director、flow、sandbox 与实帧送审](references/director.md)。原 2.2.1 保留正片核心源文件与旧三维入口，未启用 director 的在制片不自动换版。

2.2.1 短片节点按本机单曲计划摘要核验曲目，忽略旧缓存。入选曲目缺失、摘要或授权不符时停止。

2.2.0 短片只确认入选照片与成品封面。旧版配乐、样张、逐段、终审、标题、风格及缩略图决定均不通用。保留旧项目与版本，另起工作副本。

2.1.4 短片许可按用途保留商业和短视频限定。另授原文须在同一对象上明确覆盖各层禁令，制作、封面和净图推送共用检查。

2.1.3 短片制作、封面和净图推送按原文核对实际用途。另授范围只能取摘录明确授予的权限，复杂或相互矛盾的条款须人工核实。

2.1.2 按用途核对限制与另授范围，合并新旧台账的原件级标记，短片推送逐张校验净图并在整批通过后才连接节点。

2.1.1 修复发布稿并发合并、古地图进出叠化、冲突许可校验、双焦点拉远与署名保留、共同出处去重、日期分组和独立远端预检。短片旧版请按新版本重新送审。

2.1.0 加入短片独立入口和证据范围。保留 2.0.3 正片渲染核心与源文件摘要，避免在制正片因升级失效。2.0.3 以前的移交流程见上文。

| 位置 | 实测工具 |
| --- | --- |
| 本机 | Python 3.12.1、Pillow 12.3.0、NumPy 2.2.4、OpenCV 4.10.0、FFmpeg/ffprobe 9.1、OpenSSH |
| 节点 | Python 3.12.14、Pillow 13.0.0、NumPy 2.5.5、Matplotlib 3.11.2、FFmpeg/ffprobe 7.0（libx264、AAC、loudnorm、ebur128）、Blender 5.2.5 LTS（Cycles Metal、OIDN、AgX、Freestyle） |
| 常驻服务 | 按工作区语音库文档使用 mlx-audio 0.5.7，Qwen3 TTS Base 或 CustomVoice、Qwen3 ASR、ForcedAligner。实际模型位置只读本机配置 |
| 字体 | NotoSansSC-Bold.otf、LxgwWenKai-Regular.ttf，本机和节点使用同一版本。封面和完整离线回归另需本机 `~/Library/Fonts/优设标题黑.ttf` 或 `YouSheBiaoTiHei.ttf` |

`python3 -B scripts/scenic.py --version` 查看版本。在 Skill 目录运行 `python3 -B -m unittest discover -s tests -v` 做离线验证，微信接口使用模拟响应。公共检查器位于 `references/video-production/scripts/project.py`。使用任何已有项目之前先只读检查。旧版项目不会自动迁移，先在新工作副本映射配置和现有记录。
