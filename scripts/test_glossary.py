import json
import tempfile
import unittest
from pathlib import Path

from morning import glossary_page


class GlossaryTest(unittest.TestCase):
    def test_config_terms_are_complete_and_never_share_a_word(self):
        data = glossary_page.load()
        ids, words = set(), set()
        for t in data["terms"]:
            self.assertNotIn(t["id"], ids)
            ids.add(t["id"])
            self.assertRegex(t["id"], r"^[a-z0-9-]+$")
            self.assertIn(t["group"], data["groups"])
            self.assertTrue(t["short"] and t["body"] and t["aliases"], t["id"])
            for word in t["aliases"]:
                self.assertNotIn(word, words, f"{word} would link to two terms")
                words.add(word)
        self.assertGreaterEqual(len(ids), 15)

    def test_page_and_link_list_are_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            terms = glossary_page.write(Path(tmp))
            page = (Path(tmp) / "glossary.html").read_text(encoding="utf-8")
            links = json.loads((Path(tmp) / "glossary.json").read_text(encoding="utf-8"))
        self.assertIn("DefinedTermSet", page)
        for t in terms:
            self.assertIn(f'id="{t["id"]}"', page)
            self.assertIn(f'href="#{t["id"]}"', page)
        self.assertEqual([x["id"] for x in links], [t["id"] for t in terms])
        self.assertEqual(set(links[0]), {"id", "term", "aliases", "short"})


if __name__ == "__main__":
    unittest.main()
