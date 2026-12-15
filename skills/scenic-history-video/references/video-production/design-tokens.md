# 本片设计参数

[预设](templates/design-tokens.json) 只用于初始化。样张、渲染器、叠字和质检共读本片 `design-tokens.json`，包括画布、帧率、安全区、字体、字色、动效曲线和时长。尺寸为输出像素、时间为整数帧，坐标开闭遵循各 Skill。项目特例先记录来源、适用镜头和批准人。

- 景点和拆解沿用各自原有初始化脚本。立项计划是选色依据，只在新建时抽取；脚本将实选色组转写到参数文件。旧计划缺字段时依已批样张补齐，冲突时先查决策，不盲目重抽或覆盖。口播参考音色仍由原流程确认和记录。
- 烹饪在现有的单画幅目录运行 `python3 <skill-dir>/references/video-production/scripts/project.py init PROJECT --profile cooking-9x16`，横版用 `cooking-16x9`。双版用独立目录和清单。横版的安全区、字体及对比度从已批简报填写，不继承竖版数值。
- 打样前补齐本片适用的空值。`motion.easing` 以动作名记录曲线或控制点，`motion.durationsFrames` 记实选帧数。物理仿真记录参数及缓存，不强套缓动。定稿后在清单更新 design 摘要并记录版本，保留旧版参数快照。只读载入，不能在各镜复制一套常量。
- 制作脚本从项目目录加载。例如 Python 用 `json.loads((project / "design-tokens.json").read_text(encoding="utf-8"))`，网页由项目服务器提供 JSON；Blender 的 project 由调用方显式传入。对照首张实际样图核验字体、投影外沿、平台避让和全片继承。
- 改动后查 [返修范围](render-manifest.md)。材质原色、照片、原视频、真实铭文和地图原始色彩不能用舞台配色替代。
