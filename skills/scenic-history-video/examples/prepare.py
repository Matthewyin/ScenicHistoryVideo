"""在空白测试目录生成演示输入。"""
from pathlib import Path
import json,shutil,sys,subprocess,hashlib
from custom import river

src=Path(__file__).resolve().parent
project=Path.cwd()
if any(project.iterdir()):
    sys.exit("请使用空目录")
for f in ("assets","research","tts"):
    Path(f).mkdir()
Path("research/资料阶段计划.md").write_text("- **成片背景色**：#254F60\n- **主字幕字色**：#F2F7F8\n- **主字幕描边色**：#142D38\n")
subprocess.run([sys.executable,src.parent/"references/video-production/scripts/project.py","init",".","--profile","scenic"],check=True)
shutil.copy(src/"custom.py",".")
shutil.copy(src/"tts_script.json","tts")
cfg=json.loads((src/"scenic.json").read_text())
cfg.update(fixture=True,slug=project.name)
Path("scenic.json").write_text(json.dumps(cfg,ensure_ascii=False,indent=2))
river({},0,0,(1200,1600))[0].save("assets/paper.png")
image=Path("assets/paper.png")
asset=dict(path=str(image),sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
           category="illustration",credit={"source":"隔离示例自绘图"},license_checked=True,
           privacy_checked=True)
Path("assets/manifest.json").write_text(json.dumps({"assets":[asset]},ensure_ascii=False,indent=2))
