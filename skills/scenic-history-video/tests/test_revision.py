"""首轮独立复核反例。仅在临时目录使用合成素材与模拟请求。"""
import json
import os
from pathlib import Path
from types import SimpleNamespace
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave
from PIL import Image, PngImagePlugin

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from engine import common, assets, remote, render, cover, voice, audio


class Revision(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir,Path.cwd())
        os.chdir(tmp.name)
        for d in ("assets","reviews","tts"):
            Path(d).mkdir()
        common.save("scenic.json",dict(slug="offline"))

    def test_rejected_evidence(self):
        c=dict(id="C01",signature="old")
        for name in ("preview","output","board"):
            Path(name).write_text(name)
            c[name]=common.record(name)
        common.save("reviews/C01.json",dict(independent="PASS",user_reference="未确认",
            signature="old",**{name:c[name]["sha256"] for name in ("preview","output","board")}))
        with self.assertRaises(ValueError):
            common.confirmed(c)
        inputs=dict(signature="old",**{name:c[name]["sha256"] for name in ("preview","output","board")})
        sig=common.key(["offline","C01",inputs])
        # 负例只构造不完整或明确拒绝的决定，禁止写入真实项目。
        for decision,ref,signature in (("REJECTED","discussion01",sig),("APPROVED","未确认",sig),
                                       ("APPROVED","pending",sig),("APPROVED","discussion01","stale")):
            common.save("reviews/C01-user.json",dict(scope="C01",role="user",decision=decision,reference=ref,signature=signature))
            with self.assertRaises(ValueError):
                common.approval("C01",inputs,("user",))
        Path("board").write_text("换图")
        with self.assertRaisesRegex(ValueError,"送审版"):
            common.confirmed(c)

    def test_hard_gates(self):
        common.save("tts/tts_script.json",dict(voice_ref={"voice":"offline"}))
        with patch.object(voice,"reference") as request, self.assertRaisesRegex(ValueError,"先冻结"):
            voice.main(SimpleNamespace(redo=None))
        request.assert_not_called()
        Image.new("RGB",(8,8)).save("assets/test.png")
        common.save("scenic.json",dict(slug="offline",cover=dict(title="测试使用隔离小样",image="assets/test.png")))
        with patch.object(cover,"record_font",return_value={}), self.assertRaisesRegex(ValueError,"title-user"):
            cover.main(SimpleNamespace(styles=["C"]))
        self.assertFalse(Path("cover-image").exists())

    def test_align_boundary(self):
        seg=dict(display_text="德胜门。偏偏如此。",subtitle_lines=["德胜门。","偏偏如此。"])
        readings={"德胜":"得胜","偏偏":"翩翩"}
        words=[dict(text="得胜门翩",start_time=.1,end_time=1.3),dict(text="翩如此",start_time=1.4,end_time=2.6)]
        with self.assertRaisesRegex(ValueError,"多字"):
            voice.captions(seg,"得胜门翩翩如此",words,2.8,readings)
        words[1]["start_time"]=.4
        with self.assertRaisesRegex(ValueError,"重叠"):
            voice.captions(seg,"得胜门翩翩如此",words,2.8,readings)

    def test_zero_width_align_item(self):
        # 80ms 帧量化下短促音节可能出现 start == end，单调不重叠时应允许通过。
        seg=dict(display_text="开一座。八十二。",subtitle_lines=["开一座。","八十二。"])
        base=[
            dict(text="开",start_time=0.0,end_time=0.96),
            dict(text="一",start_time=0.96,end_time=0.96),
            dict(text="座",start_time=0.96,end_time=1.20),
            dict(text="八",start_time=1.20,end_time=1.44),
            dict(text="十",start_time=1.44,end_time=1.44),
            dict(text="二",start_time=1.44,end_time=2.40),
        ]
        subs=voice.captions(seg,"开一座八十二",base,2.40,{})
        self.assertEqual([(s["start"],s["end"]) for s in subs],[(0,1.2),(1.2,2.4)])
        # 倒序 (start > end)、重叠 (last_end > start)、越界 (end > duration + .1) 仍必须拦截。
        bad_order=[dict(x) for x in base]
        bad_order[1].update(start_time=1.04,end_time=0.96)
        bad_overlap=[dict(x) for x in base]
        bad_overlap[1].update(start_time=0.88,end_time=0.96)
        bad_bounds=[dict(x) for x in base]
        bad_bounds[-1].update(end_time=2.56)
        for bad in (bad_order,bad_overlap,bad_bounds):
            with self.assertRaisesRegex(ValueError,"重叠|倒序|越界"):
                voice.captions(seg,"开一座八十二",bad,2.40,{})

    def test_voice_recovery(self):
        def synth(env,ref,transcript,text,path,temperature):
            with wave.open(str(path),"wb") as f:
                f.setparams((1,2,24000,0,"NONE",""))
                f.writeframes(bytes(96000))
        def process(raw,dst,tempo):
            dst.write_bytes(raw.read_bytes())
        def asr(env,small,fields):
            if "text" not in fields:
                return json.dumps(dict(text=state["asr"]))
            return json.dumps(dict(items=[dict(text=c,start_time=i*.4,end_time=i*.4+state["duration"])
                                           for i,c in enumerate("河岸")]))
        state=dict(asr="错字",duration=.3)
        common.save("tts/tts_script.json",dict(voice_ref={"voice":"offline"},segments=[
            dict(id="seg_01",tone="hook",paragraph=1,display_text="河岸")]))
        args=SimpleNamespace(redo=None)
        with patch.object(voice,"fixture",return_value=True),patch.object(voice,"call_tts",side_effect=synth) as tts, \
             patch.object(voice,"process_segment_audio",process),patch.object(voice,"call_asr",asr):
            with self.assertRaisesRegex(ValueError,"ASR"):
                voice.main(args)
            state.update(asr="河岸",duration=.6)
            with self.assertRaisesRegex(ValueError,"重叠"):
                voice.main(args)
            self.assertFalse(list(Path("tts").rglob("valid.json")))
            state.update(duration=.3)
            voice.main(args)
            self.assertEqual(tts.call_count,3)
            paths=[Path("tts")/name for name in ("manifest.json","narration.wav","narration.mp3","narration.srt","segments/seg_01.wav")]
            old=list(map(common.digest,paths))
            run=subprocess.run
            def reject(cmd,*a,**kw):
                if "subtitles" in cmd:
                    raise subprocess.CalledProcessError(1,cmd)
                return run(cmd,*a,**kw)
            with patch("subprocess.run",reject), self.assertRaises(subprocess.CalledProcessError):
                voice.main(args)
            self.assertEqual(old,list(map(common.digest,paths)))
            with patch.object(voice,"call_tts",side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt):
                voice.main(SimpleNamespace(redo="seg_01"))
            self.assertEqual(old,list(map(common.digest,paths)))
            voice.main(args)
            self.assertEqual(tts.call_count,3)

    def test_mask(self):
        size=(40,24)
        Image.new("RGB",size,"blue").save("before.png")
        mask=Image.new("L",size,255)
        mask.paste(0,(0,0,20,24))
        mask.save("mask.png")
        r=render.Renderer.__new__(render.Renderer)
        r.previous=None
        r.shots=[dict(id="A",kind="photo",start=0,end=10,file="before.png"),
                 dict(id="B",kind="custom",draw="draw",start=10,end=20,transition=3,mask="mask.png")]
        im=Image.new("RGB",size,"black")
        im.paste("red",(20,0,40,24))
        with patch.object(render,"hook",return_value=(im,["old.png"])),self.assertRaisesRegex(ValueError,"遮罩"):
            r.panel(r.shots[1],10,size)
        result=[]
        with patch.object(render,"hook",return_value=(im,{"old.png":mask})):
            for f in range(10,14):
                frame,vis=r.panel(r.shots[1],f,size)
                result.append((f,frame.getchannel("R").histogram()[255],vis))
        self.assertEqual(result,[(10,0,[]),(11,0,[]),(12,480,["old.png"]),(13,480,["old.png"])])
        print("分区首帧",result)

    def test_arrival(self):
        Image.new("RGB",(500,500),"white").save("assets/map.png")
        Image.new("RGB",(50,50),"red").save("assets/old.png")
        common.save("assets/osm_bounds.json",dict(files=["assets/map.png"]*3,
            route=[[100,300],[280,300]],pins={"stop":[280,300]}))
        r=render.Renderer.__new__(render.Renderer)
        r.data={}
        r.design=dict(map=dict(labelMinPx=26))
        r.font=lambda size: common.font("NotoSansSC-Bold.otf",size)
        s=dict(id="walk",start=0,end=4,kind="map",map="osm",arrival=1,
               stops=[dict(id="stop",file="assets/old.png",text="桥头",offset=[-95,-180])])
        for i in range(4):
            im,vis=r.panel(s,i,(500,500))
            self.assertEqual(im.getpixel((200,150))==(255,0,0),i==3)
            self.assertEqual(vis,["assets/old.png"] if i==3 else [])

    def test_no_raw_media(self):
        with patch.object(assets,"ff") as encoder,self.assertRaises(ValueError):
            assets.video(dict(source="assets/raw.mp4",path="assets/clean.mp4"))
        encoder.assert_not_called()
        path=Path("assets/portrait.png")
        info=PngImagePlugin.PngInfo()
        info.add_text("note","仅用于检测附加字段")
        Image.new("RGB",(100,100)).save(path,pnginfo=info)
        files={str(path):path}
        with self.assertRaisesRegex(ValueError,"登记"):
            remote.verify_transfer(files,{})
        item=dict(**common.record(path),category="modern",credit=dict(source="合成测试图"),license_checked=True)
        common.save("assets/manifest.json",dict(assets=[item]))
        with self.assertRaisesRegex(ValueError,"隐私"):
            remote.verify_transfer(files,{})
        item.update(privacy_checked=True)
        common.save("assets/manifest.json",dict(assets=[item]))
        with self.assertRaisesRegex(ValueError,"元数据"):
            remote.verify_transfer(files,{})
        Image.new("RGB",(12,12)).save(path)
        with self.assertRaisesRegex(ValueError,"摘要"):
            remote.verify_transfer(files,{})

    def test_decision_original(self):
        scope="samples-C01"
        data=dict(signature="current",board="board")
        sig=common.key(["offline",scope,data])
        source=Path("reviews/samples-C01-user.md")
        for body in ("未确认","打回","暂缓","占位","无内容"):
            source.write_text(body+"\ndiscussion01 user APPROVED samples-C01 "+sig)
            common.save(source.with_suffix(".json"),dict(scope=scope,role="user",decision="APPROVED",
                    reference="discussion01",signature=sig,sha256=common.digest(source)))
            with self.assertRaisesRegex(ValueError,"原始决定"):
                common.approval(scope,data,("user",))
        with self.assertRaisesRegex(ValueError,"过期"):
            common.approval(scope,dict(data,board="changed"),("user",))
        source.write_text("已替换")
        with self.assertRaisesRegex(ValueError,"原文"):
            common.approval(scope,data,("user",))

    def test_visual_replacement(self):
        from engine import sandbox
        root=Path("render/gongbi_assets/qc")
        root.mkdir(parents=True)
        spec=dict(shots=dict(gate=dict(period="示意",evidence="几何回归",frames=1,camera=[1])))
        common.save("scenic.json",dict(slug="offline",sandbox=spec))
        (root/"gate.jpg").write_bytes(b"board")
        (root/"00001.png").write_bytes(b"changed")
        common.save(root/"manifest.json",dict(gate=dict(folder=str(root),signature="scene",hashes={"1":"old"})))
        with patch.dict(os.environ,BLENDER_BIN="offline"),patch.object(sandbox,"scene_signature",return_value="scene"), \
             patch.object(subprocess,"check_output",return_value="version"),patch.object(subprocess,"run") as run, \
             self.assertRaisesRegex(ValueError,"三维样张被替换"):
            sandbox.main(SimpleNamespace(mode="batch",jobs=1,shot="gate"))
        run.assert_not_called()

    def test_rollback(self):
        root=Path("tts")
        stage=root/"stage"
        stage.mkdir()
        paths=["narration.wav","narration.mp3","narration.srt","manifest.json"]
        for path in paths:
            common.save(root/path,dict(segments=[],revision="old"))
            common.save(stage/path,dict(segments=[],revision="new"))
        before=[common.digest(root/name) for name in paths]
        replace=os.replace
        def interrupt(src,dst):
            if dst==root/"narration.srt":
                raise KeyboardInterrupt()
            replace(src,dst)
        with patch.object(os,"replace",interrupt),self.assertRaises(KeyboardInterrupt):
            voice.publish(stage,root,[])
        self.assertEqual(before,[common.digest(root/name) for name in paths])

    def test_cover_dependencies(self):
        from engine import master
        spec=dict(image="assets/base.png",mask="assets/mask.png",second="assets/second.png",detail="assets/detail.png")
        for path in spec.values():
            Image.new("RGB",(10,10),"red").save(path)
        for style,k in zip("ABD",("detail","second","mask")):
            before=common.key(cover.inputs(style,spec,{}))
            Image.new("RGB",(10,10),"green").save(spec[k])
            self.assertNotEqual(before,common.key(cover.inputs(style,spec,{})))
        common.save("design-tokens.json",dict(safe=dict(watermark=[645,208,1040,260])))
        common.save("render-manifest.json",dict(tools=dict(watermark_font="stale")))
        with patch.object(master,"ff") as enc,self.assertRaisesRegex(ValueError,"水印字体"):
            master.watermark({},"unused.mp4","unused-wm.mp4",Path("."))
        enc.assert_not_called()

    def test_photo_versions(self):
        path=Path("assets/clean.png")
        Image.new("RGB",(64,64),"red").save("original.png")
        item=dict(source="original.png",path=str(path),category="modern",boxes=[],
                  source_sha256=common.digest("original.png"),privacy_checked=True,
                  license_checked=True,credit=dict(source="自绘红色像素"))
        assets.prepare([item])
        files=[path,Path("assets/manifest.json")]
        old=list(map(common.digest,files))
        assets.prepare([item])
        with self.assertRaisesRegex(ValueError,"新路径"):
            assets.prepare([dict(item,crop=[0,0,32,32])])
        self.assertEqual(old,list(map(common.digest,files)))

    def test_decision_semantics(self):
        # 仅在临时目录测试原文解析，不签发或发送项目决定。
        scope="samples-C01"
        data={"preview":common.key("隔离解析测试")}
        signature=common.key(["offline",scope,data])
        def decide(body,role="user"):
            ref="sample001"
            decision="APPROVED" if role=="user" else "PASS"
            path=Path(f"reviews/{scope}-{role}.md")
            path.write_text(f"{body}\n{ref} {role} {decision} {scope} {signature}\n")
            common.save(path.with_suffix(".json"),dict(scope=scope,role=role,decision=decision,
                        reference=ref,signature=signature,sha256=common.digest(path)))
            return common.approval(scope,data,(role,))
        for body in ("确认收到这份样张，之后再决定是否同意。","确认收悉。","确认。","是否同意？",
                     "同意按此样张继续？","暂不同意。","明确拒绝。","等审核通过再决定。",
                     "同意按此样张继续，但须先改字。","同意按此样张继续。\n本批次还没决定。",
                     "同意使用本曲。","同意（占位）。","APPROVED?","本批样张审查通过。"):
            with self.subTest(body=body), self.assertRaisesRegex(ValueError,"原始决定"):
                decide(body)
        with self.assertRaisesRegex(ValueError,"原始决定"):
            decide("通过了吗？","independent")
        for body in ("同意按此样张继续。","明确同意按此样张继续。","我同意按此样张继续！"):
            self.assertEqual(len(decide(body)),1)
        self.assertEqual(len(decide("本批样张审查通过。","independent")),1)
        with self.assertRaisesRegex(ValueError,"过期"):
            common.approval(scope,dict(preview="换图"),("user",))

    def photo(self,i):
        source=f"orig{i}.png"
        Image.new("RGB",(24,24),(20*i,50,60)).save(source)
        return dict(source=source,path=f"assets/clean{i}.png",category="modern",boxes=[],
                    source_sha256=common.digest(source),credit=dict(source="合成测试图片"),
                    license_checked=True,privacy_checked=True)

    def assert_registered(self,*items):
        entries=common.read("assets/manifest.json")["assets"]
        self.assertEqual({e["path"]:e["sha256"] for e in entries},
                         {i["path"]:common.digest(i["path"]) for i in items})
        with Image.open("assets/contact.jpg") as board:
            board.verify()

    def test_batch_preflight_retry(self):
        a,b=self.photo(1),self.photo(2)
        with patch.object(assets,"check_metadata",wraps=assets.check_metadata) as inspect:
            with self.assertRaisesRegex(ValueError,"隐私"):
                assets.prepare([a,dict(b,privacy_checked=False)])
            self.assertFalse(list(Path("assets").iterdir()))
            inspect.assert_not_called()
        assets.prepare([a,b])
        self.assert_registered(a,b)
        assets.prepare([a,b])
        self.assert_registered(a,b)

    def test_batch_stage_failure(self):
        a,b=self.photo(1),self.photo(2)
        with patch.object(assets,"check_metadata",side_effect=[None,OSError("模拟净图复检失败")]):
            with self.assertRaisesRegex(OSError,"复检失败"):
                assets.prepare([a,b])
        self.assertFalse(list(Path("assets").iterdir()))
        assets.prepare([a,b])
        self.assert_registered(a,b)

    def test_batch_commit_rollback(self):
        old,a,b=map(self.photo,(1,2,3))
        assets.prepare([old])
        Path("assets/unrelated.jpg").write_bytes(b"other")
        def snapshot():
            return {f:f.read_bytes() for f in Path("assets").rglob("*") if f.is_file()}
        before=snapshot()
        replace=os.replace
        for stop in (b["path"],"assets/contact.jpg","assets/manifest.json"):
            def interrupt(src,dst):
                replace(src,dst)
                if Path(dst)==Path(stop):
                    raise KeyboardInterrupt()
            with self.subTest(stop=stop):
                with patch.object(os,"replace",interrupt),self.assertRaises(KeyboardInterrupt):
                    assets.prepare([old,a,b])
                self.assertEqual(snapshot(),before)
        assets.prepare([old,a,b])
        self.assert_registered(old,a,b)

    def test_batch_unknown_target(self):
        a,b=self.photo(1),self.photo(2)
        unknown=Path(b["path"])
        unknown.write_bytes(b"unregistered")
        with self.assertRaisesRegex(ValueError,"来源不明"):
            assets.prepare([a,b])
        self.assertEqual(unknown.read_bytes(),b"unregistered")
        self.assertFalse(Path(a["path"]).exists())
        for target in (a["path"],"assets/contact.jpg"):
            with self.assertRaises(ValueError):
                assets.prepare([a,dict(b,path=target)])
        self.assertFalse(Path(a["path"]).exists())

    def test_batch_racing_writer(self):
        a,b=self.photo(1),self.photo(2)
        target=Path(b["path"])
        replace=os.replace
        def compete(src,dst):
            replace(src,dst)
            if Path(dst)==Path(a["path"]):
                target.write_bytes(b"outside")
        with patch.object(os,"replace",compete),self.assertRaises(FileExistsError):
            assets.prepare([a,b])
        self.assertEqual(list(Path("assets").iterdir()),[target])
        self.assertEqual(target.read_bytes(),b"outside")

    def test_batch_first_commit_failure(self):
        a,b=self.photo(1),self.photo(2)
        b["path"]="assets/album/clean.png"
        replace=os.replace
        def fail(src,dst):
            if Path(dst)==Path("assets/manifest.json"):
                raise OSError("台账提交失败")
            replace(src,dst)
        with patch.object(os,"replace",fail),self.assertRaisesRegex(OSError,"台账提交失败"):
            assets.prepare([a,b])
        self.assertFalse(list(Path("assets").iterdir()))
        assets.prepare([a,b])
        self.assert_registered(a,b)
