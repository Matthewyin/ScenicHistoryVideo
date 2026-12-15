"""离线验证成片照片整理与微信草稿，不使用真实凭据或网络。"""

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import wechat_photos as wx


class DraftTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "projects" / "example"
        (self.root / "assets").mkdir(parents=True)
        self.copy = self.root / "发布稿.md"
        self.copy.write_text("小红书原文\n")
        self.master = self.root / "示例-成片-v1.mp4"
        self.master.write_bytes(b"fixture")
        self.entries = []
        for i in range(3):
            path = f"assets/{i}.jpg"
            data = b"\xff\xd8\xff" + bytes([i]) + b"\xff\xd9"
            (self.root / path).write_bytes(data)
            self.entries.append({"category": "historical_photo", "path": path,
                                 "photo_id": f"P{i}", "sha256": wx.digest(data),
                                 "credit": {"name": f"老照{i}", "source": f"档案馆 #{i}",
                                            "time": "约 1910 年", "author": "作者不详",
                                            "redistribution_ok": True}})
        self.spec = {"title": "城门老照片", "master": self.master.name, "appearances": [
            {"frame": f, "path": self.entries[i]["path"]} for i, f in [(0, 90), (1, 5), (0, 25)]]}
        self.manifest = {"version": "v1", "total_frames": 120, "old_photos": self.spec,
                         "deliverables": [{"path": self.master.name, "state": "PASS",
                                           "sha256": wx.digest(self.master.read_bytes())}]}
        self.save()
        env = patch.dict(os.environ, {"WECHAT_APP_ID": "mock-app", "WECHAT_APP_SECRET": "mock-secret"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        conn = patch.object(wx.http.client, "HTTPSConnection")
        self.http = conn.start().return_value
        self.addCleanup(conn.stop)
        self.http.getresponse.return_value.status = 200
        self.http.getresponse.return_value.read.side_effect = self.reply
        self.calls = []
        self.images = []
        self.failure = None

    def save(self):
        (self.root / "assets/manifest.json").write_bytes(wx.encode({"assets": self.entries}))
        (self.root / "render-manifest.json").write_bytes(wx.encode(self.manifest))

    def reply(self):
        method, url, body, headers = self.http.request.call_args.args
        self.assertEqual(method, "POST")
        path = urlsplit(url).path
        self.calls.append(path)
        if path == "/cgi-bin/stable_token":
            self.assertEqual(json.loads(body)["secret"], "mock-secret")
            return wx.encode({"access_token": "mock-token"})
        self.assertIn("access_token=mock-token", url)
        if path == "/cgi-bin/material/add_material":
            self.assertIn("type=image", url)
            self.assertIn(b'name="media"', body)
            self.images.append(body)
            return wx.encode({"media_id": str(len(self.images))})
        if path == "/cgi-bin/draft/add":
            self.article, = json.loads(body)["articles"]
            if self.failure == "timeout":
                raise TimeoutError("mock-token")
            if self.failure == "denied":
                return wx.encode({"errcode": 48001, "errmsg": "mock-token"})
            return wx.encode({"media_id": "draft-1"})
        self.assertEqual(path, "/cgi-bin/draft/get")
        self.assertEqual(json.loads(body), {"media_id": "draft-1"})
        if self.failure == "mismatch":
            self.article["image_info"]["image_list"].reverse()
        return wx.encode({"news_item": [self.article]})

    def test_order_and_repeat(self):
        wx.run(self.root, False)
        self.http.request.assert_not_called()
        text = self.copy.read_text()
        self.assertIn("01｜老照1｜约 1910 年\n02｜老照0｜约 1910 年\n```", text)
        self.assertNotIn("老照2", text)
        self.copy.write_text(text + "视频号原文\n")
        wx.run(self.root, True)
        wx.run(self.root, True)
        self.assertEqual(self.copy.read_text(), text + "视频号原文\n")
        self.assertEqual(self.calls.count("/cgi-bin/draft/add"), 1)
        self.assertEqual(self.calls.count("/cgi-bin/draft/get"), 2)
        self.assertEqual(len(self.images), 2)
        self.assertIn((self.root / "assets/1.jpg").read_bytes(), self.images[0])
        self.assertEqual(self.article["article_type"], "newspic")
        self.assertEqual(self.article["title"], self.spec["title"])
        self.assertIn(self.article["content"], text)
        self.assertEqual(self.article["image_info"]["image_list"],
                         [{"image_media_id": "1"}, {"image_media_id": "2"}])
        for path in self.root.rglob("*"):
            if path.is_file():
                self.assertNotIn(b"mock-", path.read_bytes())

    def test_preflight(self):
        for key, value in [("category", "modern_photo"), ("sha256", "changed"), ("credit", {})]:
            before = self.entries[0][key]
            self.entries[0][key] = value
            self.save()
            with self.assertRaises(ValueError):
                wx.run(self.root, True)
            self.entries[0][key] = before
        self.entries[0]["credit"]["redistribution_ok"] = False
        self.save()
        with self.assertRaises(ValueError):
            wx.run(self.root, True)
        self.entries[0]["credit"]["redistribution_ok"] = True
        self.save()
        self.master.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            wx.run(self.root, True)
        self.http.request.assert_not_called()

    def test_same_frame_and_variant(self):
        self.spec["appearances"] = [{"frame": 0, "path": self.entries[i]["path"]} for i in (1, 0, 2)]
        self.entries[2]["photo_id"] = self.entries[1]["photo_id"]
        self.save()
        wx.run(self.root, False)
        text = self.copy.read_text()
        self.assertIn("01｜老照1", text)
        self.assertIn("02｜老照0", text)
        self.assertNotIn("老照2", text)
        self.http.request.assert_not_called()

    def test_caption_only(self):
        self.spec["supplements"] = ["assets/2.jpg"]
        self.entries[2]["credit"]["attribution"] = "公开署名"
        self.save()
        with self.assertRaisesRegex(ValueError, "需要公开署名"):
            wx.run(self.root, True)
        self.http.request.assert_not_called()
        self.assertIn("03｜老照2｜约 1910 年\n```", self.copy.read_text())

    def test_empty(self):
        self.spec["appearances"] = []
        self.save()
        wx.run(self.root, True)
        self.http.request.assert_not_called()

    def test_ambiguous_write(self):
        self.failure = "timeout"
        with self.assertRaisesRegex(ValueError, "结果不明"):
            wx.run(self.root, True)
        with self.assertRaisesRegex(ValueError, "待核对"):
            wx.run(self.root, True)
        self.assertEqual(self.calls.count("/cgi-bin/draft/add"), 1)

    def test_rejection_and_readback(self):
        self.failure = "denied"
        with self.assertRaisesRegex(wx.Rejected, "48001"):
            wx.run(self.root, True)
        self.failure = "mismatch"
        with self.assertRaisesRegex(ValueError, "回读不一致"):
            wx.run(self.root, True)
        self.assertEqual(len(self.images), 2)

    def test_groups_and_env(self):
        groups = wx.batches("老照片", [{"caption": str(i)} for i in range(1, 22)])
        self.assertEqual([len(group) for _, _, group in groups], [20, 1])
        self.assertEqual(groups[1][:2], ("老照片（2/2）", "21"))
        env = self.root.parent.parent / ".env"
        env.write_text("WECHAT_APP_ID=demo\nexport WECHAT_APP_SECRET='key' # test\n")
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(wx.credentials(env), ["demo", "key"])
            os.environ["WECHAT_APP_ID"] = "other"
            with self.assertRaises(ValueError):
                wx.credentials(env)


if __name__ == "__main__":
    unittest.main()
