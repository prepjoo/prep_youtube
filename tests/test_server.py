import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

os.environ["PREP_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import server as s  # noqa: E402

H = {"X-Prep": "1"}
ROW = {"row1": "가", "row2": "나", "row3": "다", "row4": "라", "reason": "이유", "extras": []}


def fake_ask(prompt, schema):
    if schema is s.S_SCRIPT:
        return {"paragraphs": [{"title": f"제목{i}", "time": "0:00", "text": "본문", "flag": ""} for i in (1, 2)]}
    if schema is s.S_PARAS:
        return {"items": [{"n": 2, "form": "CRIB", **ROW}, {"n": 1, "form": "PREP", **ROW}]}
    return {"form": "AWHA", **ROW}


class Test(unittest.TestCase):
    def setUp(self):
        s.app.config["LOCAL"] = True
        self.c = s.app.test_client()

    def test_urls(self):
        v = "abcdefghi_1"
        for u in (f"https://www.youtube.com/watch?v={v}&t=3", f"youtu.be/{v}?si=x", f"https://m.youtube.com/shorts/{v}", f"https://youtube.com/live/{v}"):
            self.assertEqual(s.video_id(u), v)
        for u in ("https://evil.com/watch?v=" + v, "https://youtube.com.evil.com/watch?v=" + v, "https://youtube.com/", "http://[", "가나다"):
            with self.assertRaises(s.UserError):
                s.video_id(u)

    def test_track_and_join(self):
        t = [NS(language_code="en", is_generated=False), NS(language_code="ko", is_generated=True)]
        self.assertEqual(s.pick_track(t).language_code, "ko")
        self.assertEqual(s.join_snippets([NS(text="가\n나", start=0), NS(text="다", start=5), NS(text="라", start=3700)]), "[0:00] 가 나 다\n[1:01:40] 라")

    def test_split_keeps_everything(self):
        raw = "\n".join(["x" * 9000] * 5 + ["y" * 60000, "끝"])
        parts = s.split_raw(raw)
        self.assertTrue(all(len(p) <= s.CHUNK for p in parts))
        self.assertEqual("".join(parts).replace("\n", ""), raw.replace("\n", ""))

    def test_flow_and_storage(self):
        with patch.object(s, "fetch_title", return_value="영상 제목"), patch.object(s, "ask", fake_ask):
            p = self.c.post("/api/prepare", json={"url": "https://youtu.be/abcdefghi_1", "script": "자막"}, headers=H).get_json()
            self.assertEqual((p["title"], p["raw"]), ("영상 제목", "자막"))
            script = self.c.post("/api/run/script", json={"raw": "자막", "part": 0}, headers=H).get_json()["result"]
            paras = self.c.post("/api/run/paragraphs", json={"script": script, "part": 0}, headers=H).get_json()["result"]
            self.assertEqual([x["form"] for x in paras], ["PREP", "CRIB"])
            self.assertEqual([(r["num"], r["name"]) for r in paras[1]["rows"]], [(3, "문제 상황"), (2, "손실"), (1, "아이디어"), (2, "이익")])
            summary = self.c.post("/api/run/summary", json={"script": script}, headers=H).get_json()["result"]
        item = {**p, "created": "2026-12-30 21:00", "script": script, "paragraphs": paras, "summary": summary}
        i = self.c.put("/api/items", json=item, headers=H).get_json()["id"]
        self.c.put("/api/items", json={**item, "id": i, "title": "새 제목"}, headers=H)
        got = self.c.get(f"/api/items/{i}").get_json()
        self.assertEqual((got["title"], got["summary"]), ("새 제목", summary))
        self.c.delete(f"/api/items/{i}", headers=H)
        self.assertEqual(self.c.get(f"/api/items/{i}").status_code, 400)

    def test_low_credit(self):
        import httpx
        r = httpx.Response(400, request=httpx.Request("POST", "https://x"))
        err = s.anthropic.BadRequestError("Your credit balance is too low", response=r, body=None)
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k"}), patch.object(s.anthropic, "Anthropic", side_effect=err):
            got = self.c.post("/api/run/script", json={"raw": "글", "part": 0}, headers=H)
        self.assertIn("충전", got.get_json()["error"])

    def test_bad_input(self):
        for path, data in (("script", {"raw": "글", "part": 5}), ("script", {"raw": "", "part": 0}), ("paragraphs", {"script": []}), ("summary", {"script": ["x"]}), ("script", {"part": -1})):
            self.assertEqual(self.c.post("/api/run/" + path, json=data, headers=H).status_code, 400, data)

    def test_web_is_locked(self):
        s.app.config["LOCAL"] = False
        env = {"ANTHROPIC_API_KEY": "k", "APP_PASSWORD": ""}
        with patch.dict(os.environ, env), patch.object(s, "ask", fake_ask), patch.object(s.time, "sleep"):
            c = s.app.test_client()
            run = lambda: c.post("/api/run/script", json={"raw": "글", "part": 0}, headers=H, base_url="https://x.vercel.app").status_code
            log = lambda pw: c.post("/api/login", json={"password": pw}, headers=H, base_url="https://x.vercel.app").status_code
            self.assertEqual(c.get("/", base_url="https://x.vercel.app").status_code, 200)
            self.assertEqual(c.get("/api/status").get_json()["missing"], ["APP_PASSWORD"])
            self.assertEqual((run(), log("")), (401, 400))
            os.environ["APP_PASSWORD"] = "긴비밀번호열두글자이상임"
            self.assertEqual((run(), log("틀림"), run()), (401, 400, 401))
            self.assertEqual((log("긴비밀번호열두글자이상임"), run()), (200, 200))
            self.assertEqual(c.get("/api/items", base_url="https://x.vercel.app").status_code, 404)
            os.environ["APP_PASSWORD"] = "바꾼비밀번호열두글자이상"
            self.assertEqual(run(), 401)

    def test_codes(self):
        codes = {k: "-".join(str(c["num"]) for c in v["parts"]) for k, v in s.FORMS.items()}
        self.assertEqual(codes, {"PREP": "1-2-3-1", "AWHA": "1-2-2-1", "CRIB": "3-2-1-2"})
        self.assertIn("row1 = 3 문제 상황", s.form_guide())

    def test_gap_and_extra(self):
        r = {**ROW, "row3": "[비어 있음: 사례가 필요하다]", "row4": " ", "extras": [{"after": 2, "label": "한계", "text": "글", "why": "까닭"}]}
        rows = s.rows_of("PREP", r)
        self.assertEqual([x.get("extra") or x["name"] for x in rows], ["주장", "근거", "한계", "증명", "다시 주장"])
        self.assertEqual([x.get("empty") for x in rows], [False, False, None, True, True])

    def test_blocked_message(self):
        with patch.object(s.yta.YouTubeTranscriptApi, "list", side_effect=s.yta.IpBlocked("abcdefghi_1")):
            r = self.c.post("/api/prepare", json={"url": "https://youtu.be/abcdefghi_1"}, headers=H)
        self.assertEqual(r.status_code, 400)
        self.assertIn("막았습니다", r.get_json()["error"])

    def test_outsiders_refused(self):
        self.assertEqual(self.c.post("/api/prepare", json={}).status_code, 403)
        self.assertEqual(self.c.get("/api/items", headers={"Host": "evil.com"}).status_code, 403)


if __name__ == "__main__":
    unittest.main()
