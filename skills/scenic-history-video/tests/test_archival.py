"""短片隔离回归。不生成批准或终审决定。"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
from engine import archival as a, archival_render as r, archival_publish as pub, remote
from engine.common import digest, key, read, save, record


class Archival(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        project = Path(tmp.name)/"scenic-demo-archival"
        project.mkdir()
        os.chdir(project)
        Path("assets").mkdir()
        self.cfg = dict(slug=project.name, fixture=True, archival_version="v1")
        save("scenic.json", self.cfg)
        save("design-tokens.json", dict(canvas=dict(width=1080,height=1920,fps=30),
            colors=dict(background="#333330",subtitle="#F5F3EB",outline="#1B1B19")))
        self.rows, self.items = [], []
        for i in range(10):
            path = f"assets/p{i}.png"
            Image.new("RGB",(200,100) if i%2 else (100,200),(120+i,80,30)).save(path)
            date = "约1921–1922年" if i < 5 else "1912–1913年"
            self.rows.append(dict(path=path, photo_id=str(i), original_id=f"底片{i}", place="测试门",direction="朝北",
                detail="屋檐下的车轮", location_evidence="题签", date_evidence="原卡", verified_time=date,license_evidence="馆藏记录 #123",
                video_ok=True,crop_ok=True,attribution_ok=True,authentic=True,caption="车轮与屋檐",station=9-i,
                subject=[.25,.25,.75,.75],focus=[.8,.5],move="push",landmark="测试门",
                score={k:3 for k in a.SCORES}))
            self.items.append(dict(path=path,sha256=digest(path),category="historical_photo",photo_id=str(i),
                license_checked=True,privacy_checked=True,credit=dict(author="隔离",source="测试图",time=date,
                                                                    name="测试",redistribution_ok=True)))
        self.spec = dict(cover_id="0",cover_ok=True,cover_title="从门楼看到一排车轮",signal="车轮",channels_title="门楼下的车",
              xhs_title="看清车轮上的花纹",channels="街口的车轮。",xhs="马车停在屋檐下。",topics="#测试",
              channels_pin="先看屋檐。",xhs_pin="再看车轮。")
        save("archival-copy.json", self.spec)
        self.write()

    def write(self, **extra):
        save("archival.json", dict(city="北京",shots=self.rows,thread="车轮",**extra))
        save("assets/manifest.json",dict(assets=self.items))

    def test_duration_and_map(self):
        self.assertEqual(a.build()["total_frames"],1470)
        self.assertEqual(a.timeline(self.rows[:6]),900)
        self.assertEqual(a.timeline(self.rows[:2]),300)
        m = dict(map=True,move="push")
        self.assertEqual(a.timeline([self.rows[1],m,self.rows[2]]),375)
        for shots in ([],[m],[m,self.rows[0]],[self.rows[0],m],[self.rows[0],dict(m,frames=91),self.rows[1]]):
            with self.assertRaises(ValueError):
                a.timeline(shots)

    def test_story(self):
        proposal = a.build()["proposal"]
        self.assertEqual(proposal["routes"]["空间漫游"]["ids"][0],"9")
        self.assertEqual(proposal["routes"]["时间演变"]["ids"][0],"5")
        self.assertIn("gap",proposal["routes"]["市井生活"])
        self.assertIsNone(a.routes(self.rows[:1])["recommendation"])
        self.assertIn("gap",a.routes(self.rows[:4])["routes"]["时间演变"])
        self.rows[0]["life"] = self.rows[1]["life"] = "车轮"
        self.assertIn("thread",a.routes(self.rows)["routes"]["市井生活"])

    def test_reproduction_is_not_video(self):
        for name in ("video_ok","crop_ok","attribution_ok","authentic"):
            with self.subTest(name=name),self.assertRaises(ValueError):
                a.validate(dict(self.rows[0],**{name:False}),self.items[0])
        self.items[0]["credit"]["attribution_on_image"]=True
        self.items[0]["credit"]["attribution"]="图源"
        with self.assertRaises(ValueError):
            a.validate(dict(self.rows[0],credit_mode="image"),self.items[0])
        for change in (dict(verified_time="1921年"),dict(direction="待核"),dict(license_evidence="NONCOMMERCIAL"),
                       dict(caption="你知道这是哪年吗？")):
            with self.assertRaises(ValueError):
                a.validate(dict(self.rows[1],**change),self.items[1])

    def test_crop_and_missing(self):
        for field in ("photo_id","original_id","sha256","source_sha256","source_ref"):
            with self.assertRaisesRegex(ValueError,"重复"):
                a.timeline([dict(self.rows[i],source_ref_kind="original",**{field:"same"}) for i in (0,1)])
        Path("assets/p0.png").rename("moved.png")
        with self.assertRaisesRegex(ValueError,"缺失"):
            a.build()

    def test_import_is_only_evidence(self):
        path = self.rows[0]["path"]
        save("legacy.json",dict(photos=[dict(path=path,sample_frames=[30],caption="01｜城楼｜1921年",sha256="0"*64)]))
        save("render-manifest.json",dict(old_photos=dict(appearances=[dict(path=self.rows[1]["path"],frame=8)],supplements=[path])))
        before = digest("render-manifest.json")
        data = a.inventory("legacy.json")
        self.assertEqual(data[0]["appearances"],[])
        self.assertEqual(data[1]["appearances"],[8])
        self.assertEqual(data[0]["credit"]["time"],"约1921–1922年")
        self.assertTrue(data[0]["supplement"])
        self.assertEqual(len(data[0]["issues"]),2)
        self.assertFalse(data[0]["video_ok"])
        self.assertEqual(before,digest("render-manifest.json"))
        save("bad.json",dict(photos=[dict(path="../not.jpg")]))
        with self.assertRaises(ValueError):
            a.inventory("bad.json")

    def test_geometry(self):
        for move in a.MOVES:
            s = dict(self.rows[0],move=move,credit_box=[.05,.18,.08,.21])
            frames = [r.camera(s,j/149) for j in range(150)]
            self.assertGreater(len(set(frames)),60)
            for (l,t,x,y),prev in zip(frames[1:],frames):
                self.assertTrue(0<=l<=.05 and 0<=t<=.18 and .75<=x<=1 and .75<=y<=1)
                self.assertAlmostEqual(x-l,y-t)
                self.assertLess(max(abs(a-b) for a,b in zip((l,t,x,y),prev)),.01)
            if move=="return":
                self.assertEqual(frames[0],frames[-1])

    def test_match_and_transition(self):
        self.rows[1].update(move="match",transition="fade")
        with self.assertRaisesRegex(ValueError,"同位"):
            a.timeline(self.rows)
        self.rows[1]["match_evidence"]="同位核准"
        self.write()
        plan=a.build()
        with self.assertRaisesRegex(ValueError,"焦点"):
            list(r.frames(plan,0,294,True))
        self.rows[1]["move"]="pull"
        self.write()
        plan=a.build()
        sequence = list(r.frames(plan,147,294,True))
        self.assertEqual([f[0] for f in sequence],[147,220,293])
        self.assertNotEqual(sequence[0][1].getpixel((150,1150)),sequence[-1][1].getpixel((150,1150)))

    def test_no_repeat_ask(self):
        plan=a.build()
        self.assertNotIn("？",pub.copy_text(plan,self.spec))
        plan["interaction"]=dict(where="xhs",photo_id="0",detail="车轮",text="你见过这样的车轮吗？")
        self.assertEqual(pub.copy_text(plan,self.spec).count("？"),1)
        with self.assertRaises(ValueError):
            pub.copy_text(plan,dict(self.spec,channels_pin="你还记得车轮吗？"))
        for text in ("车轮拍于哪年？","你见过吗？","车轮？真的？"):
            plan["interaction"]["text"]=text
            with self.assertRaises(ValueError):
                pub.copy_text(plan,self.spec)

    def test_merge(self):
        p=Path("发布稿.md")
        prior="正片\r\n<!-- scenic-history-video:wechat:start -->\r\n01｜城楼｜约1921年\r\n<!-- scenic-history-video:wechat:end -->\r\n手写"
        p.write_bytes(prior.encode())
        pub.merge(p,"短片")
        sha=digest(p)
        pub.merge(p,"短片")
        self.assertEqual(sha,digest(p))
        pub.merge(p,"换版")
        self.assertTrue(p.read_bytes().startswith(prior.encode()))
        self.assertEqual(p.read_text().count(pub.START),1)
        p.write_text(p.read_text().replace("换版","手改"))
        with self.assertRaisesRegex(ValueError,"手改"):
            pub.merge(p,"新内容")
        p.write_text(pub.END)
        with self.assertRaisesRegex(ValueError,"标记"):
            pub.merge(p,"新内容")

    def test_cover(self):
        plan=a.build()
        pub.publish(plan,"cover")
        pub.publish(plan,"publish")
        folder=r.output(plan)
        for name,size in (("phone-240",(240,320)),("phone-300",(300,400)),("cover-raw",(1200,1600)),("cover",(1200,1600))):
            with Image.open(folder/"cover"/(name+".png")) as im:
                self.assertEqual(im.size,size)
        self.assertFalse(Path("发布稿.md").exists())
        with self.assertRaises(ValueError):
            pub.publish(plan,"publish",True)
        with self.assertRaises(ValueError):
            r.master(plan,Path("."),[],{})

    def production_case(self):
        cfg = dict(slug=Path.cwd().name, archival_version="v1")
        save("scenic.json", cfg)
        return cfg

    def test_old_approval(self):
        cfg = self.production_case()
        for scope in ("archival-v1-music","archival-v1-samples","archival-v1-C01","archival-v1-proof","C01"):
            save(f"reviews/{scope}-user.json",dict(scope=scope))
        with patch.object(remote,"env",lambda names:{n:"/offline" for n in names}), patch.object(remote,"subprocess") as ssh:
            for action,items in (("push",["scenic.json"]),("push",["assets/p0.png"]),("run",["archival","batch"])):
                with self.assertRaisesRegex(ValueError,"archival-selection"):
                    remote.main(SimpleNamespace(action=action,items=items))
            ssh.run.assert_not_called()
            ssh.Popen.assert_not_called()
        for action in ("samples","render","master","batch","run","cover","publish","final"):
            with self.assertRaisesRegex(ValueError,"archival-selection"):
                a.main(SimpleNamespace(action=action))
        save("reviews/archival-selection-user.json",dict(scope="archival-v1-C01"))
        with self.assertRaisesRegex(ValueError,"过期"):
            a.selected(a.build(cfg))
        self.assertFalse(Path("render").exists())

    def test_bound_selection(self):
        self.production_case()
        first = a.selection(a.build())
        self.rows[0]["focus"] = [.2,.2]
        self.write()
        self.assertEqual(a.selection(a.build()),first)
        self.rows.reverse()
        self.write()
        self.assertNotEqual(a.selection(a.build()),first)
        self.rows.reverse()
        path = Path(self.rows[0]["path"])
        Image.new("RGB",(120,100),"red").save(path)
        self.items[0]["sha256"]=digest(path)
        self.write()
        self.assertNotEqual(a.selection(a.build()),first)
        with patch.object(a,"approval",side_effect=ValueError("选片过期")) as check:
            with self.assertRaisesRegex(ValueError,"选片过期"):
                a.main(SimpleNamespace(action="run"))
            self.assertEqual(check.call_args.args,("archival-selection",a.selection(a.build()),("user",)))

    def song(self):
        import wave
        path=Path("bgm/signal.wav")
        path.parent.mkdir()
        with wave.open(str(path),"wb") as wav:
            wav.setparams((1,2,8000,0,"NONE",""))
            wav.writeframes(b"\x01\x00"*8000*52)
        return dict(file=str(path),sha256=digest(path),instrumental=True,license_checked=True,no_content_id=True,
                    commercial_video_ok=True,attribution_required=False,evidence="隔离合成信号")

    def test_music_selection_and_rights(self):
        song=self.song()
        invalid=[dict(song,**change) for change in (dict(license_checked=False),dict(offset=120),
                 dict(no_content_id=False),dict(sha256="0"*64),dict(commercial_video_ok=False),
                 dict(instrumental=False),dict(attribution_required=True),dict(evidence="禁止商用"),
                 dict(restrictions="不得使用"),dict(license="禁止用于商业视频"),dict(content_id=True))]
        plan=dict(a.build(),music=invalid)
        with self.assertRaisesRegex(ValueError,"没有合规"):
            a.choose_music(plan)
        plan["music"] = invalid+[song]
        a.choose_music(plan)
        self.assertEqual(plan["music"],[song])
        plan["music"][0]["attribution"]="隔离曲名与作者"
        self.assertIn("隔离曲名与作者",pub.copy_text(plan,self.spec))

    def test_remote_cached_music(self):
        cfg = self.production_case()
        second = self.song()
        first = dict(second,file="bgm/previous.wav")
        cfg["bgm"] = [first, second]
        save("scenic.json",cfg)
        local_plan = a.build()
        a.choose_music(local_plan)
        self.assertEqual(local_plan["music"],[second])
        expected = key(local_plan)
        args = SimpleNamespace(action="run",items=["archival","batch"])
        with patch.object(a,"approval",return_value={}), patch.object(remote,"env",lambda names:dict.fromkeys(names,"/offline")), \
             patch.object(remote,"subprocess") as transport:
            transport.run.return_value = SimpleNamespace(returncode=0)
            remote.main(args)
            self.assertIn("SCENIC_ARCHIVAL_INPUT="+expected,transport.run.call_args.args[0][-1])
        Path(first["file"]).write_bytes(Path(second["file"]).read_bytes())
        with patch.object(a,"approval",return_value={}),patch.dict(os.environ,{"SCENIC_ARCHIVAL_INPUT":expected}), \
             patch.object(r,"produce") as produce,patch.object(a,"check_metadata",wraps=a.check_metadata) as checked:
            a.main(SimpleNamespace(action="batch"))
            self.assertEqual(produce.call_args.args[0],local_plan)
            self.assertEqual([str(c.args[0]) for c in checked.call_args_list if c.args[0].suffix==".wav"],[second["file"]])
        with patch.object(a,"approval",return_value={}),patch.object(remote,"env",lambda names:dict.fromkeys(names,"/offline")), \
             patch.object(remote,"subprocess") as transport:
            args.archival_input = expected
            transport.run.return_value = SimpleNamespace(returncode=0)
            remote.main(args)
            self.assertIn("SCENIC_ARCHIVAL_INPUT="+expected,transport.run.call_args.args[0][-1])

    def test_remote_locked_music_failures(self):
        second = self.song()
        first = dict(second,file="bgm/previous.wav")
        save("scenic.json",dict(self.cfg,bgm=[first,second]))
        plan = a.build()
        plan["music"] = [second]
        path = Path(second["file"])
        path.rename(first["file"])
        def reject(expected, reason):
            with patch.dict(os.environ,{"SCENIC_ARCHIVAL_INPUT":expected}),patch.object(r,"produce") as produce:
                with self.assertRaisesRegex(ValueError,reason):
                    a.main(SimpleNamespace(action="batch"))
                produce.assert_not_called()
        reject(key(plan),"文件缺失")
        path.write_bytes(b"changed")
        reject(key(plan),"摘要不符")
        path.write_bytes(Path(first["file"]).read_bytes())
        reject(key(dict(plan,thread="其他分镜")),"节点输入")
        save("scenic.json",dict(self.cfg,bgm=[first]))
        reject(key(plan),"节点输入")
        for fields, reason in ((dict(license_checked=False),"授权"), (dict(license="禁止用于商业视频"),"许可"),
                               (dict(no_content_id=False),"Content ID"), (dict(offset=120),"不足长")):
            changed = dict(second,**fields)
            save("scenic.json",dict(self.cfg,bgm=[first,changed]))
            with self.subTest(fields=fields):
                reject(key(plan),"节点输入")
                reject(key(dict(plan,music=[changed])),reason)

    def test_frozen_short_batch(self):
        cfg=self.production_case()
        song=self.song()
        cfg["bgm"]=[dict(song,file="bgm/unavailable.wav",no_content_id=False),song]
        save("scenic.json",cfg)
        names=["scenic.json","archival.json","assets/manifest.json","design-tokens.json",
               *(s["path"] for s in self.rows),song["file"]]
        with patch.object(a,"approval",return_value={}) as selected,patch.object(remote,"approval",side_effect=AssertionError):
            with remote.push_inputs(names,cfg) as streams:
                self.assertEqual(selected.call_args.args,("archival-selection",a.selection(a.build()),("user",)))
                self.assertEqual(set(selected.call_args.kwargs["files"]).intersection(names),set(names))
                self.assertEqual(streams[song["file"]][1],song["sha256"])
                self.assertFalse(any("reviews" in name or "voice.py" in name for name in streams))
            song["no_content_id"]=False
            save("scenic.json",cfg)
            with self.assertRaisesRegex(ValueError,"没有合规"):
                with remote.push_inputs(names,cfg):
                    self.fail("不合规配乐不应进入传输阶段")

    def test_automatic_sequence_and_cover(self):
        cfg=self.production_case()
        cfg["bgm"]=[self.song()]
        save("scenic.json",cfg)
        self.rows[0]["cover_ok"]=True
        self.write()
        save("archival-copy.json",{})
        plan=a.build()
        base=r.output(plan)
        stages=[]
        def render(current,target,start,end,samples):
            stages.append(target.name)
            target.mkdir()
            (target/"board.jpg").write_bytes(b"board")
            if not samples:
                save(target/"qc.json",dict(passed=True))
                for suffix in ("video","preview"):
                    (target/f"chunk_{target.name[1:]}_{suffix}.mp4").write_bytes(b"chunk")
        def master(current,root,chunks,evidence):
            self.assertEqual(len(chunks),2)
            self.assertTrue(all(set(evidence[k])=={"files"} for k in ("samples","C01","C02")))
            stages.append("master")
            base.mkdir(parents=True)
            save(base/"inputs.json",dict(plan=current,evidence=evidence))
            save(base/"loudnorm.json",dict(second=dict(normalization_type="linear")))
            (base/"watermark.png").write_bytes(b"wm")
            (base/"frame.jpg").write_bytes(b"frame")
            qc=dict(passed=True,sweetspot_frames=[str(base/"frame.jpg")])
            for field,suffix in (("main_video",""),("watermark_video","-水印版")):
                video=base/(plan["slug"]+"-老照片-v1"+suffix+".mp4")
                video.write_bytes(b"clip")
                qc[field]=dict(file=str(video),nb_frames=current["total_frames"])
            save(base/"qc.json",qc)
            save(base/"delivery.json",dict(signature=key(current),state="awaiting_cover",evidence=key(evidence),
                                           files=[record(path) for path in base.iterdir()]))
        def command(action):
            a.main(SimpleNamespace(action=action,project_copy=False))
        with patch.object(a,"approval",return_value={"selection":{}}) as check, patch.object(a,"env",return_value={"REMOTE_COMPUTE_SSH":""}), \
             patch.object(r,"soundtrack",return_value=dict(track=record("scenic.json"))), patch.object(r,"render",render), patch.object(r,"master",master):
            command("run")
            self.assertEqual(stages,["samples","C01","C02","master"])
            self.assertTrue(all(call.args==("archival-selection",a.selection(plan),("user",)) for call in check.call_args_list))
            self.assertFalse(Path("reviews").exists())
            self.assertFalse((base/"final").exists())
            cover=Path("cover-image/archival/v1/cover.png")
            initial=digest(cover)
            save("reviews/archival-v1-proof-user.json",dict(scope="archival-v1-proof"))
            for action in ("final","publish"):
                with self.assertRaisesRegex(ValueError,"archival-v1-cover-image"):
                    command(action)
            self.assertFalse(Path("发布稿.md").exists())
            with patch.object(pub,"approval",return_value={"selection":{}}), self.assertRaisesRegex(ValueError,"分别确认"):
                command("final")
            with patch.object(pub,"approval",return_value={"image":{}}) as proof:
                command("publish")
                self.assertEqual(proof.call_args.args,("archival-v1-cover-image",dict(selection=a.selection(plan),image=initial),("user",)))
            self.assertEqual(len(list((base/"final").glob("*.json"))),1)
            self.assertIn("老照片",Path("发布稿.md").read_text())
            self.rows[0]["cover_ok"]=False
            self.rows[1]["cover_ok"]=True
            self.write()
            save("archival-copy.json",dict(self.spec,cover_id="1"))
            command("run")
            self.assertEqual(stages,["samples","C01","C02","master"])
            revision=next(cover.parent.glob("revisions/*/cover.png"))
            self.assertNotEqual(initial,digest(revision))
            self.assertEqual(initial,digest(cover))
            with patch.object(pub,"approval",side_effect=ValueError("封面过期")) as proof, self.assertRaisesRegex(ValueError,"封面过期"):
                command("final")
            self.assertEqual(proof.call_args.args[1]["image"],digest(revision))
            original=revision.read_bytes()
            revision.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"已变更"):
                command("publish")
            revision.write_bytes(original)
            qc=read(base/"qc.json")
            save(base/"qc.json",dict(qc,passed=False))
            delivery=read(base/"delivery.json")
            delivery["files"]=[record(f["path"]) for f in delivery["files"]]
            save(base/"delivery.json",delivery)
            with self.assertRaisesRegex(ValueError,"终检"):
                command("final")

    def test_recovery(self):
        plan=a.build()
        args=SimpleNamespace(action="render",chunk=2,domcheck=True)
        with patch.object(r,"soundtrack",return_value=dict(track=dict(path="scenic.json",sha256=digest("scenic.json")))):
            with self.assertRaisesRegex(ValueError,"samples"):
                r.produce(plan,args)
            with self.assertRaisesRegex(ValueError,"分镜"):
                r.produce(dict(plan,thread="改版"),args)
        plan["music"]=[]
        with self.assertRaisesRegex(ValueError,"纯器乐"):
            r.soundtrack(plan,Path("."))
        with self.assertRaises(ValueError):
            remote.verify_transfer({"assets/p0.png":Path("assets/p0.png")},dict(self.cfg, photos=[dict(source="assets/p0.png")]))

    def test_cache_signature(self):
        plan=a.build()
        track=dict(sha256="track")
        def sig():
            return r.segment_key(plan,{},735,1470,track)
        start=sig()
        plan["shots"][0]["focus"]=[.25,.3]
        self.assertEqual(start,sig())
        plan["shots"][5]["transition"]="fade"
        second=sig()
        plan["shots"][4]["focus"]=[.4,.2]
        self.assertNotEqual(second,sig())

    def test_copy_race_both_orders(self):
        import wechat_photos as wx
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        p=Path("发布稿.md")
        receipt=Path("公众号贴图/微信回执.json")
        save(receipt, {"fixture": True})
        before=digest(receipt)
        original=os.replace
        for wx_first in (False,True):
            p.write_bytes("手写前言\r\n".encode())
            wx.update_copy(Path("."),[("原题","01｜原图｜1912年",[])])
            pub.merge(p,"旧稿")
            with p.open("ab") as f:
                f.write("手写尾注".encode())
            actions=[lambda: pub.merge(p,"新短片"),
                     lambda: wx.update_copy(Path("."),[("新贴图","01｜新图｜1913年",[])])]
            if wx_first:
                actions.reverse()
            ready,release=Event(),Event()
            def pause(src,dst):
                ready.set()
                if not release.wait(5):
                    raise TimeoutError("未调度并发写入")
                original(src,dst)
            with ThreadPoolExecutor(max_workers=1) as pool, patch.object(os,"replace",side_effect=pause):
                first=pool.submit(actions[0])
                try:
                    self.assertTrue(ready.wait(5))
                    with self.assertRaisesRegex(ValueError,"正在合并"):
                        actions[1]()
                finally:
                    release.set()
                first.result()
            actions[1]()
            self.assertTrue(p.read_bytes().startswith("手写前言\r\n".encode()))
            self.assertTrue(p.read_text().endswith("手写尾注"))
            for word in ("新短片","新贴图","01｜新图｜1913年",pub.START,wx.BEGIN):
                self.assertEqual(p.read_text().count(word),1)
            self.assertEqual(before,digest(receipt))

    def test_map_pixels_and_caption(self):
        from itertools import product, islice
        from hashlib import sha256
        from engine.common import font
        plan=a.build()
        plan["shots"]=shots=plan["shots"][:3]
        for s,color in zip(shots,("blue","red","green")):
            Image.new("RGB",(120,100),color).save(s["path"])
            s["sha256"]=digest(s["path"])
        shots[1].update(map=True,caption="古地图")
        def caption(im):
            return sha256(im.crop((42,1420,1038,1490)).tobytes()).digest()
        mapsign=caption(r.layout(plan,shots[1],r.photo(shots[1]["path"]),
                         font("NotoSansSC-Bold.otf",28),font("NotoSansSC-Bold.otf",41))(.5))
        for n,enter,leave in product((60,90),("cut","fade"),("cut","fade")):
            with self.subTest(n=n,enter=enter,leave=leave):
                shots[1].update(frames=n,transition=enter)
                shots[2]["transition"]=leave
                a.timeline(shots)
                end=150+n
                observed=[]
                for start,stop in ((150,end),(end,end+150)):
                    for i,im,_ in islice(r.frames(plan,start,stop,False),n if start==150 else 10):
                        red=im.getpixel((540,950))[0]
                        self.assertEqual(red>0,150<=i<end)
                        self.assertEqual(caption(im)==mapsign,150<=i<end)
                        if red:
                            observed.append(red)
                self.assertEqual(len(observed),n)
                self.assertEqual(observed[0]<255,enter=="fade")
                self.assertEqual(observed[-1]<255,leave=="fade")
        before=r.segment_key(plan,{},0,end,{"sha256":"track"})
        shots[2]["focus"]=[.3,.6]
        self.assertNotEqual(before,r.segment_key(plan,{},0,end,{"sha256":"track"}))

    def test_rights_conflicts(self):
        item=self.items[0]
        item["credit"]["attribution"]="测试图作者"
        shot=dict(self.rows[0],credit_mode="description",modification="裁切、缓推")
        for terms in ("CC BY-ND 4.0","禁止改编","禁止裁切","不得剪裁","仅限单图转载","禁止用于视频"):
            with self.subTest(terms=terms),self.assertRaisesRegex(ValueError,"许可冲突"):
                a.validate(shot,dict(item,license=terms))
        for field in ("video_ok","crop_ok","adapt_ok"):
            with self.assertRaisesRegex(ValueError,"许可冲突"):
                a.validate(shot,dict(item,**{field:False}))
        item["license"]="CC BY-ND 4.0"
        import hashlib
        excerpt = "允许用于视频、封面及改编"
        perm=dict(checked=True,scopes=["video","adapt"],original_id=shot["original_id"],sha256=item["sha256"],
                  issuer="隔离测试",reference="测试条目",excerpt=excerpt,proof_sha256=hashlib.sha256(excerpt.encode()).hexdigest())
        item["independent_license"]=perm
        a.validate(shot,item)
        with self.assertRaisesRegex(ValueError,"cover"):
            self.rows[0]=shot
            self.write()
            pub.publish(a.build(),"cover")
        for changed in (dict(original_id="其他底片"),dict(scopes=["cover","adapt"]),dict(sha256="0"*64),
                        dict(checked=False),dict(reference="待核"),dict(proof_sha256=""),dict(excerpt="篡改")):
            with self.assertRaisesRegex(ValueError,"许可冲突"):
                a.validate(shot,dict(item,independent_license=dict(perm,**changed)))
        a.rights(shot,dict(item,independent_license=dict(perm,scopes=["cover","adapt"])),cover=True)
        item["credit"]["attribution_on_image"]=True
        with self.assertRaisesRegex(ValueError,"保护图内署名"):
            a.validate(shot,item)

    def test_focus_transfer_and_credit(self):
        plan=a.build()
        im=Image.new("RGB",(810,562))
        s=dict(self.rows[0],move="reveal",subject=[.62,.34,.69,.54],focus=[.74,.29],end_focus=[.45,.61],
               from_height=.605,to_height=.94,view_height=1060)
        boxes=[r.view(s,im,i/149)[1] for i in range(150)]
        self.assertGreater(boxes[0][0],.51)
        self.assertLess(boxes[-1][0],.2)
        for (x,y,b,d),prev in zip(boxes[1:],boxes):
            self.assertTrue(0<=x<=.62<.69<=b<=1 and 0<=y<=.34<.54<=d<=1)
            self.assertLess(max(abs(p-q) for p,q in zip((x,y,b,d),prev)),.006)
            self.assertGreater(d-y,prev[3]-prev[1])
        with self.assertRaisesRegex(ValueError,"保护框"):
            r.view(dict(s,credit_box=[0,.9,1,1]),im,0)
        signed=dict(self.rows[0],credit_box=[0,.9,1,1])
        with self.assertRaisesRegex(ValueError,"静止"):
            r.layout(plan,signed,im,r.font("NotoSansSC-Bold.otf",28),r.font("NotoSansSC-Bold.otf",41))
        signed.update(move="pull",whole_pull=True)
        self.assertNotEqual(r.view(signed,im,0)[0],r.view(signed,im,1)[0])
        self.assertTrue(all(r.view(signed,im,i/149)[1]==(0,0,1,1) for i in range(150)))

    def test_shared_source_not_negative(self):
        photos=[dict(row,source_ref="共同馆藏 DOI") for row in self.rows[:2]]
        a.unique(photos)
        for name in ("photo_id","original_id","source_sha256"):
            with self.assertRaisesRegex(ValueError,"重复"):
                a.unique([dict(s,**{name:"同底片"}) for s in photos])

    def test_connected_periods(self):
        def route(*ranges):
            return a.routes([dict(s,verified_time=t) for s,t in zip(self.rows,ranges)])["routes"]["时间演变"]
        ab=["1900–1910年","1905–1915年"]
        grouped=route(*ab,"1920年")
        self.assertEqual(grouped["periods"][0]["ids"],["0","1"])
        self.assertEqual(grouped["ids"],["0","2"])
        self.assertIn("先后不确定",grouped["thread"][0])
        self.assertIn("gap",route(*ab,"1906年"))
        self.assertIn("gap",route(*ab,"1915–1920年"))
        self.assertEqual(len(route(*ab,"1915–1920年","1930年")["periods"]),2)
        self.assertEqual(len(route("1900年","1915年","1920年")["periods"]),3)

    def test_remote_before_ssh(self):
        prod=dict(slug=Path.cwd().name,archival_version="v1")
        settings=dict(REMOTE_COMPUTE_SSH="offline",REMOTE_COMPUTE_WORK_ROOT="/remote",
                      REMOTE_PYTHON_BIN="/py",REMOTE_FFMPEG_BIN="/ff",REMOTE_FFPROBE_BIN="/probe")
        def run(action,*items):
            remote.main(SimpleNamespace(action=action,items=list(items)))
        with patch.object(remote,"env",side_effect=lambda names:{n:settings.get(n,"") for n in names}), \
             patch.object(remote.subprocess,"run") as ssh, patch.object(remote.subprocess,"Popen") as holder, \
             patch.object(remote.urllib.request,"build_opener") as service:
            ssh.return_value.returncode=0
            with patch.object(remote,"config",return_value=dict(prod,slug="gate")):
                for args in [("preflight",),("run","archival","samples"),("push","scenic.json"),
                             ("pull","output/archival/v1/qc.json")]:
                    with self.assertRaisesRegex(ValueError,"独立"):
                        run(*args)
            with patch.object(remote,"config",return_value=prod):
                for args in [("push","tts/manifest.json"),("push","render-manifest.json"),
                             ("pull","output/archival/v2/qc.json"),("pull","render-manifest.json"),
                             ("run","voice"),("run","archival","final")]:
                    with self.assertRaises(ValueError):
                        run(*args)
                ssh.assert_not_called()
                holder.assert_not_called()
                run("preflight")
                with patch.object(a,"approval",return_value={}),patch.object(a,"choose_music"):
                    run("run","archival","samples")
                self.assertIn("/remote/projects/"+prod["slug"],ssh.call_args.args[0][-1])
                self.assertNotRegex(str(ssh.call_args_list).lower(),"blender|tts|asr")
                service.assert_not_called()
            with remote.push_inputs(["scenic.json"],self.cfg) as streams:
                self.assertFalse(any("sandbox" in n or "gongbi" in n or "voice" in n for n in streams))

    def test_usage_and_negation(self):
        for field in ("ledger", "credit", "shot"):
            for phrase in ("不得用于短视频","禁止用于商业视频","未经许可不得用于商业推广类短视频",
                           "商业性质的视频禁止使用","短视频授权范围见附件","允许用于非商业视频","使用范围另行协商","仅供内阅","允许用于视频，但须另获许可"):
                with self.subTest(field=field,phrase=phrase):
                    record={"ledger":self.items[0],"credit":self.items[0]["credit"],"shot":self.rows[0]}[field]
                    record["restrictions"]=phrase
                    self.write()
                    with self.assertRaisesRegex(ValueError,"许可冲突"):
                        a.build()
                    del record["restrictions"]
        for phrase in ("允许用于一般视频","明确授权商业或短视频","可用于短视频和封面","商业视频已授权"):
            self.items[0]["restrictions"]=phrase
            self.write()
            self.assertEqual(a.build()["shots"][0]["photo_id"],"0")
        self.items[0]["restrictions"]="允许用于商业短视频，但禁止用于商业视频封面"
        self.write()
        plan=a.build()
        with self.assertRaisesRegex(ValueError,"cover"):
            pub.publish(plan,"cover")
        self.items[0]["restrictions"]="明确允许视频和封面使用"
        self.rows[0]["license"]="禁止用于短视频封面"
        self.write()
        with self.assertRaisesRegex(ValueError,"cover"):
            pub.publish(a.build(),"cover")
        del self.rows[0]["license"]
        self.items[0]["restrictions"]="禁止用于商业视频，允许用于封面"
        self.write()
        a.rights(self.rows[0],self.items[0],cover=True)
        with self.assertRaisesRegex(ValueError,"video"):
            a.build()

    def test_specific_permit_scope(self):
        import hashlib
        shot=self.rows[0]
        item=self.items[0]
        item["restrictions"]="不得用于短视频，禁止用于商业封面"
        excerpt="允许用于短视频和商业封面"
        permit=dict(scopes=["video"],original_id=shot["original_id"],sha256=item["sha256"],
                    issuer="隔离测试",reference="测试专用记录",checked=True,excerpt=excerpt,
                    proof_sha256=hashlib.sha256(excerpt.encode()).hexdigest())
        item["independent_license"]=permit
        self.write()
        plan=a.build()
        with self.assertRaisesRegex(ValueError,"cover"):
            pub.publish(plan,"cover")
        permit["scopes"]=["cover"]
        self.write()
        with self.assertRaisesRegex(ValueError,"video"):
            a.build()
        a.rights(shot,item,cover=True)
        permit["scopes"]=["cover","video"]
        permit["excerpt"]="禁止用于商业短视频"
        permit["proof_sha256"]=hashlib.sha256(permit["excerpt"].encode()).hexdigest()
        self.write()
        with self.assertRaisesRegex(ValueError,"许可冲突"):
            a.build()

    def permit(self, text, *scopes):
        import hashlib
        item=self.items[0]
        item["independent_license"]=dict(checked=True,issuer="隔离样例",reference="隔离记录 #456",
            original_id=self.rows[0]["original_id"],sha256=item["sha256"],scopes=list(scopes),
            excerpt=text,proof_sha256=hashlib.sha256(text.encode()).hexdigest())
        self.write()

    def test_permission_terms_all_sources(self):
        for layer,record in (("item",self.items[0]),("credit",self.items[0]["credit"]),("shot",self.rows[0])):
            for field in ("license","license_evidence","rights","restrictions"):
                before=record.get(field)
                for phrase in ("商业视频使用权未授予","授权用于一般视频，不包括商业短视频",
                               "允许用于视频，条件另见附件","允许用作封面","仅授权用于视频封面","仅允许裁切"):
                    with self.subTest(layer=layer,field=field,text=phrase):
                        record[field]=phrase
                        self.write()
                        with self.assertRaisesRegex(ValueError,"许可冲突"):
                            a.build()
                for phrase in ("允许用于一般视频","明确允许用于商业短视频","允许用于视频及封面"):
                    with self.subTest(layer=layer,field=field,text=phrase):
                        record[field]=phrase
                        self.write()
                        self.assertEqual(a.build()["shots"][0]["photo_id"],"0")
                if before is None:
                    del record[field]
                else:
                    record[field]=before
        self.items[0]["license"]="允许用于一般视频，不包括商业短视频"
        self.permit("允许用于商业短视频","video")
        with self.assertRaisesRegex(ValueError,"人工核实"):
            a.build()

    def test_standard_licenses(self):
        item=self.items[0]
        for label in ("Public Domain","公有领域","CC0 1.0","PD"):
            item["license"]=label
            self.write()
            plan=a.build()
            a.rights(plan["shots"][0],item,cover=True)
        self.rows[0].update(credit_mode="description",modification="裁切、缓推")
        item["credit"]["attribution"]="样例作者 · https://creativecommons.org/licenses/by/4.0/"
        for label in ("CC BY 4.0","CC BY-SA 3.0"):
            item["license"]=label
            self.write()
            plan=a.build()
            a.rights(plan["shots"][0],item,cover=True)
        del self.rows[0]["modification"]
        self.write()
        with self.assertRaisesRegex(ValueError,"修改"):
            a.build()

    def test_permit_requires_explicit_support(self):
        self.items[0]["restrictions"]="禁止用于商业视频"
        for text in ("仅授权用于封面","允许用作封面","允许用于视频封面","隔离回归中的合成证据文本",
                     "允许用作视频","允许用于商业或短视频",
                     "允许用于视频，但需另行支付","允许视频，禁止视频","仅授权用于封面，允许视频"):
            self.permit(text,"video")
            with self.subTest(text=text),self.assertRaisesRegex(ValueError,"许可冲突"):
                a.build()
        for scope in ("cover","adapt","crop","other"):
            self.permit("允许商业视频","video",scope)
            with self.subTest(scope=scope),self.assertRaisesRegex(ValueError,"许可冲突"):
                a.build()
        self.permit("仅授权用于视频","video")
        with self.assertRaisesRegex(ValueError,"许可冲突"):
            a.build()
        self.permit("仅授权用于商业视频","video")
        self.assertEqual(a.build()["shots"][0]["photo_id"],"0")
        self.items[0]["restrictions"]="禁止裁切，禁止改编"
        self.permit("允许用于视频","video","crop","adapt")
        with self.assertRaisesRegex(ValueError,"许可冲突"):
            a.build()
        self.permit("允许用于视频，允许裁切和改编","video","crop","adapt")
        self.assertEqual(a.build()["shots"][0]["photo_id"],"0")

    def test_cover_permit_scope(self):
        self.items[0]["restrictions"]="允许用于视频，禁止用于封面"
        for text in ("仅授权用于视频","允许用作视频","封面授权另议"):
            self.permit(text,"cover")
            plan=a.build()
            with self.subTest(text=text),self.assertRaisesRegex(ValueError,"cover"):
                pub.publish(plan,"cover")
            self.assertFalse((r.output(plan)/"cover").exists())
        self.permit("仅授权用于封面","cover")
        plan=a.build()
        pub.publish(plan,"cover")
        self.assertTrue((r.output(plan)/"cover/cover.png").is_file())

    def test_dual_permit_cover(self):
        self.items[0]["restrictions"]="禁止用于商业视频及封面"
        self.permit("明确允许用于商业短视频及封面","video","cover")
        plan=a.build()
        pub.publish(plan,"cover")
        self.assertTrue((r.output(plan)/"cover/phone-240.png").is_file())

    def test_permission_before_transfer(self):
        cfg=dict(slug=Path.cwd().name,archival_version="v1")
        save("scenic.json",cfg)
        batch=["archival.json","assets/manifest.json",self.rows[1]["path"],self.rows[0]["path"]]
        def refuse():
            with self.assertRaisesRegex(ValueError,"许可冲突"):
                remote.main(SimpleNamespace(action="push",items=batch))
        with patch.object(remote,"env",lambda names:{n:"/offline" for n in names}),patch.object(remote,"subprocess") as ssh:
            for record in (self.items[0],self.items[0]["credit"],self.rows[0]):
                for phrase in ("商业视频使用权未授予","授权用于一般视频，不包括商业短视频"):
                    record["license_evidence"]=phrase
                    self.write()
                    refuse()
                record["license_evidence"]="馆藏记录 #123"
            self.items[0]["restrictions"]="禁止用于商业视频"
            for text in ("仅授权用于封面","允许用作封面"):
                self.permit(text,"video")
                refuse()
            ssh.run.assert_not_called()
            ssh.Popen.assert_not_called()
        self.permit("允许用于商业短视频","video")
        with patch.object(a,"approval",return_value={}), remote.push_inputs(batch,cfg) as streams:
            self.assertEqual(streams[batch[-1]][0].read(),Path(batch[-1]).read_bytes())

    def test_commercial_short_video_across_sources(self):
        for layer,record in (("item",self.items[0]),("credit",self.items[0]["credit"]),("shot",self.rows[0])):
            for field in ("license","license_evidence","rights","restrictions"):
                before=record.get(field)
                record[field]="禁止用于商业短视频"
                for proof in ("仅授权用于一般视频","仅授权用于商业视频","仅授权用于短视频"):
                    self.permit(proof,"video")
                    with self.subTest(layer=layer,field=field,proof=proof),self.assertRaisesRegex(ValueError,"许可冲突"):
                        a.build()
                self.permit("明确允许用于商业短视频","video")
                self.assertEqual(a.build()["shots"][0]["photo_id"],"0")
                if before is None:
                    del record[field]
                else:
                    record[field]=before

    def test_permit_qualifiers_stay_with_target(self):
        item=self.items[0]
        item["restrictions"]="禁止用于商业短视频，允许用于商业封面"
        for text in ("允许用于短视频，允许用于商业封面","允许用于商业视频及短视频封面",
                     "允许用于一般视频，允许用于商业短视频封面","允许用于商业视频，允许用于短视频",
                     "允许用于商业或短视频","允许商业裁切，允许用于短视频"):
            self.permit(text,"video")
            with self.subTest(text=text),self.assertRaisesRegex(ValueError,"许可冲突"):
                a.build()
        self.permit("允许用于短视频和商业封面","video","cover")
        with self.assertRaisesRegex(ValueError,"许可冲突"):
            a.build()
        item["restrictions"]="禁止用于短视频，禁止用于商业封面"
        self.permit("允许用于短视频和封面","video","cover")
        plan=a.build()
        with self.assertRaisesRegex(ValueError,"cover"):
            pub.publish(plan,"cover")
        self.permit("允许用于短视频，允许用于商业封面","video","cover")
        plan=a.build()
        a.rights(plan["shots"][0],item,cover=True)

    def test_permit_qualifiers_accumulate_by_operation(self):
        item=self.items[0]
        item["restrictions"]="禁止用于商业视频"
        item["credit"]["rights"]="禁止用于短片"
        for text in ("允许用于商业视频","仅授权用于短片","允许用于商业视频及短片"):
            self.permit(text,"video")
            with self.subTest(text=text),self.assertRaisesRegex(ValueError,"许可冲突"):
                a.build()
        self.permit("允许用于商业短片","video")
        self.assertEqual(a.build()["shots"][0]["photo_id"],"0")
        del item["credit"]["rights"]
        item["restrictions"]="禁止用于视频，禁止用于商业封面"
        self.permit("仅授权用于一般视频","video")
        self.assertEqual(a.build()["shots"][0]["photo_id"],"0")

    def test_commercial_short_video_before_push(self):
        cfg=dict(slug=Path.cwd().name,archival_version="v1")
        save("scenic.json",cfg)
        batch=["scenic.json","archival.json","assets/manifest.json",self.rows[0]["path"]]
        self.items[0]["restrictions"]="禁止用于商业短视频"
        with patch.object(remote,"env",lambda names:{n:"/offline" for n in names}),patch.object(remote,"subprocess") as ssh:
            for text in ("仅授权用于一般视频","仅授权用于商业视频","允许用于短视频和商业封面"):
                self.permit(text,"video")
                with self.subTest(text=text),self.assertRaisesRegex(ValueError,"许可冲突"):
                    remote.main(SimpleNamespace(action="push",items=batch))
            ssh.run.assert_not_called()
            ssh.Popen.assert_not_called()
        self.permit("明确允许用于商业短视频","video")
        with patch.object(a,"approval",return_value={}), remote.push_inputs(batch,cfg) as streams:
            self.assertEqual(streams[batch[-1]][0].read(),Path(batch[-1]).read_bytes())

    def test_mixed_original_refs(self):
        for row in self.items[:2]:
            row["source_ref"]="共同馆藏 DOI"
        self.write()
        self.assertEqual(len(a.build()["shots"]),10)
        self.items[0]["source_ref"]="archive/negative-17.jpg"
        self.items[1]["source_ref"]=" ARCHIVE/negative-17.jpg "
        for marked in ((0,),(1,),(0,1)):
            for i in (0,1):
                self.items[i].pop("source_ref_kind",None)
                if i in marked:
                    self.items[i]["source_ref_kind"]="original"
            for reverse in (False,True):
                if reverse:
                    self.rows.reverse()
                self.write()
                with self.subTest(marked=marked,reverse=reverse),self.assertRaisesRegex(ValueError,"source_ref"):
                    a.build()
                if reverse:
                    self.rows.reverse()
        alternate=self.rows.pop(1)
        self.write(alternates=[alternate])
        with self.assertRaisesRegex(ValueError,"source_ref"):
            a.build()

    def test_archival_batch_boundary(self):
        raw=Path("assets/raw.mp4")
        raw.write_bytes(b"\0\0\0\x18ftypisom"+bytes(32))
        cfg=dict(slug=Path.cwd().name,archival_version="v1",videos=[dict(source=str(raw),
                 source_sha256=digest(raw),license_checked=True,privacy_checked=True,credit={"source":"测试视频"})])
        save("scenic.json",cfg)
        img1,img2=(s["path"] for s in self.rows[:2])
        def push(*names):
            remote.main(SimpleNamespace(action="push",items=list(names)))
        def settings(names):
            return {n:"offline" if n=="REMOTE_COMPUTE_SSH" else "/offline" for n in names}
        with patch.object(remote,"env",settings),patch.object(remote,"subprocess") as ssh:
            for batch in ([str(raw)],[img1,str(raw)],[str(raw),img1]):
                with self.assertRaisesRegex(ValueError,"短片"):
                    push(*batch)
            for field,val in (("test_only",True),("license_checked",False),("sha256","0"*64),
                              ("restrictions","禁止用于商业视频"),("photo_id","错用原件")):
                with self.subTest(field=field),self.assertRaises(ValueError):
                    ledger=[self.items[0],dict(self.items[1],**{field:val})]
                    save("assets/manifest.json",{"assets":ledger})
                    push("scenic.json","archival.json","assets/manifest.json",img1,img2)
            self.write()
            for rows in ([self.rows[0]],self.rows[:2]+[self.rows[1]],
                         [self.rows[0],dict(self.rows[1],video_ok=False)],
                         [self.rows[0],dict(self.rows[1],sha256="0"*64)]):
                save("archival.json",dict(shots=rows))
                with self.assertRaises(ValueError):
                    push(img1,img2)
            self.write()
            save("assets/manifest.json",dict(assets=self.items[:1]))
            with self.assertRaisesRegex(ValueError,"未登记"):
                push(img1,img2)
            self.write()
            original=Path(img2).read_bytes()
            Image.new("RGB",(50,50),"red").save(img2)
            with self.assertRaisesRegex(ValueError,"摘要"):
                push(img1,img2)
            ssh.run.assert_not_called()
            ssh.Popen.assert_not_called()
        with self.assertRaisesRegex(ValueError,"摘要"):
            with remote.push_inputs([img1],cfg):
                self.fail("未推送但入选的第二张已换图")
        Path(img2).write_bytes(original)
        with patch.object(a,"approval",return_value={}), remote.push_inputs(["scenic.json","archival.json","assets/manifest.json",img1],cfg) as streams:
            self.assertEqual({k for k in streams if not k.startswith("runtime/")},
                             {"scenic.json","archival.json","assets/manifest.json",img1})
            self.assertEqual(streams[img1][0].read(),Path(img1).read_bytes())
