"""仅在空白 scenic-demo-* 目录生成几何测试图和合成信号，不代表历史照片、授权或审批。"""
import hashlib
import json
import wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def write(name, data):
    with Path(name).open("x") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def demo():
    slug = Path.cwd().name
    if not slug.startswith("scenic-demo-") or any(Path(".").iterdir()):
        raise SystemExit("请使用空白 scenic-demo-* 测试目录")
    Path("assets").mkdir()
    Path("bgm").mkdir()
    music = "bgm/synthetic.wav"
    with wave.open(music, "wb") as out:
        out.setparams((2,2,48000,0,"NONE",""))
        for i in range(60):
            t = np.arange(48000)/48000+i
            a = .15*10**(2.6*np.sin(t*np.pi/8)/20)
            chord = np.sin(2*np.pi*220*t)+.33*np.sin(2*np.pi*330*t)
            out.writeframes((np.column_stack([a*chord, .92*a*chord])*32767).astype("<i2").tobytes())
    write("scenic.json", dict(slug=slug,fixture=True,archival_version="v1",brand=dict(account="短片测试"),
          bgm=[dict(file=music,sha256=sha(music),instrumental=True,license_checked=True,no_content_id=True,commercial_video_ok=True,attribution_required=False,evidence="隔离合成信号")]))
    write("design-tokens.json",dict(canvas=dict(width=1080,height=1920,fps=30),
          colors=dict(background="#254F60",subtitle="#F2F7F8",outline="#142D38")))
    items, shots = [], []
    face = ImageFont.truetype(str(Path.home()/"Library/Fonts/NotoSansSC-Bold.otf"),42)
    for i, move in enumerate(["push","pull","horizontal","vertical","return","reveal","push","match","pull","return"]):
        w,h = (900,1350) if i in (3,4,9) else (1440,960)
        path = f"assets/test{i}.png"
        im = Image.new("RGB",(w,h),("#d7cdbc","#c6cec8","#b1c1c3")[i%3])
        d = ImageDraw.Draw(im)
        for j in range(0,w,60):
            d.line((j,0,j,h),fill="#9d9c97")
        for j in range(0,h,60):
            d.line((0,j,w,j),fill="#9d9c97")
        x,y = w//2,h//2
        d.rectangle((x-175,y-110,x+175,y+95), fill="#54656b")
        d.polygon([(x-225,y-110),(x,y-205),(x+225,y-110)],fill="#303940")
        d.arc((x-60,y-36,x+60,y+94),180,360,fill="#f2e7d5",width=8)
        d.text((x,y-76),f"测试图 {i+1:02}",font=face,anchor="mm")
        d.text((x,y+165),move,fill="#313a40",font=face,anchor="mm")
        d.ellipse((x-115+i*20,y+58,x-90+i*20,y+83),fill="#ecd689")
        if i == 0:
            # 开场只模拟车头与楼檐的构图，远端不需要任何馆藏图。
            d.rectangle((830,275,1300,755), fill="#353d43")
            d.ellipse((790,275,1230,715),fill="#424c54",outline="#232e36",width=18)
            d.text((1010,480),"车头示意",font=face,anchor="mm")
        im.save(path)
        date = "1939 年 8 月" if i == 0 else f"约{1900+i*3}年"
        pid = "H16-proxy" if i == 0 else f"P{i:02}"
        items.append(dict(test_only=True,path=path,sha256=sha(path),category="historical_photo",photo_id=pid,license_checked=True,
                          privacy_checked=True,credit=dict(name="几何测试图",source="本地合成测试",time=date,author="隔离程序")))
        shots.append(dict(path=path,photo_id=pid,original_id=pid,place="测试城",direction="正面",detail="檐口和圆点",station=i,
                     landmark="测试门",location_evidence="测试坐标",verified_time=date,date_evidence="虚拟年份",
                     license_evidence="仅限测试图",video_ok=True,crop_ok=True,attribution_ok=True,authentic=True,
                     caption="几何取景演示",move=move,focus=[.5,.5],subject=[.31,.27,.69,.73],
                     transition="fade" if i in (2,5,7) else "cut",match_evidence="测试图同心",
                     score=dict(稀缺=2,清晰=5,建筑辨识度=4,生活细节=0,构图潜力=5)))
    shots[0].update(cover_ok=True, place="朝阳门", detail="车头与楼檐", caption="车头与箭楼的取景示意",
                    subject=[.62,.34,.69,.54], focus=[.74,.29], end_focus=[.45,.61],
                    move="reveal", from_height=.605, to_height=.94, view_height=1060)
    # 仅在测试片插入明显的单色定位图，便于解码核对两侧淡入淡出及段间接缝。
    path = "assets/test-map.png"
    Image.new("RGB",(1440,960),"#ca302b").save(path)
    items.append(dict(test_only=True,path=path,sha256=sha(path),category="historical_map",
                      license_checked=True,privacy_checked=True,
                      credit=dict(name="单色测试图",source="本地合成测试",time="约1900年",author="隔离程序")))
    shots.insert(4,dict(path=path,original_id="map",map=True,frames=90,transition="fade",
                 place="测试城",direction="上北",detail="定位色块",location_evidence="测试坐标",
                 reason="校验地图可见时长",verified_time="约1900年",date_evidence="虚拟年份",
                 license_evidence="仅限测试图",video_ok=True,crop_ok=True,attribution_ok=True,authentic=True,
                 caption="古地图时段测试",move="push",focus=[.5,.5],subject=[.25,.25,.75,.75]))
    shots[5]["transition"]="fade"
    write("assets/manifest.json",dict(assets=items))
    write("archival.json",dict(city="测试城",thread="追踪屋檐和圆点",shots=shots,interaction=None))
    write("archival-copy.json",dict(cover_id="H16-proxy",cover_ok=True,cover_title="车头后面露出半座楼",signal="车头",
          channels_title="观察测试城的屋檐",xhs_title="同一个门楼的十次取景",channels="画面中的门楼都是几何测试图。",
          xhs="这一组只用于检查取景和转场。",topics="#取景 #测试",channels_pin="先看檐口。",xhs_pin="圆点在下方。"))


if __name__ == "__main__":
    demo()
