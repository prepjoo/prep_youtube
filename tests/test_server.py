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

    def test_link_only_flow(self):
        with patch.object(s, "fetch_transcript", return_value="[0:00] 자막"), patch.object(s, "fetch_title", return_value="영상 제목"), patch.object(s, "ask", fake_ask):
            it = self.c.post("/api/items", json={"url": "https://youtu.be/abcdefghi_1"}, headers=H).get_json()
            self.assertEqual((it["title"], it["raw"]), ("영상 제목", "[0:00] 자막"))
            base = f"/api/items/{it['id']}"
            self.assertEqual(self.c.post(base + "/summary", headers=H).status_code, 400)
            for step in ("script", "paragraphs", "summary"):
                it = self.c.post(f"{base}/{step}", headers=H).get_json()
            self.assertEqual([p["form"] for p in it["paragraphs"]], ["PREP", "CRIB"])
            self.assertEqual("".join(r["k"] for r in it["summary"]["rows"]), "AWHA")
            self.assertEqual([(r["num"], r["name"]) for r in it["paragraphs"][1]["rows"]], [(3, "문제 상황"), (2, "손실"), (1, "아이디어"), (2, "이익")])
            it = self.c.post(base + "/script", headers=H).get_json()
            self.assertIsNone(it["summary"])
        self.assertEqual(self.c.get("/api/items").get_json()["items"][0]["title"], "영상 제목")
        self.c.delete(base, headers=H)
        self.assertEqual(self.c.get(base).status_code, 400)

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
            r = self.c.post("/api/items", json={"url": "https://youtu.be/abcdefghi_1"}, headers=H)
        self.assertEqual(r.status_code, 400)
        self.assertIn("막았습니다", r.get_json()["error"])

    def test_outsiders_refused(self):
        self.assertEqual(self.c.post("/api/items", json={}).status_code, 403)
        self.assertEqual(self.c.get("/api/items", headers={"Host": "evil.com"}).status_code, 403)


if __name__ == "__main__":
    unittest.main()
