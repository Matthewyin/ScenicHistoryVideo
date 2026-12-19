# 公众号老照片贴图

贴图始终只认正片出场表与合格补图，正片终审通过即可按原授权处理，不等[老照片短片](archival-video.md)。短片的独立选片、问题、署名段和封面不得写入微信区，单图许可不能代替视频许可。

每期完整制作在 Step 5 终审通过后执行一次。将入片真老照片与本期主题相关、核验通过的未入片老照片保存为公众号贴图草稿。写发布稿时与短片共用目标目录的 .scenic-publish.lock。冲突会明确拒写，另一方完成后可重试，禁止手动删除锁文件。仅咨询、撰稿、预览、修改 Skill 或未获授权的旧片不上传。用户要求只整理时止于本地。

## 1. 收集署名和成片帧

Step 1 在素材盘点表记录稳定的原片编号和证据，Step 3 将核准字段加入项目 `assets/manifest.json` 的 `assets` 数组。保留原有字段。示例中的名称和编号均为占位，实际值须逐项查证。

```json
{
  "assets": [
    {
      "category": "historical_photo",
      "photo_id": "P01",
      "path": "assets/p01.jpg",
      "sha256": "净边副本的真实 SHA-256 小写十六进制",
      "credit": {
        "name": "城门外的街市",
        "source": "馆藏机构及档号，或书名及图版号",
        "time": "约 1910 年",
        "author": "摄影者姓名",
        "attribution": "按许可要求补充原页链接、许可及裁切说明",
        "redistribution_ok": false
      }
    }
  ]
}
```

- 以原始题注、馆藏记录或可靠书目为准。拍摄时间可保留约数和范围，无法查证写“年代不详”或“作者不详”。不要拿上传时间、建筑年代、收藏机构或上传者填补。来源须可追溯，不写本地路径或内部备注。
- `attribution` 只放必要的许可署名，不需要时省略。对照原始授权和素材库排除项，确认允许公众号单图转载、履行署名和修改标注要求后才将 `redistribution_ok` 置为 `true`。有疑问时列出受阻项，禁止漏图冒充完整交付。 需公开署名的图片，先按许可在图片内保留完整署名并核验，记录 `credit.attribution_on_image=true`。无法满足时暂停上传或另选合规照片，不删除台账署名。
- 每张用本机项目内已核实的 JPEG 或 PNG 净边副本，小于 10 MB。检查隐私和元数据。不上传截图、字幕、水印、现代实景、地图、古画、AI 复原、三维渲染、仅用于封面的图或备选图。不同裁切共用原片编号，出图选首个入镜版本对应的完整净图。

Step 4 让渲染脚本按实际显示的素材导出出场表。Step 5 将结果合入 `render-manifest.json`，保留原有键和其他交付物。如下为字段示例，实际母版通过独立终审后才能登记 `state` 为 `PASS`。

```json
{
  "version": "v1",
  "total_frames": 2700,
  "old_photos": {
    "title": "从老照片看城门外的街市",
    "master": "示例-成片-v1.mp4",
    "supplements": [],
    "appearances": [
      {"frame": 105, "path": "assets/p01.jpg"},
      {"frame": 1930, "path": "assets/p01.jpg"}
    ]
  },
  "deliverables": [
    {"path": "示例-成片-v1.mp4", "sha256": "实际母版 SHA-256", "state": "PASS"}
  ]
}
```

- 每次出场一项，`frame` 从成片第 0 帧计算，包含转场和插片偏移。同帧按从上到下、从左到右记录。用最终母版抽帧核对，返修后重新导出。旧片没有记录时从定稿渲染脚本和母版补录，不能按文件名、素材盘点顺序或配音段序猜测。
- 另选有新增信息的清晰照片，尽量覆盖不同年代、行业和街景。逐张核对原图、地点、署名及转载许可，同样登记到素材清单。按主题或年代把净图路径依次填入 `old_photos.supplements`，如 `["assets/p02.jpg"]`。不编造帧号，入片图优先，全组去重，补充图排在后面，正文不作区分。没有合适补图时记录筛选理由。
- 贴图标题独立拟写，点明地点与老照片主题，含分组序号不超过 32 字。公众号正文和 `发布稿.md` 贴图文案每行仅列序号、画面内容 `credit.name` 和拍摄时间 `credit.time`，例如“01｜正阳门箭楼上的双时钟｜1918–1919年”。不写来源、作者、许可链接或补充标记，不加导语、标签、互动或其他平台文案。脚本按首次出现排序、按 `photo_id` 去重。超过 20 张按顺序分组，标题标注组次，每组首图为封面，清单全局连续编号。

## 2. 终审后在本机执行

在工作区根目录使用本机 Python 3.9+。下列命令的项目短名换成本期实际值。先整理，核对序号、图片、许可、署名和标题。确认符合本期授权后直接执行第二条，不重复询问。

```bash
python3 ~/.agents/skills/scenic-history-video/scripts/wechat_photos.py projects/example
python3 ~/.agents/skills/scenic-history-video/scripts/wechat_photos.py projects/example --draft
```

1. 本地整理不读公众号凭据、不联网。输出 `公众号贴图/vN-摘要/` 下的编号图片和 `清单.json`，仅更新项目根 `发布稿.md` 的专属标记区。第二条会重新生成同一份文案，修改请回到`credit.name` 或标题字段。出场和补充均为空时跳过上传，缺表不能当作无照片。
2. 写草稿时优先取本机进程的 `WECHAT_APP_ID`、`WECHAT_APP_SECRET`，两者均未设置时从工作区根 `.env` 成对读取。不打印、不写入项目、不传渲染机。母版版本、摘要或终审状态不匹配时不上传。通过[稳定版令牌](https://developers.weixin.qq.com/doc/subscription/api/base/api_getstableaccesstoken.html)调用[永久图片素材](https://developers.weixin.qq.com/doc/subscription/api/material/permanent/api_addmaterial.html)、[新增贴图草稿](https://developers.weixin.qq.com/doc/subscription/api/draftbox/draftmanage/api_draft_add.html)及[获取草稿](https://developers.weixin.qq.com/doc/subscription/api/draftbox/draftmanage/api_getdraft.html)。不调用群发或公开发布。
3. 按组核对 `newspic`、标题、逐行正文、图片数量和顺序。保留本机 `公众号贴图/微信回执.json`，同账号与同内容复用素材及草稿。标题、正文或图片发生变化时会另存新草稿，原草稿保留。切勿将回执加入正文或传到远端。
4. 若接口拒绝，报告错误码和已核验组数，修正后重跑。若有 `pending`，先按回执中的目录、文件和清单核查后台。确认已写入时将实际素材或草稿 ID 记入对应 `bucket` 的 `key`，再移除 `pending`。确认未写入才能直接清掉该标记重试。无法核实、回读不符或账号变化时保留回执并报告，不盲目重发。

## 2.0 品牌与本地接入

`scenic.json` 的 `brand` 可写 `account,watermark,watermark_size,font,brush,cats,hide,wechat_env`。hide 给出成片帧区间数组 `[[起帧,尾帧]]`，左闭右开。默认沿用本机账号，示例使用虚构账号。实测底图颜色按 `maps.osm.colors` 调整，舞台配色只读本片设计参数。公众号只填两个大写变量名，按应用 ID、应用密钥顺序，未配置仍使用原变量。凭据值只在真实授权提交时从本机读取。测试片禁止提交。

本机采用最终同版的 `render-manifest.json`、`assets/manifest.json` 和净图，保留 `old_photos.appearances`，按原规范核实并补齐 title、supplements 和许可。先执行 `python3 "$skill/scripts/wechat_photos.py" .`，无单图转载许可时停止。引擎只产出待审交付信息，不写终审通过状态，不调用带提交参数的命令。
