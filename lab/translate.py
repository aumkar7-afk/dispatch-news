"""Step 2 of the update job: adds title_en / summary_en to Hindi items in site/data/news.json.

  python scripts/translate.py --count   prints how many Hindi items still need translating
  python scripts/translate.py           translates them (at most MAX_PER_RUN per run, newest first)

Uses Meta's NLLB-200 translation model (free for non-commercial use), which runs on GitHub's own machine: no account, no key.
Items already translated are kept from the previous file, so each run only does new ones.
Any failure here leaves news.json untouched, so the news still updates."""
import json
import os
import re
import sys

PATH = os.environ.get("OUT_FILE") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "data", "news.json")
MAX_PER_RUN = 30
MODEL = "JustFrederik/nllb-200-distilled-1.3B-ct2-int8"
REVISION = "__REV__"     # this exact version of the files, never a newer one by surprise
FILES = ["model.bin", "config.json", "shared_vocabulary.txt", "sentencepiece.bpe.model"]


def pending(items):
    return [i for i in items if i.get("lang") == "hi" and not i.get("title_en")]


def sentences(text):
    """The model was trained on single sentences and drops the second one when it gets two."""
    parts = re.split(r"(?<=[\u0964?!])\s+|(?<=[^\s.]{3}\.)\s+", text.strip())
    return [p for p in parts if p]


def tidy(s):
    s = re.sub(r"\s+([,.;:!?%])", r"\1", s.replace("\u2047", "").strip())
    s = re.sub(r"\s+'s\b", "'s", s)
    return re.sub(r"\s{2,}", " ", s)


def load():
    import ctranslate2
    import sentencepiece
    from huggingface_hub import snapshot_download

    home = snapshot_download(MODEL, revision=REVISION, allow_patterns=FILES, cache_dir=os.environ.get("MODEL_DIR") or None)
    sp = sentencepiece.SentencePieceProcessor(os.path.join(home, "sentencepiece.bpe.model"))
    model = ctranslate2.Translator(home, device="cpu", compute_type="int8")

    def translate(texts):
        src = [["hin_Deva"] + sp.encode(t, out_type=str) + ["</s>"] for t in texts]
        res = model.translate_batch(src, target_prefix=[["eng_Latn"]] * len(src), beam_size=4, max_batch_size=16, max_decoding_length=160,
                                    repetition_penalty=1.1)
        return [tidy(sp.decode([w for w in r.hypotheses[0] if w != "eng_Latn"])) for r in res]
    return translate


def apply(todo, translate):
    """Translates titles and summaries sentence by sentence, all in one batch."""
    jobs, texts = [], []
    for it in todo:
        for key in ("title", "summary"):
            parts = sentences(it.get(key) or "")
            jobs.append((it, key, len(parts)))
            texts += parts
    done, at = translate(texts) if texts else [], 0
    for it, key, n in jobs:
        out = " ".join(x for x in done[at:at + n] if x)
        at += n
        if out:
            it[key + "_en"] = out.rstrip(".") if key == "title" else out
    return sum(1 for it in todo if it.get("title_en"))


def main():
    with open(PATH, encoding="utf-8") as f:
        data = json.load(f)
    todo = pending(data["items"])
    if "--count" in sys.argv:
        print(len(todo))
        return 0
    if not todo:
        print("nothing to translate")
        return 0
    todo = sorted(todo, key=lambda x: x["published"], reverse=True)[:MAX_PER_RUN]
    n = apply(todo, load())
    with open(PATH + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(PATH + ".tmp", PATH)
    print("translated %d of %d" % (n, len(todo)))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        if "--count" in sys.argv:
            print(0)
        print("::warning::Hindi translation skipped: %s" % str(e).replace("\n", " ")[:300], file=sys.stderr)
        sys.exit(0)
