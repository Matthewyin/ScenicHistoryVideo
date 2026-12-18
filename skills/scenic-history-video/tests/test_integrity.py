"""配音换版和推送流的离线故障注入。"""
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import tracemalloc
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from engine import common, remote, voice


class Isolated(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir,Path.cwd())
        os.chdir(tmp.name)


class Publish(Isolated):
    def test_every_replace(self):
        names=["segments/seg_01.wav","segments/seg_02.wav","narration.wav",
               "narration.mp3","narration.srt","manifest.json"]
        rows=[dict(audio=name) for name in names[:2]]
        original=os.replace
        for old in (False,True):
            for after in (False,True):
                for index,stop in enumerate(names):
                    with self.subTest(old=old,after=after,file=stop):
                        root=Path(f"case-{old}-{after}-{index}/tts")
                        stage=root/"stage"
                        (root/"segments").mkdir(parents=True)
                        for name in names:
                            if old:
                                common.save(root/name,dict(segments=rows,revision="old",name=name))
                            common.save(stage/name,dict(segments=rows,revision="new",name=name))
                        def hashes(folder):
                            return {n:common.digest(folder/n) for n in names if (folder/n).exists()}
                        before=hashes(root)
                        desired=hashes(stage)
                        def interrupt(src,dst):
                            if dst==root/stop and not after:
                                raise OSError("替换前中断")
                            original(src,dst)
                            if dst==root/stop:
                                raise KeyboardInterrupt()
                        with patch.object(os,"replace",interrupt),self.assertRaises(KeyboardInterrupt if after else OSError):
                            voice.publish(stage,root,rows)
                        self.assertEqual(hashes(root),before)
                        for name in names:
                            common.save(stage/name,dict(segments=rows,revision="new",name=name))
                        voice.publish(stage,root,rows)
                        self.assertEqual(hashes(root),desired)
                        print("整组恢复并重试","旧版" if old else "首批","替换后" if after else "替换前",stop)

    def test_failed_take_not_cached(self):
        common.save("scenic.json",dict(slug="offline"))
        common.save("tts/tts_script.json",dict(voice_ref={"voice":"offline"},segments=[
            dict(id="seg_01",tone="hook",paragraph=1,display_text="河岸")]))
        def synth(env,ref,transcript,text,path,temperature):
            with wave.open(str(path),"wb") as f:
                f.setparams((1,2,24000,0,"NONE",""))
                f.writeframes(bytes(96000))
        def asr(env,small,fields):
            if "text" not in fields:
                return json.dumps(dict(text="河岸"))
            return json.dumps(dict(items=[dict(text=c,start_time=i*.4,end_time=i*.4+.3)
                                         for i,c in enumerate("河岸")]))
        original=os.replace
        paths=[Path("tts")/name for name in ("segments/seg_01.wav","narration.wav","narration.mp3","narration.srt","manifest.json")]
        def current():
            return {p:common.digest(p) for p in paths+list(Path("tts").rglob("valid.json")) if p.exists()}
        args=SimpleNamespace(redo=None)
        with patch.object(voice,"fixture",return_value=True),patch.object(voice,"call_tts",side_effect=synth) as tts, \
             patch.object(voice,"process_segment_audio",lambda raw,dst,tempo:dst.write_bytes(raw.read_bytes())), \
             patch.object(voice,"call_asr",asr):
            for i,name in enumerate(["manifest.json","valid.json"]):
                before=current()
                def interrupt(src,dst):
                    original(src,dst)
                    if Path(dst)==Path("tts")/name or name=="valid.json" and Path(dst).name==name and "stage-" not in str(dst):
                        raise KeyboardInterrupt()
                with patch.object(os,"replace",interrupt),self.assertRaises(KeyboardInterrupt):
                    voice.main(SimpleNamespace(redo="seg_01"))
                self.assertEqual(current(),before)
                voice.main(SimpleNamespace(redo="seg_01") if i else args)
                voice.main(args)
                self.assertEqual(tts.call_count,2*(i+1))
                report=common.read("tts/manifest.json")["segments"][0]["check"]
                self.assertEqual(common.read(next(Path("tts").rglob("valid.json")))["check"],"tts/"+report)


class Push(Isolated):
    def setUp(self):
        super().setUp()
        self.root="offline-transfer"
        self.files={}
        for folder in ("assets","bgm","tts"):
            Path(folder).mkdir()
        photo=Path("assets/clean.png")
        Image.new("RGB",(40,40),"red").save(photo)
        rights=dict(license_checked=True,privacy_checked=True,credit=dict(source="隔离合成图"))
        common.save("assets/manifest.json",dict(assets=[dict(**common.record(photo),**rights)]))
        movie=Path("assets/movie.mp4")
        subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i",
                        "color=c=red:s=32x32:r=30:d=0.1","-c:v","libx264",movie],check=True)
        track=Path("bgm/song.wav")
        narration=Path("tts/narration.wav")
        for p in (track,narration):
            with wave.open(str(p),"wb") as w:
                w.setparams((1,2,24000,0,"NONE",""))
                w.writeframes(bytes(1200000))
        common.save("tts/manifest.json",dict(audio_wav=narration.name,srt="narration.srt",
                                           hashes={narration.name:common.digest(narration)}))
        common.save("scenic.json",dict(slug=self.root,
            videos=[dict(source=str(movie),source_sha256=common.digest(movie),**rights)],
            bgm=[dict(file=str(track),sha256=common.digest(track))]))
        # 隔离的合成单曲与对应解析样本，正式审批链只在此临时目录内执行。
        scope="music-0"
        signature=common.key([self.root,scope,common.config()["bgm"][0]])
        decision=Path("reviews/music-0-user.md")
        decision.parent.mkdir()
        decision.write_text(f"同意使用本曲。\nsample003 user APPROVED {scope} {signature}\n")
        common.save(decision.with_suffix(".json"),dict(scope=scope,role="user",decision="APPROVED",
                    reference="sample003",signature=signature,sha256=common.digest(decision)))
        self.targets=[photo,movie,track,narration,Path("scenic.json"),Path("assets/manifest.json"),
                      Path("tts/manifest.json"),decision,decision.with_suffix(".json")]
        for p in self.targets:
            self.files[str(p)]=p.read_bytes()

    def send(self,when=None,existing=None):
        original=remote.verify_transfer
        def swap(targets):
            for p in targets:
                with p.open("r+b") as f:
                    f.seek(4)
                    f.write(b"CHANGED"*16)
                    if p.suffix==".wav":
                        f.seek(1000000)
                        f.write(b"changed")
        def validate(files,cfg):
            if when=="冻结后":
                swap(self.targets)
            original(files,cfg)
            if when=="校验后":
                swap(self.targets)
        holder=MagicMock()
        holder.__enter__.return_value.stdout=io.BytesIO(b"READY\n")
        received={}
        def offline(cmd,**kw):
            line=cmd[-1]
            out=b""
            if "mkdir -p /offline/projects/" in line and when=="读前":
                swap(self.targets)
            for name,data in self.files.items():
                if f"if test -f {name};" in line and existing:
                    out=(hashlib.sha256(data).hexdigest() if existing=="same" else "0"*64).encode()+b"  -\n"
                if line.endswith(f' {name})') and kw.get("stdin") is not None:
                    stream=kw["stdin"]
                    prefix=stream.read(2)
                    if when=="流中":
                        swap([Path(name)])
                    received[name]=prefix+stream.read()
                    self.assertEqual(hashlib.sha256(received[name]).digest(),hashlib.sha256(data).digest(),name)
                    self.assertIn(hashlib.sha256(data).hexdigest(),line)
                    if when:
                        self.assertNotIn(common.digest(name),line)
            return SimpleNamespace(returncode=0,stdout=out)
        def settings(names):
            return dict(zip(names,["offline.invalid",*(["/offline"]*5),"",""]))
        with patch.object(remote,"approval",wraps=remote.approval) as gate,patch.object(remote,"env",settings), \
             patch.object(remote,"verify_transfer",validate),patch.object(remote,"subprocess",
                 SimpleNamespace(run=offline,Popen=lambda *a,**k:holder,PIPE=subprocess.PIPE)):
            remote.main(SimpleNamespace(action="push",items=list(self.files)))
            gate.assert_called_once()
            self.assertEqual(gate.call_args.args[1]["sha256"],hashlib.sha256(self.files["bgm/song.wav"]).hexdigest())
        return received

    def test_replacement(self):
        for when in ("冻结后","校验后","读前","流中"):
            with self.subTest(when=when):
                for name,data in self.files.items():
                    Path(name).write_bytes(data)
                self.assertEqual(self.send(when),self.files)
                print("拟发送流全部匹配",when,list(self.files))

    def test_reject_mismatches(self):
        for name in ("assets/clean.png","assets/movie.mp4","bgm/song.wav","tts/narration.wav","reviews/music-0-user.md"):
            with self.subTest(name=name):
                path=Path(name)
                path.write_bytes(self.files[name]+b"changed")
                with self.assertRaisesRegex(ValueError,"摘要|替换"):
                    self.send()
                path.write_bytes(self.files[name])

    def test_incremental(self):
        self.assertEqual(self.send(),self.files)
        self.assertEqual(self.send(existing="same"),{})
        with self.assertRaisesRegex(ValueError,"已存在不同版本"):
            self.send(existing="other")

    def test_snapshot_tampering(self):
        verify=remote.verify_transfer
        photo="assets/clean.png"
        def change(files,cfg):
            verify(files,cfg)
            path=files[photo]
            path.chmod(0o600)
            Image.new("RGB",(40,40),"blue").save(path)
        def settings(names):
            return dict(zip(names,["offline.invalid",*(["/offline"]*5),"",""]))
        with patch.object(remote,"env",settings),patch.object(remote,"verify_transfer",change), \
             patch.object(remote,"subprocess") as ssh,self.assertRaisesRegex(ValueError,"副本"):
            remote.main(SimpleNamespace(action="push",items=[photo]))
        ssh.run.assert_not_called()
        ssh.Popen.assert_not_called()

    def test_memory_and_identity(self):
        path=Path("tts/narration.wav")
        with wave.open(str(path),"wb") as w:
            w.setparams((1,2,24000,0,"NONE",""))
            block=bytes(256*1024)
            for _ in range(96):
                w.writeframesraw(block)
        approved=common.digest(path)
        common.save("tts/manifest.json",dict(audio_wav=path.name,srt="narration.srt",hashes={path.name:approved}))
        tracemalloc.start()
        try:
            with remote.push_inputs([str(path)],common.config()) as streams:
                stream,sha=streams[str(path)]
                self.assertEqual(os.fstat(stream.fileno()).st_nlink,0)
                self.assertFalse(stream.writable())
                self.assertEqual(sha,approved)
                path.write_bytes(b"changed")
                self.assertEqual(hashlib.file_digest(stream,"sha256").hexdigest(),approved)
            peak=tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        print("24 MiB 母带冻结和分块核验，Python 分配峰值",peak)
        self.assertLess(peak,8*1024*1024)
