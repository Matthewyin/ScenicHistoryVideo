# 按镜选用离线动效 1.0

适用于景点正片、文物拆解和烹饪的局部观察镜头。沿用各自原有审批、预算、真实素材、取证和审片顺序。不得用描线补造史料、替换老照、改动路网，或代替 Blender、拍摄、流体和机械求解。普通镜头无需 motion，旧工程不得自动迁移。原引擎按文件摘要锁版本，已冻结的旧清单继续使用匹配的原版脚本。切换引擎请在新副本依原流程核对差异后重新冻结、复审。

## 第一步　锁轴并制备

先在本技能根目录（含 SKILL.md）设置下列变量，再进入已按[设计参数](design-tokens.md)初始化的本片目录。路径换成已获许可的本地文件位置。制备端需要 Python 3.12、Pillow、支持无头模式的 Chrome 或 Chromium 和 GSAP 3.15.0。本包不含第三方发行库。

```sh
export S="$PWD"
export GSAP_DIST="/path/to/gsap/dist"
export CHROME_BIN="/path/to/chrome"
cd "/path/to/project"
```

制备前先锁定画幅、核心安全区及所需的字体和颜色。下例的分镜源为 `assets/move.json`，镜号、时间和坐标须换成本片实值。全局整数帧区间左闭右开，stop 为动作首次到达终值的帧，缺省为 end−1，此后保持至 end。每轨至少两帧。cues 用锁定的词点或动作帧，start、stop、end 均可引用键名。景点导演模式的 word 须与插片偏移后的 cue.word 一致。坐标原点为成片左上角，宽高为原生像素。

```json
{"shots":["S01"],"start":0,"end":96,"cues":{"word":8,"detail":40},
 "tracks":[
   {"id":"draw","kind":"trace","start":"word","stop":35,"end":42,"stroke":"M400 600 L520 600 L520 690","width":5},
   {"id":"lens","kind":"focus","start":"detail","end":90,"at":[520,600],"radius":120,"zoom":2.1},
   {"id":"name","kind":"label","start":"detail","end":90,"at":[520,600],"text":"观察位置","gap":138}
 ]}
```

```sh
python3 -B "$S/scripts/motion.py" assets/move.json
python3 -B "$S/scripts/motion.py" assets/move.json --reverse
```

`GSAP_DIST` 必须是含下列三个文件的绝对目录。若不设 `CHROME_BIN`，依次查找 PATH 中的 `google-chrome`、`chromium` 和 macOS 默认 Chrome。显式配置时填写可执行文件绝对路径。制备时检查 gsap.min.js、DrawSVGPlugin.min.js、MotionPathPlugin.min.js 均为 3.15.0。无 CDN 或 npm，离线单次启动独立 Chrome，暂停并逐帧 seek，不录屏，不依赖播放速度。顺逆序最后一行应相同。缺库先停下核对路径和授权，不自动安装。合成端仅用原有 Python、Pillow 与对应技能依赖。

## 第二步　选轨和挂接

| 功能 | 轨道用法 |
| --- | --- |
| 多轨定时 | 在 tracks 并列各轨，id 唯一。design-tokens.json 的 motion.easing 同名值优先，其次为轨内 ease，缺省 none。可用 sine、power1–4、expo 的 in、out、inOut。 |
| 核准路径 | `{"id":"fly","kind":"move","path":"M320 470 Q590 350 760 660","start":0,"end":36}`。有 image 时用片内透明 PNG，width 是初始等比宽度，scale 是终点倍率。无图为动点。地图另按下节。 |
| 轮廓渐绘 | trace 的 stroke 使用单段绝对 SVG M、L、Q、C、Z，复杂轮廓按连续笔画拆轨。可填 color。以 at 或 anchors 为局部原点，省略时使用成片坐标。 |
| 聚焦与回位 | focus 从同一全局帧的底片取圆形局部，等比放大、停留、回位。不要遮挡证据或把示意当实物。 |
| 跟随与遮挡 | label 的 text 使用项目字色和字体。at 固定，path 随迹，anchors 按包起点逐帧填 [x,y] 或 null 隐藏，pin 跟地图。四者只选一种。job 顶层 avoid 可填多个 [左,上,右,下] 避让框。短签在显现区间满亮，优先避开已有框与实体，排不下即阻断。 |
| 遮罩与转场 | `{"kind":"wipe","id":"reveal","image":"assets/detail.png","at":[540,730],"width":420,"start":12,"stop":32,"end":72}`，按原 alpha 从左向右揭示，退场由 end 控制。仅用于授权净图局部过渡，不覆盖老照出场或原片剪辑。 |
| 逐帧与缓存 | 包含工具摘要、输入摘要、每帧状态与轮廓。多个分段同一动作共用包，shots 列全部镜号。合成缓存位于 render/motion，按包、全局帧、底片、字体、编号遮挡、避让框、实际投影及程序等计算，缺失或损坏的 PNG 自动补帧。 |

将最后一行路径填入目标镜的 `"motion":"assets/motion/<摘要>.json"`。包文件名为规范化数据摘要，实际文件校验用输出首列 SHA-256。源分镜、净 PNG、包均须按实登记，不能伪造许可或审核。每个可独立修改的镜头单独成包，跨段连续动作例外。修改后重新制备、更换分镜引用并执行原返修流程。复检相邻接缝、动作词点和源帧，禁止用新摘要继承旧决定。

### 景点正片

在 `assets/manifest.json` 逐项登记上述片内文件及来源、许可和隐私。沿用原 remote push 的精确白名单与双端摘要核对，只传冻结数据与必要输入，公共合成脚本随运行包同步。不得传浏览器、运行库、凭据或本机缓存。计划引擎校验镜号、覆盖范围、输入与登记摘要，分段前仍跑 project.py check。保留原声音、水印、配色、出场表与各级审批。

**分批与完整交接**　不带清单的增量批次、还没有分段的初始化清单沿用原流程。带已冻结分段的 render-manifest.json 如引用动效，必须同批列出设计参数、素材登记表、scenic.json、每个动效包和包内 inputs 列出的全部源分镜与净图。发送前逐镜、逐段核对摘要。景点从本机匹配的 render/inputs 章节规格取合成程序摘要。规格只用于核对，不允许推送 render 目录。仅需补传素材时不要再带旧清单。空节点依原规程先用初始化清单与必要输入执行 plan 生成节点本地规格，已有节点不覆盖异版清单。渲染启动前再检查本片实存依赖，缺件按报错路径补齐，错版先查来源和变更范围。交接通过不代替制片批准。

- 景点在 scenic.json 的 shots 挂接，执行原 `scenic.py plan`、`render --samples --chunk C01`、`render --chunk C01 --domcheck`。导演模式保留逐帧解码对照。古图或实测图只准使用 `pin` 绑定同次投影的已登记图钉，或用单条 `{"id":"way","kind":"route","start":"word","stop":68,"end":96,"routeHash":"核准摘要"}` 取代原进度。用下方命令从已核准的 bounds 提取摘要。原路线顶点、视口和 LOD 不变。带猫或到站卡的路线沿用原进度。短片仍只审选片和封面，景点引擎 2.3.7 的 gflow 新版编辑器仍须逐单授权。

```sh
python3 -B -c 'import json,hashlib; print(hashlib.sha256(json.dumps(json.load(open("assets/history_bounds.json"))["route"],sort_keys=True).encode()).hexdigest())'
```

## 离线回归

动效测试指定可用的中文字体绝对路径。完整引擎回归另需[使用指南](../../README.md)中的工具和字体，包括封面主标字体。测试使用临时目录与合成图形，不需要真实素材、账号或项目审批。

```sh
export MOTION_TEST_FONT="/path/to/font.otf"
python3 -B "$S/references/video-production/scripts/test_motion.py" -v
python3 -B "$S/references/video-production/scripts/test_motion_transfer.py"
(cd "$S" && python3 -B -m unittest discover -s tests -v)
```
