import json, os, time, urllib.request, glob
import ctranslate2, sentencepiece as spm
from huggingface_hub import snapshot_download
d = json.loads(urllib.request.urlopen("https://aumkar7-afk.github.io/dispatch-news/data/news.json", timeout=60).read())
hi = [i for i in d["items"] if i["lang"] == "hi"]
bbc = [i for i in hi if i["source"] == "BBC Hindi"][:14]; pib = [i for i in hi if i["source"] != "BBC Hindi"][:8]
texts = []
for i in bbc + pib:
    texts.append(i["title"])
    if i.get("summary"): texts.append(i["summary"])
print(len(hi), len(texts))
def argos(ts):
    base = glob.glob(os.path.expanduser("~/.local/share/argos-translate/packages/*hi_en*"))[0]
    print(open(base + "/metadata.json").read()[:400])
    sp = spm.SentencePieceProcessor(base + "/sentencepiece.model"); t0 = time.time()
    tr = ctranslate2.Translator(base + "/model", device="cpu", compute_type="int8"); t1 = time.time()
    r = tr.translate_batch([sp.encode(t, out_type=str) for t in ts], beam_size=4, length_penalty=0.2, max_batch_size=16)
    print("argos load %.1f translate %.1f" % (t1 - t0, time.time() - t1))
    return ["".join(x.hypotheses[0]).replace("\u2581", " ").strip() for x in r]
def nllb(ts, repo):
    t = time.time(); p = snapshot_download(repo); print(repo, os.listdir(p), "download %.0f" % (time.time() - t), sum(os.path.getsize(os.path.join(p, f)) for f in os.listdir(p)) // 2**20, "MB")
    s = [f for f in os.listdir(p) if f.endswith(".model")]
    if not s:
        from huggingface_hub import hf_hub_download
        sfile = hf_hub_download("facebook/nllb-200-distilled-600M", "sentencepiece.bpe.model")
    else: sfile = os.path.join(p, s[0])
    sp = spm.SentencePieceProcessor(sfile); t0 = time.time()
    tr = ctranslate2.Translator(p, device="cpu", compute_type="int8"); t1 = time.time()
    src = [["hin_Deva"] + sp.encode(x, out_type=str) + ["</s>"] for x in ts]
    r = tr.translate_batch(src, target_prefix=[["eng_Latn"]] * len(ts), beam_size=4, max_batch_size=16)
    print("load %.1f translate %.1f" % (t1 - t0, time.time() - t1))
    return [sp.decode([y for y in x.hypotheses[0] if y != "eng_Latn"]) for x in r]
out = {}
for name, f in (("argos", lambda: argos(texts)), ("nllb600", lambda: nllb(texts, "JustFrederik/nllb-200-distilled-600M-ct2-int8")), ("nllb1.3", lambda: nllb(texts, "JustFrederik/nllb-200-distilled-1.3B-ct2-int8"))):
    try: out[name] = f()
    except Exception as e: print(name, "FAILED", type(e).__name__, str(e)[:300])
for k, t in enumerate(texts):
    print("\nHI ", t)
    for n in out: print("%-8s" % n, out[n][k])
