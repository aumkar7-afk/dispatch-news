import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import translate as t


class Translate(unittest.TestCase):
    def test_sentences(self):
        self.assertEqual(t.sentences("वे 20 साल से जानते थे. कैसे अधिकारी पहुंचे."), ["वे 20 साल से जानते थे.", "कैसे अधिकारी पहुंचे."])
        self.assertEqual(t.sentences("श्री सी. आर. पाटिल की बैठक. क्या हुआ? पता नहीं।"), ["श्री सी. आर. पाटिल की बैठक.", "क्या हुआ?", "पता नहीं।"])
        self.assertEqual(t.sentences("कुल 14.84 करोड़ रुपये"), ["कुल 14.84 करोड़ रुपये"])
        self.assertEqual(t.sentences(""), [])

    def test_every_sentence_goes_back_to_its_story(self):
        a, b = {"title": "एक. दो", "summary": "तीन? चार"}, {"title": "पांच", "summary": ""}
        n = t.apply([a, b], lambda texts: ["<%s>" % x for x in texts])
        self.assertEqual(n, 2)
        self.assertEqual(a["title_en"], "<एक.> <दो>"); self.assertEqual(a["summary_en"], "<तीन?> <चार>")
        self.assertEqual(b["title_en"], "<पांच>"); self.assertNotIn("summary_en", b)

    def test_tidy(self):
        self.assertEqual(t.tidy("Karnataka 's Cabinet . Yes , ok"), "Karnataka's Cabinet. Yes, ok")

    def test_only_hindi_without_translation_waits(self):
        self.assertEqual(len(t.pending([{"lang": "hi"}, {"lang": "hi", "title_en": "x"}, {"lang": "en"}])), 1)


if __name__ == "__main__":
    unittest.main()
