"""本地合成媒体校验 Flow 原生 MP4 清洗入库、可信原单双签、全帧同源 1080p 对齐与私密快照防 TOCTOU。"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from engine import assets,common,director,release


class FlowVideoAssets(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir,Path.cwd())
        self.root=Path(tmp.name).resolve()
        (self.root/"sample").mkdir()
        os.chdir(self.root/"sample")
        (Path("assets/flow")).mkdir(parents=True)
        common.save("scenic.json",dict(slug="sample"))
        self.history=dict(period="虚构时期",costume="素衣",objects="木架",
                          structure="样例门楼",direction="朝南仰拍",evidence="样例史料",facts=["F-07"])

    def make_clip(self,path,*,w=720,h=1280,fps=24,duration=2,tagged=True,variant="base"):
        # 逐帧跳变位置亮带（i%4 四档垂直位移），相邻任意两帧在 72x128 下均值差 ~115 >> 12
        count=int(fps*duration)
        frames=np.full((count,h,w,3),(16,24,32),dtype=np.uint8)
        band=h//4
        for i in range(count):
            if variant=="other":
                frames[i]=(239,71,111)
                continue
            slot=((i+1)%4) if variant=="shifted_one_frame" else (i%4)
            frames[i,slot*band:(slot+1)*band]=(244,241,222)
            if variant=="mid_frame_tampered" and i==11:
                # 首帧(0)、中帧(23)、尾帧(47)完全一致，仅篡改未采样的第 11 帧
                frames[i]=(230,57,70)
        meta=["-metadata","creation_time=2026-12-22T04:00:00Z","-metadata","comment=google-flow-native"] if tagged else ["-map_metadata","-1"]
        subprocess.run([common.FF,"-nostdin","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24",
                        "-s",f"{w}x{h}","-r",str(fps),"-i","-",*meta,"-c:v","libx264","-pix_fmt","yuv420p",str(path)],
                       input=frames.tobytes(),check=True)
        return Path(path)

    def upscale_from(self,src,dst,*,w=1080,h=1920,tagged=True):
        meta=["-metadata","creation_time=2026-12-22T04:05:00Z","-metadata","title=flow-1080p-upscale"] if tagged else ["-map_metadata","-1"]
        common.ff("-i",src,"-vf",f"scale={w}:{h}:flags=lanczos",*meta,"-c:v","libx264","-pix_fmt","yuv420p",dst)
        return Path(dst)

    def authorize_flow(self,src,shot="V001",job="V01",roles=("independent","user")):
        sha=common.digest(src)
        proj="bbbbbbbb-1111-2222-3333-444444444444"
        mid="cccccccc-1111-2222-3333-444444444444"
        fid="aaaaaaaa-1111-2222-3333-444444444444"
        doc=dict(
            slug="sample",version="0.121.0",purpose="production",state="done",
            account="a"*64,profile="b"*64,project=proj,shot=shot,
            model="omni-1.2",duration=2,order=mid,media_id=mid,
            frame_id=fid,frame="c"*64,frame_sha256="c"*64,
            before=50,after=32,spent=18,max_credits=18,
            sha256=sha,path=str(src),job="d"*64,history=common.key(self.history),
            catalog=dict(project_id=proj,media_id=mid),
            server=dict(quoted_credits=18,request=dict(mode="i2v",model="omni_1_2_flash",
                        aspect="portrait",duration=2,resolution="720p",count=1)),
        )
        common.save(f"reviews/release-{shot}.json",doc)
        scope="flow-use-"+job
        for role in roles:
            decision="PASS" if role=="independent" else "APPROVED"
            ref=f"auth-{job}-{role}"
            sig=common.key(["sample",scope,doc])
            md=Path(f"reviews/{scope}-{role}.md")
            md.parent.mkdir(exist_ok=True)
            md.write_text(f"{decision}\n{ref} {role} {decision} {scope} {sig}\n")
            common.save(md.with_suffix(".json"),dict(scope=scope,role=role,decision=decision,
                        reference=ref,signature=sig,sha256=common.digest(md)))
        return dict(job=job,shot=shot,sha256=sha,history=common.key(self.history),receipt=common.key(doc)),doc

    def base_item(self,src,dst):
        return dict(source=str(src),path=str(dst),source_sha256=common.digest(src),
                    credit=dict(source="Google Flow 0.121.0 同项目生成"),
                    privacy_checked=True,license_checked=True)

    def test_non_flow_with_nontechnical_tags_still_rejected(self):
        src=self.make_clip("assets/raw_cam.mp4",w=720,h=1280,tagged=True)
        item=self.base_item(src,"assets/clean_cam.mp4")
        with self.assertRaisesRegex(ValueError,"非技术标签"):
            assets.video(item)
        self.assertFalse(Path("assets/clean_cam.mp4").exists())

    def test_flow_native_720p_with_trusted_release_and_dual_signatures(self):
        src=self.make_clip("assets/flow/V01.mp4",w=720,h=1280,tagged=True)
        orig_bytes=src.read_bytes()
        with self.assertRaisesRegex(ValueError,"非技术标签"):
            assets.check_metadata(src)
        fid,_=self.authorize_flow(src)
        dst=Path("assets/clean_V01.mp4")
        item=dict(self.base_item(src,dst),flow_identity=fid)
        assets.video(item)
        self.assertEqual(src.read_bytes(),orig_bytes)
        assets.check_metadata(dst)
        entry=assets.registered(dst)
        self.assertEqual(entry["source_sha256"],fid["sha256"])
        self.assertEqual(entry["flow_identity"],fid)
        self.assertNotIn("upscale_source",entry)
        cue=dict(id="V001",text="大祀出城。",type="事件",start=0,word=0,facts=["F-07"],history=self.history)
        shot=dict(id="V001",kind="video",start=0,file=str(dst),caption="AI历史示意",history=self.history,flow_identity=fid)
        director.bind(dict(director=True),dict(direction=[cue],segments=[dict(text="大祀出城。")]),[shot])
        release.check_use(shot)

    def test_forged_flow_identity_missing_signatures_and_non_mp4_rejected(self):
        src=self.make_clip("assets/flow/V01.mp4",w=720,h=1280,tagged=True)
        # 1) 伪造 flow_identity 字典（无 reviews/release-*.json 与双签）-> 拒绝绕过元数据检查
        forged=dict(job="V01",shot="V999",sha256=common.digest(src),
                    history=common.key(self.history),receipt="e"*64)
        with self.assertRaises(ValueError):
            assets.video(dict(self.base_item(src,"assets/forged.mp4"),flow_identity=forged))

        # 2) 有 release-*.json 但缺 independent 或缺 user 任一签名 -> 拒绝
        fid_one_sig,_=self.authorize_flow(src,shot="V002",job="V02",roles=("user",))
        with self.assertRaises(ValueError):
            assets.video(dict(self.base_item(src,"assets/onesig.mp4"),flow_identity=fid_one_sig))

        # 3) 双签齐全但 release-*.json 被篡改 -> 拒绝
        fid_tampered,doc=self.authorize_flow(src,shot="V003",job="V03")
        common.save("reviews/release-V003.json",dict(doc,spent=0,after=50))
        with self.assertRaises(ValueError):
            assets.video(dict(self.base_item(src,"assets/tampered.mp4"),flow_identity=fid_tampered))

        # 4) 原片后缀非 .mp4（如 .mov）即便字节与双签齐全也严格拒绝
        mov_src=Path("assets/flow/V04.mov")
        shutil.copy2(src,mov_src)
        fid_mov,_=self.authorize_flow(mov_src,shot="V004",job="V04")
        with self.assertRaisesRegex(ValueError,"mp4"):
            assets.video(dict(self.base_item(mov_src,"assets/from_mov.mp4"),flow_identity=fid_mov))

    def test_flow_720p_with_matching_1080p_upscale_and_speed(self):
        src=self.make_clip("assets/flow/V01.mp4",w=720,h=1280,fps=24,duration=2,tagged=True)
        up=self.upscale_from(src,"assets/flow/V01_1080p.mp4",w=1080,h=1920,tagged=True)
        with self.assertRaisesRegex(ValueError,"非技术标签"):
            assets.check_metadata(up)
        fid,_=self.authorize_flow(src)
        dst=Path("assets/clean_V01_1080p.mp4")
        item=dict(self.base_item(src,dst),flow_identity=fid,speed=0.85,
                  upscale_source=str(up),upscale_sha256=common.digest(up))
        assets.video(item)
        assets.check_metadata(dst)
        info=json.loads(subprocess.check_output([common.PROBE,"-v","error","-show_streams","-of","json",dst]))
        videos=[s for s in info["streams"] if s["codec_type"]=="video"]
        self.assertEqual(len(videos),1)
        v=videos[0]
        self.assertEqual((v["width"],v["height"]),(1080,1920))
        self.assertEqual(v["avg_frame_rate"],"30/1")
        for k,expected in dict(color_range="tv",color_space="bt709",color_transfer="bt709",color_primaries="bt709").items():
            self.assertEqual(v.get(k),expected)
        self.assertAlmostEqual(int(v["nb_frames"]),2/0.85*30,delta=2)
        entry=assets.registered(dst)
        self.assertEqual(entry["source_sha256"],fid["sha256"])
        self.assertEqual(entry["upscale_source"],str(up))
        self.assertEqual(entry["upscale_sha256"],common.digest(up))
        self.assertEqual(common.read(dst.with_suffix(".json")),entry)

    def test_full_frame_alignment_and_strict_1080x1920_gates(self):
        src=self.make_clip("assets/flow/V01.mp4",w=720,h=1280,fps=24,duration=2,tagged=True,variant="base")
        valid_up=self.upscale_from(src,"assets/flow/V01_1080p.mp4",w=1080,h=1920,tagged=True)
        # 闭环 #1: 相同时长不同帧数 (30fps=60帧 vs 24fps=48帧)、时间轴偏移 1 帧、首中尾相同仅第 11 帧篡改、局部 VFR 中间帧时间戳偏移
        diff_fps_same_dur=self.make_clip("assets/flow/fps30.mp4",w=1080,h=1920,fps=30,duration=2,tagged=True,variant="base")
        shifted_1f=self.make_clip("assets/flow/shifted.mp4",w=1080,h=1920,fps=24,duration=2,tagged=True,variant="shifted_one_frame")
        mid_tampered=self.make_clip("assets/flow/mid_bad.mp4",w=1080,h=1920,fps=24,duration=2,tagged=True,variant="mid_frame_tampered")
        vfr_warped=Path("assets/flow/vfr_warped.mp4")
        common.ff("-i",valid_up,"-vf","settb=1/24000,setpts='N*1000+4*N*(47-N)'","-fps_mode","passthrough",
                  "-video_track_timescale","24000","-c:v","libx264","-pix_fmt","yuv420p",vfr_warped)
        # 证实 vfr_warped 的帧内容、帧顺序、总帧数(48)与总时长(2.0s)均与原单一致，仅中间帧时间戳局部偏移 (~92ms)
        self.assertEqual(assets.probe_mp4_video(vfr_warped)[:4],(1080,1920,2.0,48))
        self.assertLess(float(np.abs(assets.decode_rgb_frames(src,48)-assets.decode_rgb_frames(vfr_warped,48)).mean(axis=1).max()),12)
        other_up=self.make_clip("assets/flow/other.mp4",w=1080,h=1920,fps=24,duration=2,tagged=True,variant="other")
        longer_up=self.make_clip("assets/flow/longer.mp4",w=1080,h=1920,fps=24,duration=3,tagged=True,variant="base")
        # 闭环 #2: 同尺寸 720x1280、非目标竖屏尺寸 900x1600、低分辨率 540x960、横屏 1920x1080
        same_720p=self.upscale_from(src,"assets/flow/same720.mp4",w=720,h=1280,tagged=True)
        non_target_900p=self.upscale_from(src,"assets/flow/p900.mp4",w=900,h=1600,tagged=True)
        smaller_540p=self.upscale_from(src,"assets/flow/p540.mp4",w=540,h=960,tagged=True)
        landscape=self.make_clip("assets/flow/land.mp4",w=1920,h=1080,fps=24,duration=2,tagged=True,variant="base")
        clean_non_flow=self.make_clip("assets/clean_src.mp4",w=720,h=1280,fps=24,duration=2,tagged=False,variant="base")

        fid,_=self.authorize_flow(src)
        base=dict(self.base_item(src,"assets/out.mp4"),flow_identity=fid)
        with self.assertRaisesRegex(ValueError,"逐帧时间戳"):
            assets.video(dict(base,upscale_source=str(vfr_warped),upscale_sha256=common.digest(vfr_warped)))
        self.assertFalse(Path("assets/out.mp4").exists())
        bad_cases=[
            ("diff_frame_count_same_dur",dict(base,upscale_source=str(diff_fps_same_dur),upscale_sha256=common.digest(diff_fps_same_dur))),
            ("shifted_by_one_frame",dict(base,upscale_source=str(shifted_1f),upscale_sha256=common.digest(shifted_1f))),
            ("interior_frame_11_tampered",dict(base,upscale_source=str(mid_tampered),upscale_sha256=common.digest(mid_tampered))),
            ("other_content",dict(base,upscale_source=str(other_up),upscale_sha256=common.digest(other_up))),
            ("wrong_duration",dict(base,upscale_source=str(longer_up),upscale_sha256=common.digest(longer_up))),
            ("same_size_720x1280",dict(base,upscale_source=str(same_720p),upscale_sha256=common.digest(same_720p))),
            ("non_target_900x1600",dict(base,upscale_source=str(non_target_900p),upscale_sha256=common.digest(non_target_900p))),
            ("lower_res_540x960",dict(base,upscale_source=str(smaller_540p),upscale_sha256=common.digest(smaller_540p))),
            ("landscape_1920x1080",dict(base,upscale_source=str(landscape),upscale_sha256=common.digest(landscape))),
            ("missing_up_sha",dict(base,upscale_source=str(valid_up))),
            ("missing_up_src",dict(base,upscale_sha256=common.digest(valid_up))),
            ("wrong_up_sha",dict(base,upscale_source=str(valid_up),upscale_sha256="a"*64)),
            ("non_flow_upscale",dict(self.base_item(clean_non_flow,"assets/out.mp4"),
                                     upscale_source=str(valid_up),upscale_sha256=common.digest(valid_up))),
        ]
        for label,bad_item in bad_cases:
            with self.subTest(case=label):
                with self.assertRaises(ValueError):
                    assets.video(bad_item)
                self.assertFalse(Path("assets/out.mp4").exists())

    def test_private_snapshot_eliminates_toctou_during_probe_and_encode(self):
        src=self.make_clip("assets/flow/V01.mp4",w=720,h=1280,fps=24,duration=2,tagged=True,variant="base")
        up=self.upscale_from(src,"assets/flow/V01_1080p.mp4",w=1080,h=1920,tagged=True)
        poison=self.make_clip("assets/flow/poison.mp4",w=1080,h=1920,fps=24,duration=2,tagged=False,variant="other")
        fid,_=self.authorize_flow(src)

        # 先产出一份无并发篡改的基准输出帧
        ref_dst=Path("assets/ref_clean.mp4")
        ref_item=dict(self.base_item(src,ref_dst),flow_identity=fid,
                      upscale_source=str(up),upscale_sha256=common.digest(up))
        assets.video(ref_item)
        ref_frames=assets.decode_rgb_frames(ref_dst,60)

        # 在双快照落盘后、首次 ffprobe 探测前即并发将磁盘上的原 src 与 up 覆盖为异色 poison 视频
        real_probe=assets.probe_mp4_video
        dst=Path("assets/toctou_clean.mp4")
        item=dict(self.base_item(src,dst),flow_identity=fid,
                  upscale_source=str(up),upscale_sha256=common.digest(up))
        def tamper_before_probe(p):
            self.assertNotIn(Path(p).resolve(),(src.resolve(),up.resolve()))
            shutil.copy2(poison,src)
            shutil.copy2(poison,up)
            return real_probe(p)
        with patch.object(assets,"probe_mp4_video",side_effect=tamper_before_probe):
            assets.video(item)
        # 落盘产物逐帧像素 100% 来自已校验私密快照，零污染
        out_frames=assets.decode_rgb_frames(dst,60)
        self.assertTrue((out_frames==ref_frames).all())

    def test_destination_basename_src_or_up_no_collision(self):
        src=self.make_clip("assets/flow/V01.mp4",w=720,h=1280,fps=24,duration=2,tagged=True,variant="base")
        up=self.upscale_from(src,"assets/flow/V01_1080p.mp4",w=1080,h=1920,tagged=True)
        fid,_=self.authorize_flow(src)
        for name in ("assets/src.mp4","assets/up.mp4"):
            with self.subTest(dst=name):
                item=dict(self.base_item(src,name),flow_identity=fid,
                          upscale_source=str(up),upscale_sha256=common.digest(up))
                assets.video(item)
                assets.check_metadata(Path(name))
                self.assertEqual(assets.registered(Path(name))["upscale_source"],str(up))


if __name__=="__main__":
    unittest.main()
