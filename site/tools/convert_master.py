#!/usr/bin/env python3
"""Convert data/master/questions.jsonl (complete master bank) into site/data/
chunks for the lazy-loading UI (see site/README.md "Data architecture").

Coverage: EVERY master record — no usable()/topic/cap filtering. Records that
the old bounded slice dropped (MCQs with no parts, unmapped topics, Pestle-only
subjects) are included; unmapped primary topic is the em-dash code ("Unmapped"
topic row) so they stay reachable in the UI.

Chunking: per subject, records are grouped by (era, paper), sorted
(session desc, tz, paper, q_no, id), and written compact-JSON to
data/<subject>__<era>__<paper>.json. A group serialising over MAX_GROUP_BYTES
is packed sequentially into __part01/__part02... files of at most
MAX_PACK_BYTES each — every emitted file is asserted <= 20 MiB
(Cloudflare Pages per-file limit is 25 MiB).

Assets: chunks carry {kind, key, url?, ref?, for_part?, location?, ...} only —
never asset payloads (no data-URIs, no base64). `for_part` and `location`
(stem/part-label/markscheme) are preserved verbatim from master so the
renderer can place figures. `url` is the relative "../assets/<basename>" when
the referenced file exists in the repo (ROOT/<ref> or ROOT/data/corpus/<ref>),
"/img/<lane>/<basename>" for RevisionHub assets with an OK downloaded row in
data/corpus/revisionhub/assets_manifest.jsonl (original http URL kept in
`remote_url`; data: originals are not re-embedded), the absolute URL for other
remote assets, and absent for missing/embedded assets. `key` is the stable
R2-upload key: "<canonical_lane>:<sha1(sourceRef)[:12]>".
Asset files themselves are NOT copied into site/ (R2 lane maps keys -> files).

Fallback: data/sample-fallback.js carries a bounded slice (best usable
records per subject, <= 5 MiB total) in the same manifest/chunks shape so the
file:// path keeps working offline.

Booklets: {} — searched master/past lanes 2026-12-09: sciences/papers.json
holds only two data-booklet PDF file refs (Physics/Chemistry 2025, no
machine-readable sections), maths papers.json none, languages "booklets" are
reading text booklets, and syllabus-map states Economics has "no standalone
quantitative toolkit". No invented formulas.

Deterministic: fixed sort orders everywhere; reruns produce identical files.
"""
import hashlib
import importlib.util
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent   # ib-questionbank/
SITE = ROOT / "site"
OUT = SITE / "data"
MASTER = ROOT / "data" / "master" / "questions.jsonl"

spec = importlib.util.spec_from_file_location(
    "convert_slice", SITE / "tools" / "convert_slice.py")
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)

spec_tc = importlib.util.spec_from_file_location(
    "topic_codes", SITE / "tools" / "topic_codes.py")
tc = importlib.util.module_from_spec(spec_tc)
spec_tc.loader.exec_module(tc)

MiB = 1024 * 1024
MAX_GROUP_BYTES = 18 * MiB     # split a (subject, era, paper) group above this
MAX_PACK_BYTES = 15 * MiB      # sequential pack target when splitting
CF_MAX_BYTES = 20 * MiB        # hard assert: Cloudflare Pages limit is 25 MiB
FALLBACK_MAX_BYTES = 5 * MiB

LAUNCH_ORDER = ["economics", "maths-aa", "maths-ai", "biology", "chemistry",
                "physics", "bm", "psychology", "french-b", "french-ab"]

# master subject -> (site id, site name, family-for-convert)
SUBJECT_MAP = {
    "Economics": ("economics", "Economics", "economics"),
    "Mathematics AA": ("maths-aa", "Mathematics AA", "maths"),
    "Mathematics AI": ("maths-ai", "Mathematics AI", "maths"),
    "Biology": ("biology", "Biology", "maths"),
    "Chemistry": ("chemistry", "Chemistry", "maths"),
    "Physics": ("physics", "Physics", "maths"),
    "Business Management": ("bm", "Business Management", "economics"),
    "Psychology": ("psychology", "Psychology", "economics"),
    "English A Lang & Lit": ("english-a", "English A", "maths"),
    "English A: Language & Literature": ("english-a", "English A", "maths"),
    "English A: Literature": ("literature", "English A: Literature", "maths"),
    "French B": ("french-b", "French B", "maths"),
    "French ab initio": ("french-ab", "French ab initio", "maths"),
    "Computer Science": ("cs", "Computer Science", "maths"),
    "History": ("history", "History", "maths"),
    "Geography": ("geography", "Geography", "maths"),
    "Environmental Systems and Societies": ("ess",
        "Environmental Systems and Societies", "maths"),
    "Sports Exercise Health Science": ("sports",
        "Sports Exercise & Health Science", "maths"),
    "Design Technology": ("dt", "Design Technology", "maths"),
    "Digital Society": ("digital-society", "Digital Society", "maths"),
}

# Human topic titles consolidated by pipeline/topicfix-merge/consolidate_titles.py
# from the topicfix lanes: {master subject: {code: title}}.  Looked up by
# (subject, code) before the legacy unit-title/code fallbacks in topic_entry.
def _load_topic_titles():
    p = Path(__file__).resolve().parent / "topic_titles.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


TOPIC_TITLES = _load_topic_titles()
TOPIC_TITLES_BY_SID = {}
for _subj, (_sid, _name, _fam) in SUBJECT_MAP.items():
    TOPIC_TITLES_BY_SID.setdefault(_sid, {}).update(TOPIC_TITLES.get(_subj, {}))

TIER_BY_LANE = {"economics": 1, "maths": 1, "sciences": 1, "languages": 1,
                "eco-bm-psych": 1, "qb6": 2, "economics-old": 3,
                "revisionhub": 4, "pestle": 5}
CURRENT_ERAS = {"maths-2021", "sci-2025", "eco-2022", "bm-2024", "psy-2027",
                "eng-2026", "lang2020"}

FALLBACK_CAPS = {"economics": 150, "maths-aa": 80, "maths-ai": 80,
                 "biology": 60, "chemistry": 60, "physics": 60, "bm": 60,
                 "psychology": 60, "french-b": 60, "french-ab": 60,
                 "english-a": 30, "literature": 30, "cs": 30, "history": 40,
                 "geography": 30, "ess": 30, "sports": 30, "dt": 30,
                 "digital-society": 30}

DATA_URI_RE = re.compile(r"data:[A-Za-z0-9.+/-]+;base64,[A-Za-z0-9+/=]+")

asset_stats = Counter()

# --- RevisionHub downloaded-asset index (pipeline RH download lane) ---
RH_DIR = ROOT / "data" / "corpus" / "revisionhub"
RH_ASSETS = RH_DIR / "assets"
RH_OK = {"ok", "data_uri_decoded"}
RH_BY_URL = {}
RH_BY_SHA = {}
try:
    for _line in open(RH_DIR / "assets_manifest.jsonl", encoding="utf-8"):
        if not _line.strip():
            continue
        _row = json.loads(_line)
        if _row.get("url"):
            RH_BY_URL[_row["url"]] = _row
        if _row.get("url_sha256"):
            RH_BY_SHA[_row["url_sha256"]] = _row
except FileNotFoundError:
    pass


def rh_lookup(u):
    """Manifest row for a remote/data URL, or None. Exact URL, then sha256(url)."""
    if not u:
        return None
    row = RH_BY_URL.get(u)
    if row is None:
        row = RH_BY_SHA.get(hashlib.sha256(u.encode("utf-8")).hexdigest())
    return row


def rh_ok_file(row):
    if not row or row.get("status") not in RH_OK:
        return None
    f = row.get("file") or ""
    return f if (RH_ASSETS / f).is_file() else None


def strip_data_uris(text):
    return DATA_URI_RE.sub("[image]", text or "")


def asset_key(lane, source_ref):
    return "%s:%s" % (lane, hashlib.sha1(source_ref.encode("utf-8")).hexdigest()[:12])


def resolve_local(ref):
    """(exists, basename) — repo-root-relative, then data/corpus-relative."""
    cands = [ROOT / ref, ROOT / "data" / "corpus" / ref]
    return any(c.exists() for c in cands), Path(ref).name


def convert_assets(rec):
    lane = rec.get("canonical_lane") or "unknown"
    out = []
    for a in rec.get("assets") or []:
        if not isinstance(a, dict):
            continue
        kind = a.get("kind") or ""
        f = a.get("file")
        u = a.get("url")
        # RevisionHub localised assets: remote/data URLs with a downloaded,
        # OK manifest row rewrite to the R2-hosted local file.
        if isinstance(u, str) and (u.startswith("http") or u.startswith("data:")):
            row = rh_lookup(u)
            fname = rh_ok_file(row)
            if fname:
                entry = {"kind": kind,
                         "key": asset_key("revisionhub", fname),
                         "ref": "data/corpus/revisionhub/assets/" + fname,
                         "url": "/img/revisionhub/" + fname}
                if u.startswith("http"):
                    entry["remote_url"] = u
                    asset_stats["rh_rewritten"] += 1
                else:
                    # data: originals are payloads — never re-embed them in chunks
                    asset_stats["rh_data_rewritten"] += 1
                if a.get("for_part") not in (None, ""):
                    entry["for_part"] = a["for_part"]
                if a.get("location"):
                    entry["location"] = a["location"]
                out.append(entry)
                continue
            if row is not None:
                asset_stats["rh_failed_kept_remote"] += 1
        # Explicit /img/ urls set by merger lanes (visual-fix phase 2):
        # pass through verbatim — the renderer serves /img/... as-is and
        # the lane derived from canonical_lane would 404 for subject-keyed
        # R2 objects (biology/, chemistry/, physics/, maths/, ...).
        if isinstance(u, str) and u.startswith("/img/"):
            entry = {"kind": kind,
                     "key": asset_key(lane, f or u),
                     "ref": f or u,
                     "url": u}
            if a.get("for_part") not in (None, ""):
                entry["for_part"] = a["for_part"]
            if a.get("location"):
                entry["location"] = a["location"]
            asset_stats["explicit_img"] += 1
            out.append(entry)
            continue
        # English visual-text renders (english-visuals lane): R2-hosted at
        # /img/english/<basename>; key lane "english" matches the URL.
        if isinstance(f, str) and f.startswith("data/corpus/english-visuals/"):
            entry = {"kind": kind,
                     "key": asset_key("english", f),
                     "ref": f,
                     "url": "/img/english/" + Path(f).name}
            if a.get("for_part") not in (None, ""):
                entry["for_part"] = a["for_part"]
            if a.get("location"):
                entry["location"] = a["location"]
            asset_stats["english_visuals"] += 1
            out.append(entry)
            continue
        # Listening exam audio clips: R2-hosted at /img/<lane>/<basename>.
        if kind == "audio" and isinstance(f, str) and f and not f.startswith("data:"):
            found, base = resolve_local(f)
            entry = {"kind": "audio",
                     "key": asset_key(lane, f),
                     "ref": f}
            if found:
                entry["url"] = "/img/%s/%s" % (lane, base)
                asset_stats["audio_entries"] += 1
            else:
                asset_stats["missing_entries"] += 1
            if a.get("duration_sec") is not None:
                entry["duration_sec"] = round(float(a["duration_sec"]), 1)
            if a.get("for_part") not in (None, ""):
                entry["for_part"] = a["for_part"]
            if a.get("location"):
                entry["location"] = a["location"]
            out.append(entry)
            continue
        entry = {"kind": kind}
        if isinstance(f, str) and f and not f.startswith("data:"):
            entry["key"] = asset_key(lane, f)
            entry["ref"] = f
            found, base = resolve_local(f)
            if found:
                entry["url"] = "../assets/" + base
                asset_stats["local_entries"] += 1
            else:
                asset_stats["missing_entries"] += 1
        elif isinstance(u, str) and u.startswith("http"):
            entry["key"] = asset_key(lane, u)
            entry["url"] = u
            entry["ref"] = u
            asset_stats["remote_entries"] += 1
        elif a.get("sha256") or (isinstance(u, str) and u.startswith("data:")) \
                or (isinstance(f, str) and f.startswith("data:")) \
                or a.get("bytes_b64") is not None:
            refsrc = a.get("sha256") or ("data-uri:%d" % len(str(u or f or "")))
            entry["key"] = asset_key(lane, str(refsrc))
            entry["embedded"] = True
            if a.get("sha256"):
                entry["sha256"] = a["sha256"]
            asset_stats["embedded_entries"] += 1
        else:
            asset_stats["unresolved_entries"] += 1
            continue
        if a.get("for_part") not in (None, ""):
            entry["for_part"] = a["for_part"]
        if a.get("location"):
            entry["location"] = a["location"]
        out.append(entry)
    return out


def tier_of(rec):
    lane = rec.get("canonical_lane") or ""
    if lane.startswith("predicted"):
        return 6
    base = TIER_BY_LANE.get(lane, 4)
    if lane in ("economics", "maths", "sciences", "languages", "eco-bm-psych") \
            and rec.get("era") not in CURRENT_ERAS:
        return 3
    return base


def scheme_lines(raw):
    return [strip_data_uris(ln) for ln in cs.st.clean_markscheme_lines(raw) if strip_data_uris(ln)]


def convert_record(rec, sid, family):
    q = cs.convert(rec, sid, family)
    lane = rec.get("canonical_lane") or ""
    is_predicted = lane.startswith("predicted") or rec.get("type") == "predicted"

    # data-URI payloads sometimes sit inside stems (RevisionHub <img> HTML).
    q["stem"] = strip_data_uris(q["stem"])
    q["parts"] = [[lab, strip_data_uris(txt), marks,
                   [strip_data_uris(s) for s in scheme]]
                  for lab, txt, marks, scheme in q["parts"]]

    # MCQ / short records whose text lives only in stem_text and whose
    # markscheme is a single whole/answer entry: surface that entry as the
    # one part (text reused from the stem, nothing invented) so the practice
    # page has a working box + markscheme reveal.
    if not q["parts"] and q["stem"]:
        ms = rec.get("markscheme") or {}
        ms_parts = ms.get("parts") if isinstance(ms, dict) else None
        if isinstance(ms_parts, dict) and len(ms_parts) == 1:
            raw = next(iter(ms_parts.values()))
            lines = scheme_lines(raw)
            if lines:
                total = q["total"] if isinstance(q["total"], int) else 1
                q["parts"] = [["(a)", q["stem"], total, lines]]
                q["stem"] = ""

    # UI needs a numeric total (lists render "<total> marks").
    if not isinstance(q["total"], int):
        if rec.get("type") == "mcq":
            q["total"] = 1
        else:
            q["total"] = 0

    if is_predicted:
        q["type"] = "predicted"
        q["typeLabel"] = "Predicted"
        q["prov"] = ("Predicted · " + q["prov"]) if q["prov"] else "Predicted"
    elif sid == "bm":
        q["type"], q["typeLabel"] = "case", "Case study"
    elif sid in ("french-b", "french-ab", "psychology", "cs"):
        q["typeLabel"] = ""   # UI per-subject fallbacks label these
    elif sid != "economics" and rec.get("type") in cs.TYPE_LABEL:
        q["type"] = rec["type"]
        q["typeLabel"] = cs.TYPE_LABEL[rec["type"]]

    q["provenanceType"] = (rec.get("canonical_source") or {}).get("provenance_type", "")
    q["canonicalLane"] = lane
    q["assets"] = convert_assets(rec)
    if rec.get("assets"):
        asset_stats["records_with_assets"] += 1
        cats = set()
        for a in q["assets"]:
            if a.get("embedded"):
                cats.add("embedded")
            elif "url" in a and a["url"].startswith("../assets/"):
                cats.add("local")
            elif "url" in a:
                cats.add("remote")
            elif "ref" in a:
                cats.add("missing")
        for c in cats:
            asset_stats[c + "_records"] += 1
    return q


def raw_title_for(sid, raw_code, subject_name=None):
    title = None
    if subject_name:
        title = TOPIC_TITLES.get(subject_name, {}).get(raw_code)
    if not title:
        title = TOPIC_TITLES_BY_SID.get(sid, {}).get(raw_code)
    if not title:
        # Sibling-sequence derivation (English text-type codes): the
        # lane titles cover e.g. ...review.01 "… — Text 1" but not the
        # renumbered ...review.02; derive it by the same Text-N pattern.
        m = re.match(r"^(.*)\.(\d+)$", raw_code)
        if m:
            base, seq = m.group(1), int(m.group(2))
            pool = TOPIC_TITLES_BY_SID.get(sid, {})
            for sib_seq in range(1, 10):
                if sib_seq == seq:
                    continue
                sib = pool.get("%s.%02d" % (base, sib_seq))
                if sib and re.search(r"Text \d+$", sib):
                    title = re.sub(r"Text \d+$", "Text %d" % seq, sib)
                    break
    return tc.clean_topic_title(title) if title else None


def topic_entry(sid, code, subject_name=None, meta=None):
    if code == "—":
        return {"code": code, "displayCode": code, "title": "Unmapped", "hl": False}
    info = (meta or {}).get(code)
    raw_code = info["raw"] if info else code
    display_code = info["display"] if info else code
    hl_override = info["hl"] if info else None

    if sid == "economics":
        hl = code in cs.ECO_HL_ONLY
        fallback = cs.ECO_TITLES.get(code, "Topic %s" % code)
    elif sid.startswith("maths"):
        m = re.search(r"(?:SL|AHL)\s*([1-5])", code) or re.search(r"([1-5])", code)
        unit = m.group(1) if m else ""
        hl = code.upper().startswith("AHL")
        fallback = cs.MATHS_UNIT_TITLES.get(unit, code)
    else:
        hl = bool(hl_override) if hl_override is not None else False
        fallback = display_code

    title = raw_title_for(sid, raw_code, subject_name) or raw_title_for(sid, code, subject_name)
    return {
        "code": code,
        "displayCode": display_code,
        "title": title or fallback,
        "hl": hl,
    }


def topics_with_counts(sid, questions, subject_name=None, meta=None):
    counts = Counter(q["topic"] for q in questions)
    out = []
    for code in sorted(counts, key=lambda c: (c == "—", c)):
        t = topic_entry(sid, code, subject_name, meta=meta)
        t["total"] = counts[code]
        out.append(t)
    return out


def sanitize(v, fallback):
    s = re.sub(r"[^a-z0-9]+", "-", str(v or "").strip().lower()).strip("-")
    return s or fallback


def qno_key(v):
    s = str(v or "")
    return (0, int(s), "") if s.isdigit() else (1, 0, s)


def sort_records(recs):
    recs = sorted(recs, key=lambda r: str(r.get("id") or ""))
    recs.sort(key=lambda r: (str(r.get("tz") or ""), str(r.get("paper") or ""),
                             qno_key(r.get("q_no"))))
    recs.sort(key=lambda r: str(r.get("session") or ""), reverse=True)
    return recs


def levels_for(recs):
    has_sl = has_hl = False
    for r in recs:
        c = str(r.get("course") or "").upper()
        if "SL" in c:
            has_sl = True
        if "HL" in c:
            has_hl = True
    out = []
    if has_sl:
        out.append("SL")
    if has_hl:
        out.append("HL")
    return out or ["SL", "HL"]


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.json"):
        old.unlink()

    rows = [json.loads(l) for l in MASTER.read_text(encoding="utf-8").splitlines() if l.strip()]
    master_counts = Counter()
    by_sid = defaultdict(list)
    for r in rows:
        mapped = SUBJECT_MAP.get((r.get("subject") or "").strip())
        assert mapped, "unmapped master subject: %r" % r.get("subject")
        sid, name, family = mapped
        by_sid[sid].append(r)
        master_counts[sid] += 1

    order = [s for s in LAUNCH_ORDER if s in by_sid]
    order += sorted((s for s in by_sid if s not in LAUNCH_ORDER),
                    key=lambda s: by_sid[s][0] and SUBJECT_MAP[
                        [k for k, v in SUBJECT_MAP.items() if v[0] == s][0]][1])

    # Pre-scan French multi-item themes so single-text skills show "P2 · List D"
    # while multi-text skills show "P2 · List D (1)", "P2 · List D (2)".
    fr_theme_nums = defaultdict(set)
    for r in rows:
        sid = SUBJECT_MAP[(r.get("subject") or "").strip()][0]
        for raw_c in (r.get("topic_codes") or []):
            m = re.match(r"^fr\.(b|ab)\.(hl|sl)\.p([12])\.(lis|read)\.([A-EX]\d?)\.0*(\d+)$", str(raw_c).strip())
            if m:
                fr_theme_nums[(sid, m.group(1), m.group(2), m.group(3), m.group(4), m.group(5))].add(int(m.group(6)))
    fr_multi_keys = {k for k, nums in fr_theme_nums.items() if len(nums) > 1}

    manifest_subjects = []
    topic_aliases = {}
    topic_meta_by_sid = {}
    subject_name_by_sid = {}
    chunk_inventory = []          # (sid, file, questions, bytes)
    fallback_chunks = {}
    fallback_meta = {}

    for sid in order:
        name = SUBJECT_MAP[[k for k, v in SUBJECT_MAP.items() if v[0] == sid][0]][1]
        family = SUBJECT_MAP[[k for k, v in SUBJECT_MAP.items() if v[0] == sid][0]][2]
        recs = by_sid[sid]
        levels = levels_for(recs)
        topic_meta = {}
        sid_aliases = {}

        # group by (era, paper); era desc, paper asc
        groups = defaultdict(list)
        for r in recs:
            groups[(r.get("era") or "", str(r.get("paper") or ""))].append(r)
        group_keys = sorted(groups.keys(), key=lambda k: k[1])
        group_keys.sort(key=lambda k: k[0], reverse=True)

        # convert in final merged order (assigns dup-id suffixes deterministically)
        converted = {}   # id(rec) -> q  (records are dicts; use index)
        ordered_pairs = []   # (group_key, rec, q)
        seen_ids = Counter()
        for gk in group_keys:
            for r in sort_records(groups[gk]):
                q = convert_record(r, sid, family)
                norm_codes = []
                for raw_c in q.get("topicCodes") or []:
                    clean_c, disp_c, hl_ov = tc.normalize_topic_code(sid, raw_c, fr_multi_keys)
                    if clean_c not in topic_meta:
                        topic_meta[clean_c] = {"raw": raw_c, "display": disp_c, "hl": hl_ov}
                    if clean_c != raw_c:
                        sid_aliases[raw_c] = clean_c
                    if clean_c not in norm_codes:
                        norm_codes.append(clean_c)
                if norm_codes:
                    q["topicCodes"] = norm_codes
                    q["topic"] = norm_codes[0]
                elif q.get("topic") and q["topic"] != "—":
                    clean_c, disp_c, hl_ov = tc.normalize_topic_code(sid, q["topic"], fr_multi_keys)
                    if clean_c not in topic_meta:
                        topic_meta[clean_c] = {"raw": q["topic"], "display": disp_c, "hl": hl_ov}
                    if clean_c != q["topic"]:
                        sid_aliases[q["topic"]] = clean_c
                    q["topic"] = clean_c
                seen_ids[q["id"]] += 1
                if seen_ids[q["id"]] > 1:
                    q["id"] = "%s__dup%d" % (q["id"], seen_ids[q["id"]])
                ordered_pairs.append((gk, r, q))
                converted[id(r)] = q

        if sid_aliases:
            topic_aliases[sid] = dict(sorted(sid_aliases.items()))
        topic_meta_by_sid[sid] = topic_meta
        subject_name_by_sid[sid] = name

        all_qs = [q for _, _, q in ordered_pairs]
        assert len(all_qs) == master_counts[sid], (sid, len(all_qs), master_counts[sid])

        subj_chunks = []
        gi = 0
        while gi < len(group_keys):
            gk = group_keys[gi]
            gi += 1
            gqs = [q for (g, _, q) in ordered_pairs if g == gk]
            era_s = sanitize(gk[0], "noera")
            paper_s = sanitize(gk[1], "nopaper")
            base = "%s__%s__%s" % (sid, era_s, paper_s)

            def make_chunk(qs):
                return {"subject": sid, "name": name, "levels": levels,
                        "era": gk[0] or "", "paper": gk[1],
                        "topics": topics_with_counts(sid, qs, name, meta=topic_meta), "questions": qs}

            whole = make_chunk(gqs)
            whole_bytes = len(dump(whole).encode("utf-8"))
            if whole_bytes <= MAX_GROUP_BYTES:
                pieces = [(base + ".json", whole)]
            else:
                pieces = []
                pack, pack_bytes, n = [], 0, 0
                for q in gqs:
                    qb = len(dump(q).encode("utf-8")) + 1
                    if pack and pack_bytes + qb > MAX_PACK_BYTES:
                        n += 1
                        pieces.append(("%s__part%02d.json" % (base, n), make_chunk(pack)))
                        pack, pack_bytes = [], 0
                    pack.append(q)
                    pack_bytes += qb
                if pack:
                    n += 1
                    pieces.append(("%s__part%02d.json" % (base, n), make_chunk(pack)))

            for fname, chunk in pieces:
                text = dump(chunk)
                nbytes = len(text.encode("utf-8"))
                assert nbytes <= CF_MAX_BYTES, (fname, nbytes)
                (OUT / fname).write_text(text, encoding="utf-8")
                subj_chunks.append({"file": "data/" + fname,
                                    "questions": len(chunk["questions"]),
                                    "era": gk[0] or "", "paper": gk[1],
                                    "bytes": nbytes})
                chunk_inventory.append((sid, fname, len(chunk["questions"]), nbytes))

        manifest_subjects.append({
            "id": sid, "name": name, "levels": levels,
            "questions": len(all_qs),
            "topics": topics_with_counts(sid, all_qs, name, meta=topic_meta),
            "chunks": subj_chunks,
        })

        # ---- bounded fallback slice (file://) ----
        cands = []
        for _, r, q in ordered_pairs:
            if q["parts"] and any(p[3] for p in q["parts"]) and (
                    len(q["stem"]) >= 40 or len(q["parts"][0][1]) >= 40):
                cands.append((r, q))
        cands.sort(key=lambda rq: str(rq[1]["id"]))
        cands.sort(key=lambda rq: (str(rq[0].get("session") or ""),), reverse=True)
        cands.sort(key=lambda rq: tier_of(rq[0]))
        picked = [q for _, q in cands[:FALLBACK_CAPS.get(sid, 30)]]
        if picked:
            fallback_meta[sid] = {"name": name, "levels": levels}
            fallback_chunks[sid] = {"subject": sid, "name": name,
                                    "levels": levels,
                                    "topics": topics_with_counts(sid, picked, name, meta=topic_meta),
                                    "questions": picked}

    manifest = {"version": 2, "generatedBy": "site/tools/convert_master.py",
                "subjects": manifest_subjects, "booklets": {},
                "topicAliases": topic_aliases}
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")

    # fallback payload; trim deterministically until <= 5 MiB
    def fallback_payload():
        fb_manifest = {"version": 2, "generatedBy": "site/tools/convert_master.py (fallback slice)",
                       "subjects": [{"id": s["id"], "name": s["name"],
                                     "levels": s["levels"],
                                     "questions": len(fallback_chunks[s["id"]]["questions"]),
                                     "topics": fallback_chunks[s["id"]]["topics"],
                                     "chunks": []}
                                    for s in manifest_subjects
                                    if s["id"] in fallback_chunks],
                       "booklets": {},
                       "topicAliases": topic_aliases}
        return {"manifest": fb_manifest, "chunks": fallback_chunks, "booklets": {}}

    while True:
        text = "window.QB_DATA = " + json.dumps(fallback_payload(), ensure_ascii=False,
                                                separators=(",", ":")) + ";\n"
        if len(text.encode("utf-8")) <= FALLBACK_MAX_BYTES:
            break
        # drop the last question of the largest fallback chunk (launch order tiebreak)
        victim = max(fallback_chunks,
                     key=lambda s: (len(fallback_chunks[s]["questions"]),
                                    -manifest_subjects[[x["id"] for x in manifest_subjects].index(s)] if False else 0))
        qs = fallback_chunks[victim]["questions"]
        qs.pop()
        if qs:
            fallback_chunks[victim]["topics"] = topics_with_counts(
                victim, qs, subject_name_by_sid.get(victim), meta=topic_meta_by_sid.get(victim))
        else:
            del fallback_chunks[victim]
    (OUT / "sample-fallback.js").write_text(text, encoding="utf-8")

    total_bytes = sum(b for _, _, _, b in chunk_inventory)
    print("CHUNKS subject files questions bytes")
    cur = None
    for sid, fname, nq, nb in chunk_inventory:
        if sid != cur:
            cur = sid
            print("SUBJECT %s files=%d questions=%d manifest_questions=%d master=%d" % (
                sid, sum(1 for x in chunk_inventory if x[0] == sid),
                sum(x[2] for x in chunk_inventory if x[0] == sid),
                [s["questions"] for s in manifest_subjects if s["id"] == sid][0],
                master_counts[sid]))
        print("  %s %d %d" % (fname, nq, nb))
    print("TOTAL chunks=%d questions=%d bytes=%d (%.1f MiB)" % (
        len(chunk_inventory), sum(x[2] for x in chunk_inventory), total_bytes,
        total_bytes / MiB))
    print("max chunk bytes=%d (limit %d)" % (max(b for *h, b in chunk_inventory), CF_MAX_BYTES))
    print("fallback.js bytes=%d questions=%s" % (
        len(text.encode("utf-8")),
        {s: len(c["questions"]) for s, c in fallback_chunks.items()}))
    print("ASSETS " + json.dumps(dict(sorted(asset_stats.items())), sort_keys=True))
    print("subjects order:", ", ".join(s["id"] for s in manifest_subjects))
    return 0


if __name__ == "__main__":
    sys.exit(main())
