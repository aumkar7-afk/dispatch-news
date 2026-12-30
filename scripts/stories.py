"""Finds the stories behind the headlines.

fetch.py collects single reports. This file works out which reports are about the same event, which events belong to
one bigger story, how important each story is, and which ones deserve a notification. It uses only the standard library.

  annotate(items)          sets on every item: cl (story id), tp (bigger topic id or ""), ld (1 = best headline of its story)
  build_brief(items, now)  the small file behind the Brief tab, the phone notifications and the widget ordering

How grouping works: every report becomes a list of weighted words (rare words and names count more). Reports are read
oldest first; each one joins the closest existing story, or starts a new one. Then names that many outlets write about
at the same time ("Cuba", "Hasina") tie several stories together into one topic.
"""
import collections
import datetime as dt
import math
import re

JOIN = 0.33            # how alike a report and a story must be (0..1)
STORY_GAP_H = 30       # a story with no new report for this long is closed
BRIEF_HOURS = 36       # the brief looks at this window
BRIEF_TOP, BRIEF_EACH, BRIEF_MAX = 30, 8, 70

# Several feeds of one publisher count as one outlet.
FAMILY = {"BBC Sport": "BBC News", "BBC Hindi": "BBC News"}
# Press releases and fact-checks say little about how big a story is.
WEIGHT = {"PIB (Govt of India)": 0.2, "BOOM": 0.4, "Alt News": 0.4}

STOP = set("""a about above after again against ago all also although am amid among an and any are aren as at away back be
became because been before being below between both but by came can cannot could couldn did didn do does doesn doing don
done down during each either else ever every few for from further get gets getting go goes going gone got had hadn has hasn
have haven having he her here hers herself him himself his how however i if in into is isn it its itself just let like ll
made make makes making many may me might more most much must my myself near need never no nor not now of off on once one only
onto or other others our ours out over own per put re s said same say saying says see seen she should shouldn since so some
still such t take taken takes than that the their theirs them themselves then there these they thing things this those though
through thus till to today told tomorrow too took toward towards two under until up upon use used uses using ve very via want
wants was wasn way we well went were weren what when where whether which while who whom whose why will with within without won
would wouldn yesterday yet you your yours new news live latest update updates updated watch video videos photo photos picture
pictures report reports reported reporting day days week weeks month months year years time times first last next monday
tuesday wednesday thursday friday saturday sunday january february march april june july august september october
november december check read explained explainer opinion analysis exclusive breaking key top big best full list details
inside know everything heres cant dont isnt whats""".split())

SPORT = set("""cricket t20 t20i odi wicket batter bowler batsman ipl inning bcci ranji football premier striker midfielder
goalkeeper goal fifa uefa tennis badminton hockey kabaddi nba nfl nhl mlb arsenal chelsea liverpool tottenham everton
barcelona madrid bayern messi ronaldo kohli rohit bumrah sooryavanshi tournament semifinal quarterfinal medal olympic
championship motogp wimbledon ashes innings stump batting bowling fielder coach footballer cricketer darts rugby golf
matchday relegation playoff hattrick grandmaster chess wrestler boxer sprint marathon athlete stadium""".split())
CULTURE = set("""film movie actor actress bollywood hollywood trailer singer album netflix celebrity oscar grammy sitcom
drama theatre novel author exhibition museum band rapper concert soap director cinema ott boxoffice biopic sequel playlist
festival fashion designer recipe restaurant""".split())
MONEY = set("""stock share nifty sensex rbi ipo market economy gdp inflation bank rupee dollar revenue profit quarter earning
tariff investor merger takeover acquisition ceo startup bond yield fed fund crude oil gold invest investment shareholder sebi
tax export import trade industry factory retailer airline lender loan crore billion""".split())
TECH = set("""ai chip nvidia openai anthropic google apple microsoft meta smartphone iphone android software app cyber
cyberattack hacker robot quantum semiconductor chatbot algorithm startup satellite""".split())
SCIENCE = set("""nasa isro asteroid species climate fossil telescope planet vaccine virus disease cancer scientist researcher
study outbreak ebola health hospital doctor patient drug obesity""".split())
INDIA = set("""india indian delhi mumbai modi bjp kerala keralam bengaluru chennai kolkata hyderabad lok sabha rajya punjab
kashmir gujarat maharashtra karnataka bihar assam manipur meghalaya odisha rajasthan telangana andhra tamil nadu bengal
haryana chhattisgarh jharkhand goa crore lakh rupee adivasi rahul gandhi""".split())

# 'Cuban' and 'Cuba' are the same subject.
PEOPLE = dict(p.split(":") for p in """afghan:Afghanistan albanian:Albania algerian:Algeria argentine:Argentina armenian:Armenia
australian:Australia austrian:Austria azerbaijani:Azerbaijan bangladeshi:Bangladesh belarusian:Belarus belgian:Belgium
bolivian:Bolivia brazilian:Brazil bulgarian:Bulgaria cambodian:Cambodia cameroonian:Cameroon canadian:Canada chilean:Chile
chinese:China colombian:Colombia congolese:Congo croatian:Croatia cuban:Cuba cubans:Cuba czech:Czechia danish:Denmark
dutch:Netherlands ecuadorian:Ecuador egyptian:Egypt ethiopian:Ethiopia finnish:Finland french:France georgian:Georgia
german:Germany greek:Greece greenlandic:Greenland haitian:Haiti hungarian:Hungary indonesian:Indonesia iranian:Iran
iraqi:Iraq irish:Ireland israeli:Israel israelis:Israel italian:Italy japanese:Japan jordanian:Jordan kenyan:Kenya
kuwaiti:Kuwait lebanese:Lebanon libyan:Libya malaysian:Malaysia maldivian:Maldives mexican:Mexico moroccan:Morocco
nepali:Nepal nigerian:Nigeria norwegian:Norway pakistani:Pakistan palestinian:Palestine palestinians:Palestine
panamanian:Panama peruvian:Peru philippine:Philippines filipino:Philippines polish:Poland portuguese:Portugal qatari:Qatar
romanian:Romania russian:Russia russians:Russia rwandan:Rwanda saudi:Saudi serbian:Serbia singaporean:Singapore
somali:Somalia spanish:Spain sudanese:Sudan swedish:Sweden swiss:Switzerland syrian:Syria taiwanese:Taiwan thai:Thailand
tunisian:Tunisia turkish:Turkey ukrainian:Ukraine ukrainians:Ukraine venezuelan:Venezuela vietnamese:Vietnam
yemeni:Yemen zimbabwean:Zimbabwe""".split())

WORD = re.compile(r"[A-Za-z][A-Za-z0-9&]*(?:'[a-z]+)?|\d[\d,.]*\d|\d")
SHORT = {"US": "usa", "UK": "britain", "UN": "un", "EU": "eu", "AI": "ai", "PM": "pm", "CM": "cm"}


# ---------- words ----------
def norm(s):
    s = (s or "").replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    for pat, rep in ((r"\bU\.\s?S\.(?:A\.)?", "US"), (r"\bU\.\s?K\.", "UK"), (r"\bU\.\s?N\.", "UN"), (r"\bE\.\s?U\.", "EU")):
        s = re.sub(pat, rep, s)
    return s


def stem(w):
    if w in PEOPLE:
        w = PEOPLE[w].lower()
    if len(w) <= 3 or w[0].isdigit():
        return w
    for suf, rep in (("ies", "y"), ("sses", "ss"), ("shes", "sh"), ("ches", "ch"), ("xes", "x")):
        if w.endswith(suf) and len(w) > len(suf) + 2:
            return w[:-len(suf)] + rep
    if w.endswith("s") and not w.endswith(("ss", "us", "is")):
        w = w[:-1]
    for suf in ("ing", "ed"):
        if w.endswith(suf) and len(w) > len(suf) + 3:
            base = w[:-len(suf)]
            if len(base) > 3 and base[-1] == base[-2] and base[-1] not in "lsz":
                base = base[:-1]
            return base
    if w.endswith("e") and len(w) > 4:
        w = w[:-1]
    return w


def words(s):
    """[(stem, word as written)] without filler words"""
    out = []
    for m in WORD.finditer(norm(s)):
        raw = m.group(0)
        w = raw.lower()
        if w.endswith("'s"):
            w = w[:-2]
        w = w.replace("'", "")
        if raw in SHORT:
            w = SHORT[raw]
        elif w in STOP or (len(w) < 3 and not w[0].isdigit()):
            continue
        out.append((stem(w), raw))
    return out


SPORT, CULTURE, MONEY, TECH, SCIENCE, INDIA = ({stem(w) for w in s} for s in (SPORT, CULTURE, MONEY, TECH, SCIENCE, INDIA))


def english(it):
    """(title, summary) in English, or ('', '') when a Hindi item has no translation yet"""
    if it.get("lang") == "hi":
        return it.get("title_en") or "", it.get("summary_en") or ""
    return it.get("title") or "", it.get("summary") or ""


def ts(iso):
    return dt.datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc).timestamp()


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def family(it):
    return FAMILY.get(it["source"], it["source"])


def title_cased(title):
    """NDTV and others write Every Word With A Capital; then capitals say nothing about names."""
    ws = [w for w in re.findall(r"[A-Za-z]{4,}", title)]
    return len(ws) >= 4 and sum(w[0].isupper() for w in ws) / len(ws) > 0.8


class Corpus:
    """All reports as weighted word lists."""

    def __init__(self, items):
        self.items = items
        self.time = [ts(i["published"]) for i in items]
        self.title, self.summ = [], []
        cap, tot = collections.Counter(), collections.Counter()
        for it in items:
            t, s = english(it)
            self.title.append(words(t))
            self.summ.append(words(s)[:45])
            for txt in ([s] if title_cased(t) else [t, s]):
                txt = norm(txt)
                for k, m in enumerate(WORD.finditer(txt)):
                    if k == 0 or txt[max(0, m.start() - 2):m.start()].strip()[-1:] in tuple('.!?:"'):
                        continue  # the first word of a sentence always has a capital
                    w = m.group(0)
                    w = w[:-2] if w.endswith("'s") else w
                    st = stem(w.lower())
                    tot[st] += 1
                    cap[st] += w[0].isupper()
        self.names = {w for w in tot if tot[w] >= 2 and cap[w] / tot[w] >= 0.6 and not w[0].isdigit()}
        df = collections.Counter()
        for a, b in zip(self.title, self.summ):
            df.update({w for w, _ in a} | {w for w, _ in b})
        n = len(items)
        self.vec = []
        for a, b in zip(self.title, self.summ):
            v = {w: 1.0 for w, _ in a}
            for w, _ in b:
                if w not in v:
                    v[w] = 0.45
                elif v[w] == 1.0:
                    v[w] = 1.15
            for w in v:
                v[w] *= math.log((n + 1) / (df[w] + 0.5)) * (1.5 if w in self.names else 1.0)
            size = math.sqrt(sum(x * x for x in v.values())) or 1.0
            self.vec.append({w: x / size for w, x in v.items()})
        self.top = [[w for w, _ in sorted(v.items(), key=lambda z: (-z[1], z[0]))[:8]] for v in self.vec]


def dot(a, b):
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b[w] for w, x in a.items() if w in b)


def centroid(c, members):
    out = collections.defaultdict(float)
    for k in members:
        for w, x in c.vec[k].items():
            out[w] += x
    size = math.sqrt(sum(x * x for x in out.values())) or 1.0
    return {w: x / size for w, x in out.items()}


# ---------- grouping ----------
def group(c, join=JOIN, only=None, gap_h=STORY_GAP_H, twins=True):
    """Lists of item numbers, one list per story, members oldest first."""
    order = sorted(only if only is not None else range(len(c.items)), key=lambda k: (c.items[k]["published"], c.items[k]["id"]))
    stories, where = [], collections.defaultdict(set)
    for k in order:
        t, near = c.time[k], set()
        for w in c.top[k]:
            near |= where[w]
        best, score = None, 0.0
        for s in sorted(near):
            st = stories[s]
            if t - st["last"] > gap_h * 3600:
                continue
            x = dot(c.vec[k], st["sum"]) / math.sqrt(st["sq"])
            if x > score:
                best, score = s, x
        if best is not None and score >= join:
            # it must also be close to one recent member, so a story cannot drift from subject to subject
            if max(dot(c.vec[k], c.vec[j]) for j in stories[best]["mem"][-12:]) < join * 0.95:
                best = None
        else:
            best = None
        if best is None:
            stories.append({"sum": dict(c.vec[k]), "sq": 1.0, "mem": [k], "last": t})
            best = len(stories) - 1
        else:
            st = stories[best]
            for w, x in c.vec[k].items():
                st["sum"][w] = st["sum"].get(w, 0.0) + x
            st["sq"] = sum(x * x for x in st["sum"].values())
            st["mem"].append(k)
            st["last"] = max(st["last"], t)
        for w in c.top[k]:
            where[w].add(best)
    out = [s["mem"] for s in stories]
    return merge_twins(c, out) if twins else out


def merge_twins(c, stories, alike=0.5):
    """Two outlets can start the same story with different words. Once both have grown, join the ones that turned out alike."""
    while True:
        big = [i for i, m in enumerate(stories) if len(m) > 1]
        cen = {i: centroid(c, stories[i]) for i in big}
        best = (alike, None, None)
        for a in range(len(big)):
            for b in range(a + 1, len(big)):
                i, j = big[a], big[b]
                if min(c.time[stories[i][-1]], c.time[stories[j][-1]]) + STORY_GAP_H * 3600 < max(c.time[stories[i][0]], c.time[stories[j][0]]):
                    continue
                x = dot(cen[i], cen[j])
                if x > best[0]:
                    best = (x, i, j)
        if best[1] is None:
            return stories
        _, i, j = best
        both = sorted(stories[i] + stories[j], key=lambda k: (c.items[k]["published"], c.items[k]["id"]))
        stories = [m for n, m in enumerate(stories) if n not in (i, j)] + [both]


def outlets(c, members):
    return {family(c.items[k]) for k in members}


def cohesion(c, members, skip):
    """Average likeness of these reports, leaving out the word they were picked by. 'Cuba' scores high, 'India' low."""
    tot = collections.defaultdict(float)
    for k in members:
        v = c.vec[k]
        size = math.sqrt(sum(x * x for w, x in v.items() if w != skip)) or 1.0
        for w, x in v.items():
            if w != skip:
                tot[w] += x / size
    n = len(members)
    return (sum(x * x for x in tot.values()) - n) / (n * (n - 1)) if n > 1 else 0.0


# Names that are in the news every day. They never tie stories together on their own.
EVERYDAY = {stem(w) for w in """trump donald biden president minister government pm cm modi narendra rahul gandhi congress bjp party parliament
lok rajya sabha assembly senate house court supreme high police state union national india indian delhi china chinese usa america
american britain british europe european un eu ai north south east west league premier cup championship world test mps mla bharat new york
washington london mumbai christmas god king tamil nadu pradesh uttar madhya andhra telangana karnataka kerala keralam bengal
bengaluru hyderabad chennai kolkata maharashtra gujarat rajasthan punjab haryana bihar odisha assam jharkhand chhattisgarh goa
kashmir jammu california texas florida england scotland wales australia africa asia""".split()}


def topics(c, stories):
    """[(name word, [story numbers])]: names that several outlets write about at once and that hold together as one subject."""
    of = {k: s for s, mem in enumerate(stories) for k in mem}
    cen = {}
    free, found, tried = set(range(len(c.items))), [], set()
    for _ in range(24):
        idx = collections.defaultdict(list)
        for k in free:
            for w in {w for w, _ in c.title[k]}:
                if w in c.names and w not in EVERYDAY and w not in tried:
                    idx[w].append(k)
        best = None
        for w, mem in idx.items():
            o = len(outlets(c, mem)) if len(mem) >= 6 else 0
            if o < 4:
                continue
            rank = o * math.log(1 + len(mem))
            if best is None or (rank, w) > best[:2]:
                best = (rank, w, mem)
        if best is None:
            break
        _, w, mem = best
        tried.add(w)
        if cohesion(c, mem, w) < 0.05 + 0.6 / len(mem):
            continue
        hit = collections.Counter(of[k] for k in mem)
        near = sorted((s for s, n in hit.items() if n * 2 >= len(stories[s])), key=lambda s: (-len(stories[s]), s))
        if not near:
            continue
        for s in near:
            if s not in cen:
                cen[s] = centroid(c, stories[s])
        core = near[0]
        if len(outlets(c, stories[core])) < 3:
            continue
        take = [core]
        for s in near[1:]:
            whole, rest = dot(cen[core], cen[s]), like_without(cen[core], cen[s], w)
            # a story that is big in its own right only joins when it is clearly the same subject
            if rest >= 0.2 or (len(outlets(c, stories[s])) < 3 and (rest >= 0.12 or whole >= 0.28)):
                take.append(s)
        if len(take) < 3 or sum(len(stories[s]) for s in take) < 10:
            continue  # a single story does not need a bigger umbrella
        found.append((w, sorted(take)))
        for s in take:
            free -= set(stories[s])
    return found


def like_without(a, b, w):
    x = dot(a, b) - a.get(w, 0) * b.get(w, 0)
    na, nb = 1 - a.get(w, 0) ** 2, 1 - b.get(w, 0) ** 2
    return x / math.sqrt(na * nb) if na > 0 and nb > 0 else 0.0


# ---------- choosing words to show ----------
SOFT = re.compile(r"^\W*(live\b|watch\b|video\b|opinion|photos?\b|in pictures|quiz|morning news brief|explained|explainer|"
                  r"replay|podcast|review|analysis|comment|jerusalem daily|politics chat|week in|here's|here’s|inside|meet the|from the|"
                  r"first thing|morning mail|afternoon update|evening briefing|the briefing|newsletter)|"
                  r"live updates?|\blive\b\W*$|\| ?watch|what (we|to) know|as it happened|in maps and charts|news brief|how we got here|"
                  r"(key|big) (moments|takeaways|questions)|explained$|a history of|timeline of|[\u2013\u2014|-] *(video|podcast|audio|photos|in pictures)\W*$", re.I)
# talking about the news with somebody is not the news: "NPR's A Martinez asks ..." in the summary, "... on whether ..." in the headline
TALK = re.compile(r"\b(NPR|PBS|CNBC|BBC|DW|News|24)['’]s? (\w+\.? ){1,4}(asks|(speaks|talks|spoke) (to|with)|interviews|sits down with)\b")
TALK_TITLE = re.compile(r"\bon (whether|how|why|what)\b|\binterview\b", re.I)
# a clip has nothing to read: an article speaks for the story when there is one
CLIP = re.compile(r"/(videos?|videoshow|watch|av|podcasts?|audio|tv-shows|program|newsfeed)/", re.I)
CLEAN = {"BBC News": .10, "The Guardian": .08, "Al Jazeera": .08, "NPR": .06, "DW": .06, "France 24": .06, "The Hindu": .08,
         "Hindustan Times": .06, "Mint": .04, "Sky News": .06, "ABC News": .06, "CBS News": .06, "NBC News": .06, "Euronews": .04,
         "CNBC": .04, "PIB (Govt of India)": -.2}


def title_vec(c, k):
    v = {w: c.vec[k].get(w, 0.0) for w, _ in c.title[k]}
    size = math.sqrt(sum(x * x for x in v.values())) or 1.0
    return {w: x / size for w, x in v.items()}


def title_centre(c, members):
    out = collections.defaultdict(float)
    per = collections.Counter(family(c.items[k]) for k in members)   # every outlet has one vote, however much it writes
    for k in members:
        for w, x in title_vec(c, k).items():
            out[w] += x / per[family(c.items[k])]
    size = math.sqrt(sum(x * x for x in out.values())) or 1.0
    return {w: x / size for w, x in out.items()}


def headline_score(c, k, mid, newest, lean):
    it = c.items[k]
    title, summ = english(it)
    s = dot(title_vec(c, k), mid) + CLEAN.get(it["source"], 0)
    s -= lean * min(0.25, (newest - c.time[k]) / 3600 * 0.02)     # lean 1: prefer the newer wording, -1: the older
    if SOFT.search(title):
        s -= 0.35
    if TALK.search(summ):
        s -= 0.3
    if "?" in title or TALK_TITLE.search(title):
        s -= 0.15
    if re.match(r"\s*(why|how|what|who|when)\b", title, re.I):
        s -= 0.15
    if ":" in title:
        s -= 0.06
    if title[:1] in "'\"\u2018\u201c":
        s -= 0.05
    if title_cased(title):
        s -= 0.06
    if len(title) > 115 or len(title) < 25:
        s -= 0.06
    if len(summ) < 40:
        s -= 0.04
    if it.get("lang") == "hi":
        s -= 0.3
    if not it["link"].startswith("https://"):
        s -= 0.3
    if CLIP.search(it["link"]):
        s -= 0.3
    return s


def best_item(c, members, mid=None, within_h=None, lean=1):
    newest = max(c.time[k] for k in members)
    pool = [k for k in members if within_h is None or newest - c.time[k] <= within_h * 3600] or members
    mid = mid or title_centre(c, members)
    return max(pool, key=lambda k: (headline_score(c, k, mid, newest, lean), c.items[k]["id"]))


def label_for(c, word, members):
    """How people write the name: 'cuba' -> 'Cuba', 'hasina' -> 'Sheikh Hasina'"""
    single, pair = collections.Counter(), collections.Counter()
    for k in members:
        t = norm(english(c.items[k])[0])
        raw = [(m.group(0)[:-2] if m.group(0).endswith("'s") else m.group(0)) for m in WORD.finditer(t)]
        st = [stem(r.lower()) for r in raw]
        for i, s in enumerate(st):
            if s != word:
                continue
            single[PEOPLE.get(raw[i].lower(), raw[i])] += 1
            if i and raw[i - 1][:1].isupper() and st[i - 1] in c.names and raw[i - 1].lower() not in STOP and raw[i - 1] not in SHORT and raw[i].lower() not in PEOPLE:
                pair[raw[i - 1] + " " + raw[i]] += 1
    if not single:
        return word.capitalize()
    name = max(single, key=lambda r: (single[r] * (0.1 if r.islower() or (r.isupper() and len(r) > 4) else 1), r))
    if pair:
        two, m = pair.most_common(1)[0]
        if m >= 0.45 * sum(single.values()):
            return two
    return name


def main_name(c, members):
    """The name a story is about ('SpiceJet', 'Serbia'), or '' when no single name stands out."""
    seen, weight = collections.Counter(), collections.defaultdict(float)
    for k in members:
        for w in {w for w, _ in c.title[k]}:
            if w in c.names and w not in EVERYDAY:
                seen[w] += 1
                weight[w] += c.vec[k].get(w, 0)
    good = [w for w, n in seen.items() if n >= max(2, 0.4 * len(members))]
    return label_for(c, max(good, key=lambda w: (weight[w], w)), members) if good else ""


CASUALTY = {stem(w) for w in """kill killed dead death deaths die dies died injured injures wounded murder murdered shooting gunfire
explosion blast crash quake earthquake flood avalanche stampede crush attack strike strikes war missile terror bomb""".split()}
BAGS = (("sports", SPORT), ("entertainment", CULTURE), ("business", MONEY), ("tech", TECH), ("science", SCIENCE))


def subjects(title_words, all_words):
    """What a single report is about, by its words: two typical words, one of them in the headline."""
    return [name for name, bag in BAGS if len(all_words & bag) >= 2 and title_words & bag]


def category(c, members):
    vote, grave = collections.Counter(), 0
    for k in members:
        tw = {w for w, _ in c.title[k]}
        found = subjects(tw, tw | {w for w, _ in c.summ[k]})
        for cat in c.items[k]["cats"]:
            # Mint files general news under business, so its label only counts when the words agree
            if cat not in ("top", "world") and (cat != "business" or "business" in found or c.items[k]["source"] != "Mint"):
                vote[{"health": "science"}.get(cat, cat)] += 1.2 / len(c.items[k]["cats"])
        for name in found:
            vote[name] += 0.8
        grave += bool(tw & CASUALTY)
    if not vote:
        return "world"
    cat, n = vote.most_common(1)[0]
    if n < 0.34 * len(members) or (cat in ("sports", "entertainment") and grave >= 0.4 * len(members)):
        return "world"  # a deadly accident at a concert is news, not culture
    return cat


def annotate(items):
    """Adds cl, tp and ld to every item. Returns (corpus, stories, topics) for build_brief."""
    use = [i for i in items if english(i)[0]]
    c = Corpus(use)
    stories = group(c)
    tops = topics(c, stories)
    for it in items:
        it["cl"], it["tp"] = it["id"], ""
        it.pop("ld", None)
    for mem in stories:
        first = c.items[mem[0]]["id"]
        for k in mem:
            c.items[k]["cl"] = first
        if len(mem) > 1:
            c.items[best_item(c, mem, within_h=8)]["ld"] = 1
    for word, take in tops:
        mem = sorted((k for s in take for k in stories[s]), key=lambda k: (c.items[k]["published"], c.items[k]["id"]))
        first = c.items[mem[0]]["id"]
        for k in mem:
            c.items[k]["tp"] = first
    return c, stories, tops


# ---------- the brief ----------
def importance(c, members, now, cat):
    """How many outlets are on it, how recently, and how much they write."""
    last = {}
    for k in members:
        f = family(c.items[k])
        last[f] = max(last.get(f, 0), c.time[k])
    s = 0.0
    for f, t in last.items():
        s += WEIGHT.get(f, 1.0) * 0.5 ** (max(0.0, now - t) / 3600 / 10)
    s *= 1 + 0.12 * math.log2(len(members))
    return s * {"sports": 0.5, "entertainment": 0.55}.get(cat, 1.0)


def scope_of(c, members):
    """w = world, i = India, b = both"""
    intl = {family(c.items[k]) for k in members if c.items[k]["scope"] == "international"}
    home = {family(c.items[k]) for k in members if c.items[k]["scope"] == "national"}
    about = sum(bool({w for w, _ in c.title[k]} & INDIA) for k in members) / len(members)
    if not intl:
        return "i" if about >= 0.2 or len(home) >= 2 else "w"
    if len(home) >= 2 and about >= 0.3:
        return "b"
    return "w"


def timeline(c, members, most=6):
    """The moments of a story, oldest first: one headline for each step that made several outlets write."""
    steps = []
    for mem in group(c, 0.42, members, gap_h=5, twins=False):
        hard = [k for k in mem if not SOFT.search(english(c.items[k])[0]) and "?" not in english(c.items[k])[0]]
        if not hard:
            continue
        # the moment itself: the three hours in which most outlets wrote about it
        start = max((c.time[k] for k in mem), key=lambda t: (len(outlets(c, [m for m in mem if t <= c.time[m] <= t + 10800])), -t))
        burst = [k for k in hard if start <= c.time[k] <= start + 10800] or hard
        steps.append((len(outlets(c, mem)) + 0.05 * len(mem), start, best_item(c, burst, lean=0), len(outlets(c, mem))))
    steps.sort(key=lambda s: (-s[0], s[1]))
    chosen = []
    for size, t, k, o in steps:
        if len(chosen) >= most:
            break
        if any(abs(t - x[0]) < (2700 if o >= 3 else 5400) for x in chosen) or (o < 2 and len(chosen) >= 4):
            continue
        chosen.append((t, k, o))
    chosen.sort()
    return [{"t": iso(t), "h": english(c.items[k])[0], "s": c.items[k]["source"], "u": c.items[k]["link"], "o": o} for t, k, o in chosen]


def main_moment(c, members, now):
    """The reports of the busiest three hours, recent ones counting more."""
    def pull(t):
        ms = [m for m in members if t <= c.time[m] <= t + 10800]
        return len(outlets(c, ms)) * 0.5 ** ((now - t) / 3600 / 18), t
    start = max((c.time[k] for k in members), key=pull)
    return [m for m in members if start <= c.time[m] <= start + 10800]


def main_story(c, stories, now):
    """The busiest hours of the biggest of these stories. A broad word such as "Russia" also gathers reports of a single outlet,
    and those should not give the whole card its headline."""
    def pull(m):
        return len(outlets(c, m)) * 0.5 ** ((now - max(c.time[k] for k in m)) / 3600 / 18), m[0]
    return max((main_moment(c, mem, now) for mem in stories), key=pull)


ODD_PICTURE = re.compile(r"/(opinions?|editorials?|columns?|commentisfree|cartoons?|podcasts?|audio|videos?|interactives?)/", re.I)


def picture(c, k, members):
    """The picture of report k, else of the report that says the most similar thing. Editorials and videos come last: their
    pictures often have big words in them."""
    have = [j for j in members if c.items[j].get("img")]
    if c.items[k].get("img") or not have:
        return c.items[k].get("img", "")
    mine = title_vec(c, k)

    def rank(j):
        odd = SOFT.search(english(c.items[j])[0]) or ODD_PICTURE.search(c.items[j]["link"])
        return bool(odd), -round(dot(title_vec(c, j), mine), 1), -c.time[j], c.items[j]["id"]
    return c.items[min(have, key=rank)]["img"]


def card(c, members, now, tp="", label="", event=None):
    """event: the reports that made this story big; they give the card its headline"""
    cat = category(c, members)
    peak = event or main_moment(c, members, now)
    k = best_item(c, peak, title_centre(c, peak), lean=0)
    it = c.items[k]
    count = collections.Counter(family(c.items[j]) for j in members)
    out = {"id": c.items[members[0]]["id"], "tp": tp, "label": label or main_name(c, members), "title": english(it)[0], "sum": english(it)[1], "link": it["link"],
           "src": it["source"], "at": it["published"], "img": picture(c, k, members), "sc": scope_of(c, members), "cat": cat,
           "o": len(count), "n": len(members), "os": sorted(count, key=lambda f: (-CLEAN.get(f, 0), -count[f], f))[:12],
           "first": iso(min(c.time[j] for j in members)), "last": iso(max(c.time[j] for j in members)),
           "score": round(importance(c, members, now, cat), 2)}
    j = best_item(c, members, title_centre(c, members), within_h=3)
    if c.time[j] - c.time[k] >= 3600 and dot(title_vec(c, j), title_vec(c, k)) < 0.6:
        out["now"] = {"t": c.items[j]["published"], "h": english(c.items[j])[0], "s": c.items[j]["source"], "u": c.items[j]["link"]}
    return out


# How many outlets make a story huge / important / notable. India has fewer outlets in the list than the world.
#              huge: in 90 min, in 3 h   important: in 3 h, or in 30 min   notable: in 3 h
LEVELS = {"w": (7, 9, 5, 3, 3), "i": (6, 7, 5, 4, 3)}


def alert_points(c, members):
    """When did this story become big? Returns [{at:[t1,t2,t3], start, mem}]: t1 = huge, t2 = important, t3 = notable.
    A story can ring again later, but only for a clear new burst of reports."""
    huge90, huge3, imp3, imp30, note3 = LEVELS["w" if any(c.items[k]["scope"] == "international" for k in members) else "i"]
    weigh = lambda ms: sum(WEIGHT.get(f, 1.0) for f in outlets(c, ms))
    out, cur = [], None
    for j, k in enumerate(members):
        t = c.time[k]
        w3 = [m for m in members[max(0, j - 80):j + 1] if t - c.time[m] <= 3 * 3600]
        w90 = [m for m in w3 if t - c.time[m] <= 5400]
        f3, f90 = weigh(w3), weigh(w90)
        f30 = weigh([m for m in w90 if t - c.time[m] <= 1800])
        level = 1 if f90 >= huge90 or f3 >= huge3 else 2 if f3 >= imp3 or f30 >= imp30 else 3 if f3 >= note3 else 0
        if not level:
            continue
        if cur is not None and t - cur["start"] > 2 * 3600 and level <= 2:
            older = [m for m in members[:j + 1] if 5400 < t - c.time[m] <= 12 * 3600]
            burst = len(w90) / 1.5 / max(0.5, len(older) / 10.5)
            fresh = [m for m in members[:j + 1] if c.time[m] < t - 5400]
            new_words = not fresh or dot(title_centre(c, w90), title_centre(c, fresh)) < 0.57
            just_rang_loud = cur["at"][0] is not None and t - cur["start"] < 8 * 3600
            if (new_words and burst >= 2.5) or (burst >= 3.5 and not just_rang_loud):
                cur = None
        if cur is None:
            cur = {"start": t, "at": [None, None, None], "mem": list(w90 if out else w3)}
            out.append(cur)
        elif t - cur["start"] <= 6 * 3600:
            cur["mem"].append(k)
        if t - cur["start"] <= 6 * 3600:
            for lv in range(level, 4):
                if cur["at"][lv - 1] is None:
                    cur["at"][lv - 1] = t
    return out


def build_brief(c, stories, tops, now, since_h=14):
    topic_of, rings = {}, {}
    for word, take in tops:
        first = min((k for s in take for k in stories[s]), key=lambda k: (c.items[k]["published"], c.items[k]["id"]))
        for s in take:
            topic_of[s] = c.items[first]["id"]
    alerts = []
    for s, mem in enumerate(stories):
        if c.time[mem[-1]] < now - BRIEF_HOURS * 3600 or len(outlets(c, mem)) < 3:
            continue
        rings[s] = alert_points(c, mem)
        for p in rings[s]:
            if max(t for t in p["at"] if t) < now - since_h * 3600:
                continue
            k = best_item(c, p["mem"], lean=0.5)
            it = c.items[k]
            fam = collections.Counter(family(c.items[j]) for j in p["mem"])
            if SOFT.search(english(it)[0]) or "?" in english(it)[0]:
                p["at"][0] = p["at"][1] = None  # several explainers at once are not breaking news
                if p["at"][2] is None:
                    continue
            alerts.append({"k": c.items[p["mem"][0]]["id"] + "-" + str(int(p["start"]) // 60), "tp": topic_of.get(s, ""), "id": c.items[mem[0]]["id"],
                           "at": [iso(t) if t else None for t in p["at"]], "title": english(it)[0], "sum": english(it)[1], "link": it["link"],
                           "src": it["source"], "img": picture(c, k, p["mem"]),
                           "sc": scope_of(c, p["mem"]), "cat": category(c, p["mem"]), "o": len(fam), "os": sorted(fam, key=lambda f: (-CLEAN.get(f, 0), -fam[f], f))[:6],
                           "ids": [c.items[j]["id"] for j in p["mem"][:24]], "w": sorted({w for w, _ in c.title[k]})})
    alerts.sort(key=lambda a: (min(t for t in a["at"] if t), a["k"]))

    def event_of(group_of_stories):
        big = [p for s in group_of_stories for p in rings.get(s, []) if p["at"][0] and p["at"][0] > now - 24 * 3600]
        return max(big, key=lambda p: (len(outlets(c, p["mem"])), p["start"]))["mem"] if big else None

    used, cards, lo = set(), [], now - BRIEF_HOURS * 3600
    for word, take in tops:
        mem = sorted((k for s in take for k in stories[s]), key=lambda k: (c.items[k]["published"], c.items[k]["id"]))
        used |= set(take)
        if c.time[mem[-1]] >= lo:
            x = card(c, mem, now, topic_of[take[0]], label_for(c, word, mem), event_of(take) or main_story(c, [stories[s] for s in take], now))
            x["tl"] = timeline(c, mem)
            cards.append(x)
    for s, mem in enumerate(stories):
        if s in used or len(outlets(c, mem)) < 2 or c.time[mem[-1]] < lo:
            continue
        x = card(c, mem, now, event=event_of([s]))
        if len(mem) >= 4:
            x["tl"] = timeline(c, mem, 5)
        cards.append(x)
    cards.sort(key=lambda x: (-x["score"], x["id"]))
    # the best overall, plus enough for every section of the Brief tab
    take, per = [], collections.Counter()
    for n, x in enumerate(cards):
        keys = [x["cat"]] + (["w", "i"] if x["sc"] == "b" else [x["sc"]])
        if n < BRIEF_TOP or any(per[k] < BRIEF_EACH for k in keys):
            take.append(x)
        per.update(keys)
    return {"stories": take[:BRIEF_MAX], "alerts": alerts}
