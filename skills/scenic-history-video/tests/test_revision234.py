"""仅使用合成地图、隔离 CLI 与本地文件系统。"""
from pathlib import Path
import copy
import os
import unittest
from unittest.mock import patch
from PIL import Image
import test_revision233 as old
from inputs233 import field
from engine import common,director,maps,osm,proof,flow_video as client


class Markers(unittest.TestCase):
    def setUp(self):
        x=old.Cartography()
        self.addCleanup(x.doCleanups)
        x.setUp()
        file="assets/map.png"
        Image.new("RGB",(80,60),"ivory").save(file)
        item=field(file,"historical_map",year=1750,version="v1",size=[80,60],source_ref="north")
        common.save("assets/manifest.json",dict(assets=[item]))
        self.path="assets/history_bounds.json"
        self.spec=dict(file=file,pixels={"门":[13,14],"桥":[15,17]},crop=[10,10,50,40],route=["门","桥"])
        self.cfg=dict(director=True,beijing_covered=True,maps=dict(history=self.spec))
        sheet=dict(file=file,reference="north",version="v1",size=[80,60],sha256=item["sha256"],point=[13,14],
                   uncertainty=0,locator="北半原幅城门像素")
        scope=dict(sheet=sheet,catalog="north",covered=True,region="北京",basis="原幅读点",source=item["sha256"])
        h=dict(map_scope=scope,map_year=1750,map_version="v1",map_sha256=item["sha256"],coverage="北幅",
               period="清",costume="无人",objects="古图",structure="城防",direction="北",evidence="馆藏图录",facts=["F-01"])
        self.shot=dict(id="M",kind="map",map="history",caption="1750乾隆京城全图",start=0,history=h)
        cue=dict(id="M",type="定位",text="城门",start=0,word=0,facts=h["facts"],history=h)
        self.tts=dict(direction=[cue],segments=[dict(text="城门")])
        self.build()

    def build(self):
        common.save("scenic.json",self.cfg)
        maps.historical(self.spec)
        self.meta=common.read(self.path)

    def check(self,meta,cache=False):
        common.save(self.path,meta)
        shot=self.shot|dict(bounds_sha256=common.digest(self.path))
        if cache:
            common.save("chunk.json",dict(shots=[shot]))
            tools=dict(engine="2.3.4",sources={k+".py":"value" for k in ("v23plan","v23render","v23master","proof","release")})
            proof.current(dict(directed=True,tools=tools,chunks=[dict(spec="chunk.json")]))
        else:
            director.bind(self.cfg,self.tts,[shot])

    def test_crop_and_refreeze(self):
        self.assertEqual(self.meta["pins"],{"门":[3,4],"桥":[5,7]})
        self.assertEqual(self.meta["route"],[[3,4],[5,7]])
        for cache in (False,True):
            self.check(self.meta,cache)
            for change in [dict(route=[[5,7],[3,4]]),dict(route=[]),dict(route=[[3,4],[5,7],[3,4]]),
                           dict(pins={"闸":[3,4],"桥":[5,7]}),dict(pins={"门":[3,4]}),
                           dict(pins={"门":[30,20],"桥":[5,7]},route=[[5,7],[30,20]])]:
                with self.subTest(cache=cache,change=change),self.assertRaisesRegex(ValueError,"图钉或路线"):
                    self.check(self.meta|change,cache)
            for bad in ([40,4],[-1,4],[3,30],[float("nan"),4],[3,float("inf")],[3,4,5],[True,4],[30,20]):
                data=copy.deepcopy(self.meta)
                data["pins"]["门"]=bad
                data["route"][0]=bad
                with self.subTest(cache=cache,bad=bad),self.assertRaises(ValueError):
                    self.check(data,cache)

    def test_affine_and_crop(self):
        def point(x,y):
            ll=[x*.0001,y*.0001]
            a,b=osm.lonlat_to_3857(*ll)
            return dict(lonlat=ll,pixel=[20+a,20+b])
        self.spec.update(controls=[point(0,0),point(1,0),point(0,1)],holdout=[point(1,1)],
                         locations={"殿":[.0001,.0001]},route=["门","殿","桥"])
        self.build()
        pos=self.meta["pins"]["殿"]
        self.assertAlmostEqual(pos[0],21.131949,places=5)
        self.assertAlmostEqual(pos[1],21.131949,places=5)
        self.assertEqual(self.meta["route"],[[3,4],pos,[5,7]])
        for cache in (False,True):
            self.check(self.meta,cache)
            for mode in ("matrix","pins","route","holdout"):
                data=copy.deepcopy(self.meta)
                if mode=="matrix":data["matrix"][2][0]+=1
                if mode=="pins":data["pins"]["殿"][0]+=.01
                if mode=="route":data["route"].reverse()
                if mode=="holdout":data["holdout"]=[]
                with self.subTest(cache=cache,mode=mode),self.assertRaises(ValueError):
                    self.check(data,cache)

    def test_invalid_config_names_and_coordinates(self):
        for change in (dict(route=["门","塔"]),dict(route="门桥"),dict(locations={"门":[0,0]}),
                       dict(pixels={"门":[9,14]}),dict(pixels={"门":[float("nan"),14]}),dict(pixels={"":[13,14]})):
            with self.assertRaises(ValueError):
                maps.historical(self.spec|change)
        self.shot["stops"]=[dict(id="桥"),dict(id="门")]
        with self.assertRaises(ValueError):
            self.check(self.meta)
        self.shot["stops"]=[]
        self.shot["labels"]=[dict(id="寺")]
        with self.assertRaises(ValueError):
            self.check(self.meta)


class Delivery(unittest.TestCase):
    def setUp(self):
        self.case=old.Contract()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.out=Path("assets/flow/V.mp4")
        self.raw=Path("raw.mp4").read_bytes()
        self.run_job=self.case.run_job

    def status(self,state):
        self.assertEqual(self.case.state(),state)
        self.assertEqual(Path("cli.txt").read_text().count('"i2v"'),1)
        self.assertFalse(list(self.out.parent.glob(".V-*.mp4")))

    def recovered(self):
        doc=self.run_job("recover")
        self.assertEqual(doc["media_id"],self.case.x.reply["media_id"])
        self.assertEqual(doc["sha256"],common.digest("raw.mp4"))
        self.assertEqual(self.out.read_bytes(),self.raw)
        self.assertEqual(self.run_job("reuse"),doc)
        self.status("done")

    def test_64_bytes_and_repeated_failure(self):
        def fail(file,raw):
            self.assertEqual(Path(file.name).parent,self.out.parent.resolve())
            self.assertNotEqual(Path(file.name).name,self.out.name)
            file.write(raw[:64])
            file.flush()
            self.assertEqual(Path(file.name).stat().st_size,64)
            raise OSError("写入中断")
        with patch.object(client,"write_stage",fail):
            for action in ("video","recover"):
                with self.assertRaisesRegex(OSError,"写入中断"):
                    self.run_job(action)
                self.assertFalse(self.out.exists())
                self.status("received")
                with self.assertRaises(ValueError):
                    self.run_job("video")
        self.recovered()

    def test_short_or_different_write(self):
        for action,raw in (("video",self.raw[:64]),("recover",bytes(len(self.raw)))):
            def corrupt(f,_):
                f.write(raw)
                f.flush()
            with patch.object(client,"write_stage",corrupt),self.assertRaisesRegex(ValueError,"暂存媒体"):
                self.run_job(action)
            self.assertFalse(self.out.exists())
            self.status("received")
        self.recovered()

    def test_before_link_and_missing_node(self):
        with patch.object(os,"link",side_effect=OSError("交付前中断")),self.assertRaisesRegex(OSError,"交付前"):
            self.run_job()
        self.assertFalse(self.out.exists())
        self.status("received")
        nodefile=next(Path("flow-accounts").glob("*/*.mp4"))
        nodefile.rename("kept.mp4")
        with self.assertRaises(ValueError):
            self.run_job("recover")
        self.assertFalse(self.out.exists())
        self.status("received")
        Path("kept.mp4").rename(nodefile)
        self.recovered()

    def test_after_link_before_commit(self):
        deliver=client.deliver
        def interrupt(*a):
            deliver(*a)
            raise OSError("记账前中断")
        with patch.object(client,"deliver",interrupt),self.assertRaisesRegex(OSError,"记账前"):
            self.run_job()
        self.status("received")
        self.assertEqual(self.out.read_bytes(),self.raw)
        ino=self.out.stat().st_ino
        self.recovered()
        self.assertEqual(ino,self.out.stat().st_ino)

    def test_same_name_races(self):
        link=os.link
        def compete(src,dst,**kwargs):
            self.out.write_bytes(b"other")
            return link(src,dst,**kwargs)
        with patch.object(os,"link",compete),self.assertRaisesRegex(ValueError,"冲突"):
            self.run_job()
        self.status("received")
        self.assertEqual(self.out.read_bytes(),b"other")
        self.out.rename("conflict.mp4")
        def same(src,dst,**kwargs):
            self.out.write_bytes(self.raw)
            self.ino=self.out.stat().st_ino
            return link(src,dst,**kwargs)
        with patch.object(os,"link",same):
            self.recovered()
        self.assertEqual(self.out.stat().st_ino,self.ino)
        self.assertEqual(Path("conflict.mp4").read_bytes(),b"other")

    def test_unattributed_old_prefix(self):
        with patch.object(client,"deliver",side_effect=OSError),self.assertRaises(OSError):
            self.run_job()
        self.out.write_bytes(self.raw[:64])
        with self.assertRaisesRegex(ValueError,"前 64 字节一致"):
            self.run_job("recover")
        self.status("received")
        self.assertEqual(self.out.read_bytes(),self.raw[:64])
        self.out.rename("old-fragment.mp4")
        self.recovered()
        self.assertEqual(Path("old-fragment.mp4").read_bytes(),self.raw[:64])

    def test_replaced_before_commit(self):
        deliver=client.deliver
        def replace(*args):
            deliver(*args)
            self.out.write_bytes(b"foreign")
        with patch.object(client,"deliver",replace),self.assertRaisesRegex(ValueError,"交付后文件变更"):
            self.run_job()
        self.status("received")
        self.assertEqual(self.out.read_bytes(),b"foreign")
        self.out.rename("foreign.mp4")
        self.recovered()

    def test_wrong_duration_not_published(self):
        with self.assertRaisesRegex(ValueError,"时长"):
            client.deliver(Path("wrong.mp4"),self.raw,common.digest("raw.mp4"),"frame.png",6)
        self.assertFalse(Path("wrong.mp4").exists())
        self.case.net.assert_not_called()
