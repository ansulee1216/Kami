#!/usr/bin/env python3
"""Kami daily-question toolkit. Run from the repo root.

  python3 pipeline/kami.py date [+N]          LA (America/Los_Angeles) date key, today or N days ahead, e.g. 2026-12-14
  python3 pipeline/kami.py bank               question bank with valid-answer counts, recently used ones marked
  python3 pipeline/kami.py kami <spec>        Kami candidates for one question spec, e.g.  anime=Ghost   or   trait="wears glasses"
                                              (several traits: trait="fire powers|ice powers";
                                               add magic shows: trait="uses magic|magical girl;show=Magic|G:Mahou Shoujo")
  python3 pipeline/kami.py traits             every character trait with its answer count
  python3 pipeline/kami.py check <file>       validate a proposal file
  python3 pipeline/kami.py show <file>        print a proposal in plain words
  python3 pipeline/kami.py missing <spec> [N]  popular entries NOT yet accepted for a spec (top N by popularity, default 400)
                                              — the list to research: which of these actually fit?
  python3 pipeline/kami.py research <date>    apply pipeline/research/<date>.json to the game (see pipeline/research.py)
  python3 pipeline/kami.py consolidate        weekly: write all pending research into the workbook
  python3 pipeline/kami.py publish <date>     copy pipeline/proposals/<date>.json into site/data/schedule.json + history

Date keys follow the game: no zero padding (2026-12-4, not 2026-12-04).
A proposal is a JSON list of 5 scenes, each {"q": text, "anime": tag | "G:Genre"} or {"q": text, "trait": [trait names]},
plus "kami": [name, subtitle]. Mix: 3-4 anime scenes and 1-2 character scenes.
"""
import json, sys, datetime, unicodedata, re
from zoneinfo import ZoneInfo

ROOT = __file__.rsplit("/pipeline/", 1)[0]
LIB = f"{ROOT}/site/data/library.json"
SCHED = f"{ROOT}/site/data/schedule.json"
HIST = f"{ROOT}/pipeline/history.json"
BANK = f"{ROOT}/pipeline/question_bank.json"
KAMI_ANIME_RANK, KAMI_CHAR_RANK = 2500, 2500   # same cut-offs as the game


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save(p, obj, indent=1):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)
        f.write("\n")


def key(d):
    return f"{d.year}-{d.month}-{d.day}"


def la_date(offset=0):
    return datetime.datetime.now(ZoneInfo("America/Los_Angeles")).date() + datetime.timedelta(days=offset)


def norm(s):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", s or "").lower())


class Lib:
    def __init__(self):
        d = load(LIB)
        self.tags = d["tags"]
        self.traits = set(d["traits"])
        self.codes = d.get("codes", {})
        self.anime = [{"ro": a[1], "en": a[2], "syn": a[3], "tags": {d["tags"][t] for t in a[5]},
                       "yr": a[6], "fm": a[7], "rank": i} for i, a in enumerate(d["anime"])]
        self.chars = [{"nm": c[0], "alt": c[1], "show": c[3], "tr": {d["traits"][t] for t in c[4]}, "rank": i}
                      for i, c in enumerate(d["chars"])]
        # each character's anime tags (matched by title), for questions like "uses magic" that also accept magic shows
        ti = {}
        for a in self.anime:
            for t in [a["ro"], a["en"], *a["syn"]]:
                ti.setdefault(norm(t), a) if norm(t) else None
        for c in self.chars:
            a = ti.get(norm(c["show"]))
            c["atags"] = a["tags"] if a else set()

    def trait_names(self, tr):
        """trait spec -> list of trait names: a list of names, one name, or old one-letter codes like 'g' / 'FIL'"""
        if isinstance(tr, list):
            return tr
        if tr in self.traits:
            return [tr]
        if all(c in self.codes for c in tr):
            return [self.codes[c] for c in tr]
        return [tr]

    def fits(self, spec, x):
        if "anime" in spec:
            return spec["anime"] in x["tags"]
        return any(t in x["tr"] for t in self.trait_names(spec["trait"])) or any(t in x["atags"] for t in spec.get("show", []))

    def pool(self, spec):
        return [x for x in (self.anime if "anime" in spec else self.chars) if self.fits(spec, x)]

    def find(self, spec, name):
        n = norm(name)
        for x in self.pool(spec):
            names = [x["ro"], x["en"], *x["syn"]] if "anime" in spec else [x["nm"], *x["alt"]]
            if n in {norm(v) for v in names if v}:
                return x
        return None


def recent(days=30):
    h = load(HIST)
    cut = la_date(-days)
    return {e["q"] for e in h if datetime.date.fromisoformat(e["iso"]) >= cut}


def cmd_bank(lib):
    used = recent()
    b = load(BANK)
    for kind in ("anime", "character"):
        print(f"== {kind} ==")
        for s in b[kind]:
            n = len(lib.pool(s))
            print(f"  {n:5d} answers  {'(used in last 30 days) ' if s['q'] in used else ''}{s['q']}   {json.dumps({k: v for k, v in s.items() if k != 'q'})}")


def cmd_traits(lib):
    from collections import Counter
    c = Counter(t for x in lib.chars for t in x["tr"])
    for t, n in c.most_common():
        print(f"{n:5d}  {t}")


def cmd_kami(lib, arg):
    spec = {}
    for part in arg.split(";"):
        kk, v = part.split("=", 1)
        spec[kk] = v.split("|") if kk in ("trait", "show") else v
    k = "anime" if "anime" in spec else "trait"
    pool = lib.pool(spec)
    cut = KAMI_ANIME_RANK if k == "anime" else KAMI_CHAR_RANK
    deep = [x for x in pool if x["rank"] >= cut]
    print(f"{len(pool)} valid answers, {len(deep)} at Kami depth (rank >= {cut}). Deep cuts, most recognizable first:")
    if not deep:
        deep = pool[-10:]
        print("  (none that deep; these are the 10 least popular valid answers — any of them works as the Kami answer)")
    for x in deep[:25]:
        if k == "anime":
            print(f"  #{x['rank'] + 1:5d}  {x['en'] or x['ro']}  |  {x['ro']}  |  {x['yr']} {x['fm']}")
        else:
            print(f"  #{x['rank'] + 1:5d}  {x['nm']}  |  {x['show']}")


def cmd_missing(lib, arg, n=400):
    spec = {}
    for part in arg.split(";"):
        kk, v = part.split("=", 1)
        spec[kk] = v.split("|") if kk in ("trait", "show") else v
    items = lib.anime if "anime" in spec else lib.chars
    miss = [x for x in items[:n] if not lib.fits(spec, x)]
    print(f"{len(miss)} of the top {n} are not accepted yet:")
    for x in miss:
        if "anime" in spec:
            print(f"  #{x['rank'] + 1:5d}  {x['en'] or x['ro']}  |  {x['ro']}  |  {x['yr']} {x['fm']}")
        else:
            print(f"  #{x['rank'] + 1:5d}  {x['nm']}  |  {x['show']}")


def cmd_check(lib, path):
    p = load(path)
    errs = []
    if not isinstance(p, list) or len(p) != 5:
        errs.append("proposal must be a list of exactly 5 scenes")
        p = p if isinstance(p, list) else []
    na = sum(1 for s in p if "anime" in s)
    if not 3 <= na <= 4:
        errs.append(f"needs 3-4 anime scenes, has {na}")
    used = recent()
    for i, s in enumerate(p, 1):
        if not s.get("q"):
            errs.append(f"scene {i}: missing q")
        if ("anime" in s) == ("trait" in s):
            errs.append(f"scene {i}: needs exactly one of anime / trait")
            continue
        if "anime" in s and s["anime"] not in lib.tags:
            errs.append(f"scene {i}: unknown anime tag {s['anime']!r}")
            continue
        if "trait" in s and any(t not in lib.traits for t in lib.trait_names(s["trait"])):
            errs.append(f"scene {i}: unknown trait {s['trait']!r}")
            continue
        n = len(lib.pool(s))
        if n < 20:
            errs.append(f"scene {i}: only {n} valid answers (need 20+)")
        if s.get("q") in used:
            errs.append(f"scene {i}: question used in the last 30 days")
        k = s.get("kami")
        if not k:
            errs.append(f"scene {i}: missing kami answer")
        else:
            x = lib.find(s, k[0])
            if not x:
                errs.append(f"scene {i}: kami answer {k[0]!r} not found among valid answers")
    qs = [s.get("q") for s in p]
    if len(set(qs)) != len(qs):
        errs.append("duplicate questions")
    print("OK" if not errs else "PROBLEMS:\n  " + "\n  ".join(errs))
    return not errs


def cmd_show(path):
    for i, s in enumerate(load(path), 1):
        kind = "Anime" if "anime" in s else "Character"
        k = s.get("kami") or ["?", ""]
        print(f"{i}. [{kind}] {s['q']}\n   Kami answer: {k[0]}" + (f" ({k[1]})" if k[1] else ""))


def cmd_publish(lib, date):
    prop = f"{ROOT}/pipeline/proposals/{date}.json"
    p = load(prop)
    if not cmd_check(lib, prop):
        print("refusing to publish an invalid proposal")
        return False
    sched = load(SCHED)
    sched[date] = p
    iso = datetime.date(*map(int, date.split("-")))
    # keep every past day: the game's "Dive More" practice mode replays questions that already appeared
    save(SCHED, sched, indent=None)
    h = [e for e in load(HIST) if e["date"] != date]
    h += [{"date": date, "iso": iso.isoformat(), "q": s["q"]} for s in p]
    save(HIST, h)
    print(f"published {date}")
    return True


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == "date":
        print(key(la_date(int(a[1]) if len(a) > 1 else 0)))
    elif a[0] == "show":
        cmd_show(a[1])
    else:
        lib = Lib()
        def _research():
            sys.path.insert(0, f"{ROOT}/pipeline")
            import research
            research.run(a[1])
            return cmd_check(Lib(), f"{ROOT}/pipeline/proposals/{a[1]}.json")

        def _consolidate():
            sys.path.insert(0, f"{ROOT}/pipeline")
            import research
            return research.consolidate()
        ok = {"bank": lambda: cmd_bank(lib), "traits": lambda: cmd_traits(lib), "research": _research, "consolidate": _consolidate,
              "missing": lambda: cmd_missing(lib, a[1], int(a[2]) if len(a) > 2 else 400), "kami": lambda: cmd_kami(lib, a[1]),
              "check": lambda: cmd_check(lib, a[1]), "publish": lambda: cmd_publish(lib, a[1])}[a[0]]()
        sys.exit(0 if ok in (None, True) else 1)
