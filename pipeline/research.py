"""Daily answer research: apply it to the game every night, and to the workbook once a week.

  python3 pipeline/kami.py research <date>     nightly: read pipeline/research/<date>.json, record what each item
                                               changes, add not-in-database answers to that day's proposal, and
                                               rebuild site/data/library.json (workbook + all pending research)
  python3 pipeline/kami.py consolidate         weekly (Sundays): write all pending research into the workbook
                                               (rows in its "Daily Research" sheet, trait/tag edits in the Characters /
                                               Anime sheets and "Change Log"), then mark it consolidated

Why weekly: the workbook is a ~5 MB file and git keeps every version, so it is committed once a week rather than
every night. Until then, build_library.py applies pending research on top of the workbook, so the game is current.

Research file format (pipeline/research/<date>.json):
{
  "date": "2026-12-16",
  "items": [
    {"q": "Name a pirate", "kind": "character", "action": "add", "name": "Trafalgar Law",
     "show": "ONE PIECE", "evidence": "https://...", "note": "Captain of the Heart Pirates"},
    {"q": "Name a pirate anime", "kind": "anime", "action": "add", "name": "Space Pirate Captain Harlock", "evidence": "https://..."},
    {"q": "Name a character with a moustache", "kind": "character", "action": "remove", "name": "Eren Yeager",
     "trait": "has a moustache", "evidence": "https://...", "note": "That is his father Grisha"}
  ]
}
"add": the answer fits that day's question. If it is in the database, the question's trait/tag is added to it (so it
       counts every time the question appears). If not, it becomes an extra accepted answer for that day (Kami tier).
"remove": a clear, sourced wrong tag; the trait/tag is removed.
"""
import json, os, re, subprocess, sys, unicodedata, glob
import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WB = os.path.join(ROOT, "pipeline/workbook/Kami_Database.xlsx")
RDIR = os.path.join(ROOT, "pipeline/research")
MARK = os.path.join(RDIR, "consolidated.txt")   # last date already written into the workbook
LOG_HEAD = ["Date", "Question", "Answer", "Kind", "Action", "Result", "Evidence", "Note"]


def norm(s):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", str(s or "")).lower())


def csv(s):
    return [t.strip() for t in str(s or "").split(",") if t.strip()]


def names_of(s):
    out = []
    for part in str(s or "").split(" / "):
        part = part.strip()
        m = re.match(r"^(.*?)\s*\(([^()]*)\)\s*$", part)
        out += [m.group(1), m.group(2)] if m and m.group(1).strip() else [part]
    return [x for x in out if x]


def dkey(d):
    return tuple(int(x) for x in d.split("-"))


def pending_files():
    last = open(MARK).read().strip() if os.path.exists(MARK) else "0-0-0"
    fs = [f for f in glob.glob(os.path.join(RDIR, "*-*-*.json"))]
    return sorted([f for f in fs if dkey(os.path.basename(f)[:-5]) > dkey(last)], key=lambda f: dkey(os.path.basename(f)[:-5]))


# ---------- shared matching / editing on plain rows (used by build_library and consolidate) ----------
class Rows:
    """Characters/Anime rows as mutable lists + name indexes, with the same matching rules for every caller."""

    def __init__(self, crows, ci, arows, ai):
        self.C, self.ci, self.A, self.ai = crows, ci, arows, ai
        self.cidx, self.aidx = {}, {}
        for k, r in enumerate(crows):
            nm = r[ci["Name"]]
            if nm:
                for n in [nm, " ".join(reversed(str(nm).split())), *names_of(r[ci["Other names"]])]:
                    self.cidx.setdefault(norm(n), []).append(k)
        for k, r in enumerate(arows):
            for n in [r[ai["Title (romaji)"]], r[ai["English title"]], *names_of(r[ai["Other titles"]])]:
                if n:
                    self.aidx.setdefault(norm(n), []).append(k)

    def char(self, name, show=None):
        ks = self.cidx.get(norm(name), [])
        if show:
            m = [k for k in ks if norm(self.C[k][self.ci["Anime"]]) == norm(show)]
            ks = m or ks
        return min(ks, key=lambda k: self.C[k][self.ci["Rank"]] or 10**9) if ks else None

    def anime(self, name):
        ks = self.aidx.get(norm(name), [])
        return min(ks, key=lambda k: self.A[k][self.ai["Rank"]] or 10**9) if ks else None

    def apply(self, it):
        """Apply one normalized item. Returns (result text, change-log row or None)."""
        act = it.get("action", "add")
        if it["kind"] == "character":
            k = self.char(it["name"], it.get("show"))
            if k is None:
                return ("not in database: extra answer for that day (Kami tier)" if act == "add" else "not found in database"), None
            r, col = self.C[k], self.ci["Traits"]
            cur = csv(r[col])
            t = it.get("trait")
            if act == "add":
                if any(x in cur for x in it.get("accepts", [t])):
                    return "already accepted", None
                r[col] = ", ".join(cur + [t])
                return f"added trait '{t}'", [r[self.ci["Rank"]], r[self.ci["Name"]], "Personal traits (daily research)",
                                              ", ".join(cur), r[col], it.get("note") or it["q"], it.get("evidence", "")]
            if t in cur:
                r[col] = ", ".join(x for x in cur if x != t)
                return f"removed trait '{t}'", [r[self.ci["Rank"]], r[self.ci["Name"]], "Personal traits (daily research)",
                                                ", ".join(cur), r[col], it.get("note") or "removed during research", it.get("evidence", "")]
            return f"nothing to remove ('{t}' not tagged)", None
        k = self.anime(it["name"])
        tag = it.get("tag") or ""
        if k is None:
            return ("not in database: extra answer for that day (Kami tier)" if act == "add" else "not found in database"), None
        genre = tag.startswith("G:")
        r, col, t = self.A[k], self.ai["Genres" if genre else "Tags"], tag[2:] if genre else tag
        cur = csv(r[col])
        if act == "add":
            if t in cur:
                return "already accepted", None
            r[col] = ", ".join(cur + [t])
            return f"added {'genre' if genre else 'tag'} '{t}'", None
        if t in cur:
            r[col] = ", ".join(x for x in cur if x != t)
            return f"removed '{t}'", None
        return f"nothing to remove ('{t}' not tagged)", None


def overlay(crows, ci, arows, ai):
    """Called by build_library.py: apply all research not yet written into the workbook."""
    rows = Rows(crows, ci, arows, ai)
    n = 0
    for f in pending_files():
        for it in json.load(open(f, encoding="utf-8"))["items"]:
            if it.get("kind") in ("character", "anime") and (it.get("trait") or it.get("tag")):
                rows.apply(it)
                n += 1
    return n


# ---------- nightly ----------
def run(date):
    sys.path.insert(0, os.path.join(ROOT, "pipeline"))
    import kami
    rpath, ppath = os.path.join(RDIR, f"{date}.json"), os.path.join(ROOT, f"pipeline/proposals/{date}.json")
    research = json.load(open(rpath, encoding="utf-8"))
    proposal = json.load(open(ppath, encoding="utf-8"))
    lib = kami.Lib()
    cidx, aidx = {}, {}
    for x in lib.chars:
        for n in [x["nm"], " ".join(reversed(x["nm"].split())), *x["alt"]]:
            cidx.setdefault(norm(n), []).append(x)
    for x in lib.anime:
        for n in [x["ro"], x["en"], *x["syn"]]:
            if n:
                aidx.setdefault(norm(n), []).append(x)
    counts = {}
    for it in research["items"]:
        scene = next((s for s in proposal if s["q"] == it["q"]), None)
        act = it.setdefault("action", "add")
        if scene is None:
            it["result"] = "skipped: question not in this day's proposal"
        else:
            # make every item self-contained (trait/tag spelled out), so it can be replayed later
            if it["kind"] == "character":
                acc = lib.trait_names(scene["trait"]) if "trait" in scene else []
                it.setdefault("trait", acc[0] if acc else None)
                it["accepts"] = acc
                pool = cidx.get(norm(it["name"]), [])
                if it.get("show"):
                    pool = [x for x in pool if norm(x["show"]) == norm(it["show"])] or pool
                x = min(pool, key=lambda x: x["rank"]) if pool else None
            else:
                it.setdefault("tag", scene.get("anime"))
                pool = aidx.get(norm(it["name"]), [])
                x = min(pool, key=lambda x: x["rank"]) if pool else None
            if x is None and act == "add":
                extra = scene.setdefault("answers", [])
                if not any(norm(a[0]) == norm(it["name"]) for a in extra):
                    extra.append([it["name"], 4, it.get("show") or it.get("sub", ""), it.get("aliases", [])])
                it["result"] = "not in database: extra answer for that day (Kami tier)"
            elif x is None:
                it["result"] = "not found in database"
            elif act == "add":
                it["result"] = "already accepted" if lib.fits(scene, x) else "will add " + ("trait" if it["kind"] == "character" else "tag")
            else:
                it["result"] = "will remove"
        key = it["result"].split(":")[0]
        counts[key] = counts.get(key, 0) + 1
        print(f"  {it['q'][:44]:44s} | {it['name'][:30]:30s} | {it['result']}")
    json.dump(research, open(rpath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(proposal, open(ppath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    subprocess.run([sys.executable, os.path.join(ROOT, "pipeline/build_library.py")], check=True)
    print("summary:", json.dumps(counts))
    return counts


# ---------- weekly ----------
def consolidate():
    files = pending_files()
    if not files:
        print("nothing to consolidate")
        return True
    print(f"consolidating {len(files)} day(s) into the workbook (loading takes ~20s)…")
    wb = openpyxl.load_workbook(WB)
    cs, an = wb["Characters"], wb["Anime"]
    ci = {c.value: i for i, c in enumerate(cs[1])}
    ai = {c.value: i for i, c in enumerate(an[1])}
    ccells = [list(r) for r in cs.iter_rows(min_row=2)]
    acells = [list(r) for r in an.iter_rows(min_row=2)]
    # work on values, then write back only cells that changed
    cvals = [[c.value for c in r] for r in ccells]
    avals = [[c.value for c in r] for r in acells]
    rows = Rows(cvals, ci, avals, ai)
    if "Daily Research" not in wb.sheetnames:
        ws = wb.create_sheet("Daily Research", 1)
        ws.append(LOG_HEAD)
        for i, w in enumerate([12, 44, 32, 10, 9, 46, 48, 40], 1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
        ws.freeze_panes = "A2"
    log, clog = wb["Daily Research"], wb["Change Log"]
    last = None
    for f in files:
        d = json.load(open(f, encoding="utf-8"))
        for it in d["items"]:
            if it.get("kind") in ("character", "anime") and (it.get("trait") or it.get("tag")):
                res, ch = rows.apply(it)
            else:
                res, ch = it.get("result", ""), None
            if ch:
                clog.append(ch)
            log.append([d["date"], it["q"], it["name"], it["kind"], it.get("action", "add"), res,
                        it.get("evidence", ""), it.get("note", "")])
        last = d["date"]
    for r_cells, r_vals in ((ccells, cvals), (acells, avals)):
        for cells, vals in zip(r_cells, r_vals):
            for c, v in zip(cells, vals):
                if c.value != v:
                    c.value = v
    wb.save(WB)
    open(MARK, "w").write(last + "\n")
    subprocess.run([sys.executable, os.path.join(ROOT, "pipeline/build_library.py")], check=True)
    print(f"workbook updated through {last}")
    return True
