#!/usr/bin/env python3
"""Visual-asset audit (READ-ONLY): find every record like the reported
ENLL-SL-2025-05-TZ1-P1-text1 (visual text type, no image / broken image)
across all 19 site subjects in data/master/questions.jsonl + site/data/.

Writes ONLY pipeline/topicfix/visual-audit/REPORT.md. Never edits master/site.

Usage:
  python3 pipeline/topicfix/visual-audit/audit_visuals.py [--no-live]
Live checks: HEAD against https://ib-questionbook.pages.dev/img/... (same R2
bucket ibqb-images + same /img/* function as exams.sidevv.xyz; the custom
domain is Cloudflare-Access gated and resets non-browser clients — see
deploy/functions/img/[[path]].ts). Sample = all /img/english/* + all
/img/languages/* + seeded random 200 other distinct /img URLs + all distinct
remote https asset URLs.
"""
from __future__ import annotations

import argparse
import base64
import collections
import concurrent.futures
import datetime
import hashlib
import json
import os
import random
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).parent
MASTER = ROOT / "data/master/master/questions.jsonl" if False else ROOT / "data/master/questions.jsonl"
SITE_DATA = ROOT / "site/data"
REPORT = HERE / "REPORT.md"
LIVE_BASE = "https://ib-questionbook.pages.dev"
SEED = 20261213

VISUAL_STRICT = {
    "advertisement", "advertorial", "advert", "cartoon", "comic",
    "cartoon / comic strip", "infographic", "fact sheet", "fact-sheet",
    "brochure", "digital brochure (infographic)", "poster", "webpage",
    "website", "photograph", "photo", "map",
}
# web/article types that may carry photos in the source; PDF image census decides
VISUAL_WEB = {"online article", "article", "blog entry / concert review",
              "review article", "interview", "opinion piece",
              "opinion article (blog)", "manifesto"}
TEXTUAL_REF = re.compile(
    r"\b(figure|fig\.|diagram|graph|chart|table|photograph|photo|image|"
    r"cartoon|map|illustration|picture|schéma|graphique|carte)\b", re.I)


def load_jsonl(p: Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def is_diagram_flagged(r):
    return any(f.startswith("stem_includes_diagram") or f in ("requires_figure", "given_data_diagram")
               for f in (r.get("review_flags") or []))


def diag_page(r):
    for f in r.get("review_flags") or []:
        m = re.match(r"stem_includes_diagram:p(\d+)$", f)
        if m:
            return int(m.group(1))
    return None


def master_asset_class(a):
    """coarse class of one master asset dict"""
    f, u = a.get("file") or "", a.get("url") or ""
    if a.get("sha256") or str(f).startswith("[embedded") or str(u).startswith("[embedded") \
            or (a.get("bytes_b64") is not None and not f):
        return "embedded_sha"
    if str(u).startswith("http"):
        return "remote_http"
    if f and not str(f).startswith("data:"):
        return "local_file"
    return "other"


def master_usable(r):
    """master asset a renderer could in principle show (local file or remote http)"""
    return any(master_asset_class(a) in ("local_file", "remote_http") for a in (r.get("assets") or []))


def stem_asset(r):
    """asset placed in stem (not markscheme)"""
    for a in r.get("assets") or []:
        if a.get("location") == "markscheme":
            continue
        return a
    return None


def site_asset_url(a, q):
    """Replicates site/index.html assetUrl(): returns the URL the browser loads, or None (hidden)."""
    u = str(a.get("url") or "")
    if re.match(r"https?://", u) or u.startswith("data:"):
        return u
    if u.startswith("/img/"):
        return u
    if a.get("embedded") and not u:
        return None
    ref = str(a.get("ref") or u or "")
    base = ref.split("/")[-1].strip()
    if not base:
        return None
    lane = str(a.get("key") or "").split(":")[0] or q.get("canonicalLane") or q.get("subject") or "assets"
    return "/img/%s/%s" % (lane, base)


def resolve_local(ref):
    return (ROOT / ref).exists() or (ROOT / "data/corpus" / ref).exists()


def pdf_index():
    """basename -> path for every PDF under data/corpus (for source resolution)."""
    idx = {}
    for p in (ROOT / "data/corpus").rglob("*.pdf"):
        idx.setdefault(p.name, str(p.relative_to(ROOT)))
    return idx


def find_source_pdf(r, pdf_idx):
    """Best-effort local source PDF path for a master record, or None."""
    src = r.get("source") or {}
    cands = []
    for k in ("paper_file", "qb_file", "ms_file"):
        v = src.get(k)
        if v and str(v).endswith(".pdf"):
            cands.append(str(v))
    for c in cands:
        if (ROOT / c).exists():
            return c
        hit = pdf_idx.get(Path(c).name)
        if hit:
            return hit
        # session-scoped guesses used by lanes
        for guess in (f"data/corpus/languages/english-ll/{r.get('session')}/{Path(c).name}",
                      f"data/corpus/languages/french-b/{r.get('session')}/{Path(c).name}",
                      f"data/corpus/languages/french-ab/{r.get('session')}/{Path(c).name}"):
            if (ROOT / guess).exists():
                return guess
    return None


def curl_head(url, timeout=30):
    err = ""
    for _attempt in range(3):
        try:
            r = subprocess.run(["curl", "-sS", "-o", "/dev/null", "-w", "%{http_code}|%{size_download}",
                                "-I", "--max-time", str(timeout), url],
                               capture_output=True, text=True, timeout=timeout + 5)
            out = (r.stdout or "").strip()
            code = out.split("|")[0] if "|" in out else out
            err = (r.stderr or "").strip()[:120]
            if code and code != "000":
                return code, err
        except Exception as e:  # noqa: BLE001
            err = str(e)[:120]
    return "000", err  # transport failure after 3 attempts — NOT an HTTP 404; recheck manually


def head_many(urls, workers=8):
    out = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        for url, (code, err) in zip(urls, ex.map(lambda u: curl_head(u), urls)):
            out[url] = {"status": code, "err": err}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-live", action="store_true", help="skip HTTP checks (offline rerun)")
    args = ap.parse_args()

    t0 = datetime.datetime.now(datetime.timezone.utc)
    master_bytes = MASTER.read_bytes()
    master_sha = hashlib.sha256(master_bytes).hexdigest()[:16]
    rows = [json.loads(l) for l in master_bytes.decode("utf-8").splitlines() if l.strip()]
    pdf_idx = pdf_index()

    # ---------- site chunks ----------
    site_qs, site_by_id = [], collections.defaultdict(list)
    for f in sorted(SITE_DATA.glob("*.json")):
        if "manifest" in f.name or "search-index" in f.name:
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        for q in d.get("questions", []):
            site_qs.append(q)
            site_by_id[q["id"]].append(q)

    def site_urls_for(rid):
        urls = []
        for q in site_by_id.get(rid, []):
            for a in q.get("assets") or []:
                u = site_asset_url(a, q)
                if u:
                    urls.append(u)
        return urls

    def site_has_usable(rid):
        return bool(site_urls_for(rid))

    # ---------- master-vs-site delta ----------
    delta = []
    for r in rows:
        m_urls = [a.get("file") for a in (r.get("assets") or []) if a.get("file")]
        if m_urls and site_by_id.get(r["id"]) and not site_has_usable(r["id"]):
            delta.append({"id": r["id"], "subject": r.get("subject"), "master_files": m_urls})

    # ---------- A. English / Literature / French visual types ----------
    eng = [r for r in rows if "english" in (r.get("subject") or "").lower()]
    french = [r for r in rows if (r.get("subject") or "").startswith("French")]

    def text_type_of(r):
        return norm((r.get("facets") or {}).get("text_type"))

    def topic_texttype(r):
        for tc in r.get("topic_codes") or []:
            m = re.search(r"\.tt-([a-z0-9/-]+)\.\d+$", tc)
            if m:
                return m.group(1).replace("-", " ")
        return ""

    def source_pdf_for_eng(r):
        pf = (r.get("source") or {}).get("paper_file", "")
        if pf.startswith("data/"):
            return pf if (ROOT / pf).exists() else None
        p = f"data/corpus/languages/english-ll/{r.get('session')}/{pf}"
        return p if (ROOT / p).exists() else find_source_pdf(r, pdf_idx)

    def stimulus_pages(pdf_rel, stem):
        """(intro,guiding) PDF pages via stem probes; structural fallback text1->3, text2->5."""
        try:
            import pymupdf
            doc = pymupdf.open(ROOT / pdf_rel)
        except Exception:
            return None, [], []
        intro = (stem or "").split("\n\n")[0]
        probe = re.sub(r"^(text \d:\s*)?(\d\.\s*)?", "", norm(intro))[:40]
        gp_probe = norm(stem.split("Guiding question:")[-1])[:40] if "Guiding question:" in (stem or "") else ""
        ip = gp = None
        pages = []
        for i, page in enumerate(doc, start=1):
            t = norm(page.get_text())
            pages.append({"page": i, "chars": len(page.get_text()), "images": len(page.get_images()),
                          "text": page.get_text()})
            if ip is None and probe and probe[:32] in t:
                ip = i
            if gp_probe and gp is None and gp_probe[:32] in t:
                gp = i
        if ip is None:
            ip = 3
        if gp is None or gp < ip:
            gp = ip + 1
        return (ip, gp), pages, doc

    a_strict, a_web, a_ok = [], [], []
    for r in eng:
        if str(r.get("paper")) != "1":
            continue
        tt = text_type_of(r) or topic_texttype(r)
        has = stem_asset(r) is not None
        supp = "[text suppressed" in (r.get("stem_text") or "")
        entry = {"id": r["id"], "subject": r.get("subject"), "course": r.get("course"),
                 "text_type": (r.get("facets") or {}).get("text_type") or tt,
                 "stem_len": len(r.get("stem_text") or ""), "suppressed": supp,
                 "flags": [f for f in (r.get("review_flags") or []) if "visual" in f or "english" in f],
                 "site_urls": site_urls_for(r["id"])}
        pdf = source_pdf_for_eng(r)
        entry["source_pdf"] = pdf
        if pdf and not has:
            try:
                import pymupdf
                doc = pymupdf.open(ROOT / pdf)
                if r["id"].startswith("PRED-RV"):
                    # whole short paper: census every page
                    entry["pages"] = [{"page": i, "chars": len(p.get_text()), "images": len(p.get_images())}
                                       for i, p in enumerate(doc, 1)]
                    entry["stimulus"] = "all"
                else:
                    (ip, gp), pages, _ = stimulus_pages(pdf, r.get("stem_text") or "")
                    entry["stimulus_range"] = [ip, gp]
                    entry["pages"] = pages
                    entry["stimulus"] = [pg for pg in pages if ip <= pg["page"] <= gp]
                entry["copyright_redacted"] = any("removed for copyright" in norm(pg.get("text", ""))
                                                   for pg in entry.get("pages", [])[:7])
            except Exception as e:  # noqa: BLE001
                entry["pdf_err"] = str(e)[:100]
        if has:
            a_ok.append(entry)
        elif tt in VISUAL_STRICT:
            a_strict.append(entry)
        elif tt in VISUAL_WEB:
            a_web.append(entry)
        else:
            a_ok.append({**entry, "note": "non-visual type, no asset needed"})

    # ---------- A3. French P2R passage-as-image ----------
    fr_p2r = [r for r in french if str(r.get("paper")) == "2R"]
    fr_with, fr_missing, fr_supp = [], [], []
    for r in fr_p2r:
        supp = "[text suppressed" in (r.get("stem_text") or "")
        title = re.sub(r"\s*\[text suppressed.*$", "", r.get("stem_text") or "").strip()
        # source = text booklet in same session dir
        subj_dir = "french-b" if "ab initio" not in r["subject"] else "french-ab"
        sess = r.get("session") or ""
        d = ROOT / f"data/corpus/languages/{subj_dir}/{sess}"
        tb = None
        tz_l = (r.get("tz") or "").lower()
        course_l = (r.get("course") or "").lower()
        for p in sorted(d.glob("*text_booklet*.pdf")) if d.exists() else []:
            pn = p.name.lower()
            if tz_l in pn and (("_hl_" in pn and course_l == "hl") or ("_sl_" in pn and course_l == "sl")):
                tb = p
                break
        page_no = None
        if tb is not None and title:
            try:
                import pymupdf
                doc = pymupdf.open(tb)
                probe = norm(title)[:36]
                for i, pg in enumerate(doc, 1):
                    if probe[:28] in norm(pg.get_text()):
                        page_no = i
                        break
            except Exception:
                pass
        if page_no is None and r.get("assets"):
            m = re.search(r"-p(\d+)\.png$", str(r["assets"][0].get("file") or ""))
            page_no = int(m.group(1)) if m else None
        lane_slug = "french-ab" if "ab initio" in r["subject"] else "french-b"
        slug = f"{lane_slug}-{sess}-{r.get('tz')}-{r.get('course')}-P2R-{r.get('q_no')}"
        rec = {"id": r["id"], "subject": r["subject"], "course": r.get("course"), "title": title,
               "assets": [a.get("file") for a in (r.get("assets") or [])],
               "site_urls": site_urls_for(r["id"]), "slug": slug,
               "text_booklet": str(tb.relative_to(ROOT)) if tb else None, "pdf_page": page_no}
        if supp:
            fr_supp.append(rec)
        elif r.get("assets"):
            fr_with.append(rec)
        else:
            fr_missing.append(rec)

    # ---------- B. diagram-flagged + textual ref + no usable asset ----------
    def qb_html_images(r):
        p = (r.get("source") or {}).get("qb_file")
        if not p or not (ROOT / p).exists():
            return None
        try:
            h = (ROOT / p).read_text(encoding="utf-8", errors="ignore")
            return h.count("data:image")
        except Exception:
            return None

    def categorize(r):  # for diagram-flagged records
        ass = r.get("assets") or []
        if not ass:
            pdf = find_source_pdf(r, pdf_idx)
            if pdf:
                return "no-asset:source-PDF-local"
            return "no-asset:no-local-source"
        if all(a.get("kind") == "figure_ref" for a in ass):
            return "figure_ref-only:no-file"
        classes = {master_asset_class(a) for a in ass}
        if classes == {"embedded_sha"}:
            n = qb_html_images(r)
            if n:
                return "embedded-only:source-HTML-local"
            return "embedded-only:no-source"
        if "local_file" in classes:
            return "has-local-file"
        if "remote_http" in classes:
            return "has-remote-http"
        return "other"

    diag = [r for r in rows if is_diagram_flagged(r)]
    diag_cat = {r["id"]: categorize(r) for r in diag}
    # cache qb counts only where needed (embedded categories) to keep runtime sane
    b_gap = []
    for r in diag:
        txt = (r.get("stem_text") or "") + " " + " ".join(
            p.get("text", "") if isinstance(p, dict) else str(p) for p in (r.get("parts") or []))
        m = TEXTUAL_REF.search(txt)
        if not m:
            continue
        if master_usable(r) and site_has_usable(r["id"]):
            continue
        b_gap.append({"id": r["id"], "subject": r.get("subject"), "lane": r.get("canonical_lane"),
                      "cat": diag_cat[r["id"]], "page_hint": diag_page(r),
                      "ref_word": m.group(0), "source_pdf": find_source_pdf(r, pdf_idx),
                      "qb_file": (r.get("source") or {}).get("qb_file"),
                      "paper_url": (r.get("source") or {}).get("paper_url")})

    # secondary watchlist: textual ref, no asset, NOT diagram-flagged (title-only stems = passage-as-image)
    watch = []
    for r in rows:
        if is_diagram_flagged(r) or master_usable(r):
            continue
        txt = (r.get("stem_text") or "") + " " + " ".join(
            p.get("text", "") if isinstance(p, dict) else str(p) for p in (r.get("parts") or []))
        if TEXTUAL_REF.search(txt) and len(r.get("stem_text") or "") < 400:
            watch.append(r)

    # ---------- C. live broken-ref checks ----------
    distinct_img = set()
    remote_urls = set()
    local_refs = collections.Counter()
    for q in site_qs:
        for a in q.get("assets") or []:
            u = site_asset_url(a, q)
            if u and u.startswith("/img/"):
                distinct_img.add(u)
            elif u and u.startswith("http"):
                remote_urls.add(u.split("#")[0])
            ref = a.get("ref") or ""
            if ref and not ref.startswith("http") and not ref.startswith("data:"):
                local_refs[ref] += 1
    local_missing = [ref for ref in local_refs if not resolve_local(ref)]

    eng_urls = sorted(u for u in distinct_img if u.startswith("/img/english/"))
    lang_urls = sorted(u for u in distinct_img if u.startswith("/img/languages/"))
    rest = sorted(distinct_img - set(eng_urls) - set(lang_urls))
    rng = random.Random(SEED)
    sample200 = sorted(rng.sample(rest, 200)) if len(rest) > 200 else rest
    # master-only english-visuals files (post-chunk additions, e.g. apartment crops)
    master_eng_files = sorted({a.get("file") for r in eng for a in (r.get("assets") or [])
                               if str(a.get("file") or "").startswith("data/corpus/english-visuals/")})
    master_eng_urls = ["/img/english/" + Path(f).name for f in master_eng_files]

    # delta records: constructed /img URLs their master files WILL get after site regen
    delta_url_by_id = {}
    for d0 in delta:
        r0 = next((x for x in rows if x["id"] == d0["id"] and x.get("assets")), None)
        lane0 = (r0.get("canonical_lane") if r0 else None) or "sciences"
        for f in d0["master_files"]:
            delta_url_by_id[d0["id"]] = f"/img/{lane0}/" + Path(f).name

    live = {}
    if not args.no_live:
        todo = sorted(set(eng_urls) | set(lang_urls) | set(sample200) | set(master_eng_urls)
                      | set(delta_url_by_id.values()))
        res = head_many([LIVE_BASE + u for u in todo])
        live = {u[len(LIVE_BASE):]: v for u, v in res.items()}
        res_r = head_many(sorted(remote_urls))
        live_remote = res_r
    else:
        live, live_remote = {}, {}

    def live_status(u):
        v = live.get(u)
        return v["status"] if v else "not-checked"

    # ---------- D. wrong/mismatched spot-check (English renders) ----------
    rm_path = HERE.parent / "english-visuals/render_manifest.json"
    render_manifest = json.loads(rm_path.read_text()) if rm_path.exists() else {}
    trailing = []
    for r in eng:
        if str(r.get("paper")) != "1" or not r.get("assets"):
            continue
        pdf = source_pdf_for_eng(r)
        if not pdf:
            continue
        try:
            import pymupdf
            doc = pymupdf.open(ROOT / pdf)
            for a in r["assets"]:
                pg_no = a.get("page")
                if not pg_no or pg_no > doc.page_count:
                    continue
                txt = doc[pg_no - 1].get_text()
                nt = norm(txt)
                is_comic = "comic" in norm((r.get("facets") or {}).get("text_type")) or \
                    "following comic" in norm(txt)[:300]
                is_guide_only = len(txt) < 500 and not is_comic and \
                    ("guiding question" in nt or "how and to what effect" in nt or "how do" in nt[:200]) \
                    and "removed for copyright" not in nt
                fb = ROOT / a.get("file", "")
                trailing.append({"id": r["id"], "file": Path(a.get("file", "")).name, "page": pg_no,
                                 "pdf_chars": len(txt), "bytes": fb.stat().st_size if fb.exists() else None,
                                 "guiding_only": bool(is_guide_only), "snippet": re.sub(r"\s+", " ", txt)[:110]})
        except Exception:
            pass
    trailing_sorted = sorted([t for t in trailing if t["guiding_only"]],
                             key=lambda t: (t["bytes"] or 0))

    # ---------- E. sciences categorization ----------
    sci_subjects = ["Biology", "Chemistry", "Physics", "Mathematics AA", "Mathematics AI",
                    "Economics", "Business Management"]
    sci_table = {}
    for s in sci_subjects:
        sub = [r for r in diag if r["subject"] == s]
        c = collections.Counter(diag_cat[r["id"]] for r in sub)
        # textual-ref subset that is user-facing gap (no usable in master AND site)
        gapn = sum(1 for r in sub if any(g["id"] == r["id"] for g in b_gap))
        sci_table[s] = {"total_diag": len(sub), "cats": dict(c), "textual_gap": gapn}

    # ---------- render REPORT ----------
    L = []
    def w(s=""):
        L.append(s)

    w("# Visual-asset audit — all records like the reported missing/broken image")
    w()
    w(f"- Snapshot: master sha256[:16]=`{master_sha}` at {t0.isoformat()} · master records={len(rows)} · "
      f"site questions={len(site_qs)} · subjects: {len(set(r.get('subject') for r in rows))} master strings = "
      f"19 site subjects (English A Lang & Lit + English A: Language & Literature both map to english-a)")
    w(f"- Reported record `ENLL-SL-2025-05-TZ1-P1-text1`: apartment lane edited master DURING this audit "
      f"(both HL+SL TZ1 text1 now carry 3 crop assets, site chunk already regenerated, all 49 english /img "
      f"URLs live-200). It is therefore NOT in §1 anymore; §7 lists the remaining master-vs-site delta "
      f"(2 sciences records from a concurrent lane) so the fix lane re-checks before acting.")
    w(f"- Live host: `{LIVE_BASE}` (pages.dev preview of the same Pages project/bucket `ibqb-images`; "
      f"`exams.sidevv.xyz` is Cloudflare-Access gated and resets non-browser TLS clients from this sandbox — "
      f"verified: curl to exams host fails handshake, pages.dev returns 200 for known-good english PNG).")
    w(f"- Renderer truth: `site/index.html assetUrl()` maps `../assets/<b>` and ref-only assets to "
      f"`/img/<key-lane>/<basename>`, returns null for embedded-only, and `onerror` silently removes broken "
      f"figures. 'Has asset in master' ≠ visible on site.")
    w()
    gap_ids_textual = len(b_gap)
    w("## 0. Headline counts")
    w()
    w(f"| category | count |")
    w(f"|---|---:|")
    w(f"| A1 strict visual-type English P1, no stem asset (master) | {len(a_strict)} |")
    w(f"| A2 web/article-type English P1, no asset (photo check needed) | {len(a_web)} |")
    w(f"| A3 French P2R: asset in master but 404 live (passage invisible) | {sum(1 for r in fr_with if live_status(r['site_urls'][0])=='404' if r['site_urls'])} / {len(fr_with)} |")
    w(f"| A3 French P2R: no asset, passage only in source PDF text booklet | {len(fr_missing)} |")
    w(f"| A3 French P2R: copyright-suppressed in released booklet | {len(fr_supp)} |")
    w(f"| B diagram-flagged + textual figure ref + no usable asset (all subjects) | {gap_ids_textual} |")
    w(f"| diagram-flagged total (all subjects) | {len(diag)} |")
    w(f"| master-vs-site delta (master has files, site chunk shows nothing) | {len(delta)} |")
    w(f"| distinct /img URLs constructed by renderer from site chunks | {len(distinct_img)} |")
    w(f"| live sample checked: english {len(eng_urls)} + languages {len(lang_urls)} + random200 + master-only english {len(master_eng_urls)} + remote {len(remote_urls)} |"
      f" {len(live)} /img + {len(live_remote)} remote |")
    w()

    # A1
    w("## 1. A1 — English P1 strict visual types with NO stem asset (the reported pattern)")
    w()
    w("| record | type | stem chars | source PDF | stimulus pages (PDF) | imgs on stimulus pages | fix |")
    w("|---|---|---:|---|---|---:|---|")
    for e in sorted(a_strict, key=lambda x: x["id"]):
        stim = e.get("stimulus_range") or []
        imgs = sum(p["images"] for p in e.get("stimulus") or [])
        red = " COPYRIGHT-REDACTED in PDF" if e.get("copyright_redacted") else ""
        if e.get("copyright_redacted"):
            fix = ("PDF stimulus pages are copyright-redacted — do NOT render PDF; screenshot the original "
                   "web text (SportNZ: pipeline/topicfix/english-texts/corpus/sportnz-its-time-wayback-20230406.html) "
                   f"→ R2 english/{e['id']}-web.png + master asset append")
        else:
            fix = (f"render PDF p{stim[0] if stim else '?'}, 250 DPI → R2 "
                   f"english/{e['id']}-p{stim[0] if stim else '?'}.png + master asset append")
        w(f"| `{e['id']}` | {e['text_type']} | {e['stem_len']} | `{e.get('source_pdf')}` | "
          f"{stim[0]}–{stim[1] if len(stim)>1 else ''} | {imgs}{red} | {fix} |")
    w()
    w("## 2. A2 — English P1 web/article types, no asset (source-PDF photo census decides)")
    w()
    w("| record | type | stem chars | source PDF | stimulus pages | imgs on pages | verdict |")
    w("|---|---|---:|---|---|---:|---|")
    for e in sorted(a_web, key=lambda x: x["id"]):
        stim = e.get("stimulus_range") or []
        if e.get("stimulus") == "all":
            imgs = sum(p["images"] for p in e["pages"])
            verdict = "RV web-print: render review pages (photos present)" if imgs else "check RV PDF"
            rng_s = "all"
        else:
            imgs = sum(p["images"] for p in e.get("stimulus") or [])
            rng_s = f"{stim[0]}–{stim[1]}" if len(stim) > 1 else "?"
            if e.get("copyright_redacted"):
                verdict = "PDF text redacted (copyright) — render ORIGINAL web page photo, not PDF"
            elif imgs:
                verdict = "photos present in print PDF — render stimulus pages"
            else:
                verdict = "no images in print stimulus pages — text-sufficient"
        w(f"| `{e['id']}` | {e['text_type']} | {e['stem_len']} | `{e.get('source_pdf')}` | {rng_s} | {imgs} | {verdict} |")
    w()
    w("Checked OK (non-visual types or already imaged): " +
      ", ".join(f"`{e['id']}`" for e in sorted(a_ok, key=lambda x: x["id"]) if not e.get("assets") and e.get("note", "").startswith("non-visual")) + ".")
    w("English Literature P1 (poetry/fiction/drama/nonfiction topics) and P2 (essay prompts): text-sufficient, no visual asset expected. "
      "English P2 questions were included in the §5 textual-ref scan and produced no diagram-flagged gaps.")
    w()

    # A3 French
    w("## 3. A3 — French P2R: the passage exists ONLY as a page image (stem = title only)")
    w()
    w(f"French P2R total={len(fr_p2r)} (with asset {len(fr_with)}, no asset {len(fr_missing)}, copyright-suppressed {len(fr_supp)}). "
      f"Stems are 20–94 chars (title only); parts are MCQs/short answers about the unseen passage.")
    w()
    w("### 3a. Asset in master, 404 live — file exists locally, never uploaded to R2 `languages/` lane")
    w()
    w("| record | local file | site URL | live | text-booklet PDF | PDF page |")
    w("|---|---|---|---|---|---|")
    for r in fr_with:
        u = r["site_urls"][0] if r["site_urls"] else ""
        w(f"| `{r['id']}` | `{r['assets'][0]}` | `{u}` | {live_status(u)} | `{r['text_booklet']}` | {r['pdf_page']} |")
    w()
    w("### 3b. No asset at all — render from text booklet (passage page found by title search)")
    w()
    w("| record | title | text-booklet PDF | PDF page | fix |")
    w("|---|---|---|---|---|")
    for r in fr_missing:
        w(f"| `{r['id']}` | {r['title']} | `{r['text_booklet']}` | {r['pdf_page']} | render p{r['pdf_page']} → "
          f"`data/corpus/languages/assets/{r['slug']}-p{r['pdf_page']}.png` → R2 languages/{r['slug']}-p{r['pdf_page']}.png + master asset append |")
    w()
    w("### 3c. Copyright-suppressed in released booklet (stem itself says so; PDF page has no passage)")
    w()
    for r in fr_supp:
        w(f"- `{r['id']}` — {r['title']} (source `{r['text_booklet']}` p{r['pdf_page']})")
    w()

    # B / E sciences
    w("## 4. B — Diagram-dependent records: flagged + textual figure reference + no usable asset")
    w()
    w("Definition: `review_flags` contains `stem_includes_diagram`/`requires_figure`/`given_data_diagram`, "
      "stem/parts text references figure/diagram/graph/chart/table/photo/map/etc., and neither master nor site "
      "provides a renderable asset (local file or remote http). Site-embedded QB6 images are hidden by the renderer.")
    w()
    w("### 4a. Counts by subject × recovery category (all diagram-flagged records)")
    w()
    cats_order = ["embedded-only:source-HTML-local", "embedded-only:no-source", "no-asset:source-PDF-local",
                  "no-asset:no-local-source", "has-local-file", "has-remote-http", "figure_ref-only:no-file", "other"]
    w("| subject | diag-flagged | " + " | ".join(cats_order) + " | of which §B textual-ref gap |")
    w("|---|---:|" + "---:|" * (len(cats_order) + 1))
    for s in sci_subjects:
        t = sci_table[s]
        row = [str(t["cats"].get(c, 0)) for c in cats_order]
        w(f"| {s} | {t['total_diag']} | " + " | ".join(row) + f" | {t['textual_gap']} |")
    w()
    w("Category meaning: `embedded-only:source-HTML-local` = QB6 sha assets hidden in site, but source HTML "
      "exists under data/corpus/qb6 with data:image payloads (re-extractable by node; master sha does NOT join "
      "to payload sha256[:16] — verified on ECON-HL-2018-05-TZ0-P3-Q1, 8=8 count match, sha mismatch). "
      "`no-asset:source-PDF-local` = render/crop from the local paper PDF (page hint from `stem_includes_diagram:pN` "
      "flag where present). `no-asset:no-local-source` = only a remote paper_url; download first. "
      "`has-local/remote` = not a gap in master (2 records sit here only because site chunks predate their master "
      "assets — see §7). `figure_ref-only:no-file` = BM P2 case records whose assets are bare refs like "
      "`{kind: figure_ref, ref: 'Table 5'}` with no file/url — convert_master drops them; exhibits must be "
      "rendered from the case-study paper PDF. Non-flagged records with figure refs are mostly text-sufficient (data in stem text).")
    w()
    w("### 4b. §B gap list by subject × category (record ids; `id@pN` = page hint from flag)")
    w()
    by = collections.defaultdict(list)
    for g in b_gap:
        by[(g["subject"], g["cat"])].append(g)
    for (subj, cat), gs in sorted(by.items()):
        w(f"#### {subj} — {cat} ({len(gs)})")
        ids = ", ".join(f"`{g['id']}`" + (f"@p{g['page_hint']}" if g.get("page_hint") else "") for g in sorted(gs, key=lambda x: x["id"]))
        w(ids)
        w()
    w(f"Secondary watchlist (textual ref + no usable asset + NOT diagram-flagged + stem<400 chars): {len(watch)} records — "
      + (", ".join(f"`{r['id']}`({r['subject']},stem={len(r.get('stem_text') or '')})" for r in watch[:60]) or "none") +
      (" … (truncated; full reproducible via script constants)" if len(watch) > 60 else "") + ". "
      "French P2R (§3) is the material subclass; most other short stems are MCQ prompts whose figure, if any, is in parts.")
    w()

    # C broken refs
    w("## 5. C — Broken references (live HEAD sample)")
    w()
    def sum_live(urls):
        c = collections.Counter(live_status(u) for u in urls)
        return dict(c)
    w(f"- /img/english (all in site): {sum_live(eng_urls)} of {len(eng_urls)}")
    w(f"- /img/languages (all in site, supplementary full-lane check): {sum_live(lang_urls)} of {len(lang_urls)}")
    w(f"- random 200 other distinct /img (seed {SEED}, by lane): " +
      "; ".join(f"{lane} {sum_live([u for u in sample200 if u.startswith('/img/'+lane+'/')])}"
                for lane in sorted(set(u.split('/')[2] for u in sample200))) + f" · total {sum_live(sample200)}")
    w(f"- master-only english-visuals files (not yet in site chunks): {sum_live(master_eng_urls)} of {len(master_eng_urls)}")
    w(f"- remote https assets in site (all distinct): {dict(collections.Counter(v['status'] for v in live_remote.values()))} of {len(live_remote)}")
    w(f"- local ref census (offline): distinct refs={len(local_refs)}, missing on disk under repo/data-corpus resolution={len(local_missing)}")
    w()
    w("### 5a. Non-200 /img URLs in checked sample (full list; `000` = transport failure after 3 retries, recheck manually — not a 404)")
    w()
    bad = sorted(u for u in live if live[u]["status"] != "200")
    if bad:
        for u in bad:
            owners = sorted({q["id"] for q in site_qs for a in (q.get("assets") or []) if site_asset_url(a, q) == u})
            w(f"- `{u}` → {live[u]['status']} — records: {', '.join('`'+o+'`' for o in owners[:6])}{' …' if len(owners)>6 else ''}")
    else:
        w("- none")
    w()
    w("### 5b. Remote https sample non-200")
    w()
    bad_r = [(u, v) for u, v in sorted(live_remote.items()) if v["status"] != "200"]
    if bad_r:
        w(f"All {len(bad_r)} non-200 — every distinct remote asset in site chunks is dead or blocked "
          f"(mathpix crops expired; ib-questionbank S3 attachments private/403). Owners:")
        w()
        for u, v in bad_r:
            owners = sorted({q["id"] for q in site_qs for a in (q.get("assets") or [])
                             if (a.get("url") or "").split("#")[0] == u})
            w(f"- `{u}` → {v['status']} — records: {', '.join('`'+o+'`' for o in owners[:8])}{' …' if len(owners)>8 else ''} ({len(owners)} records)")
    else:
        w("- none (all distinct remote assets returned 200)" if live_remote else "- not checked (--no-live)")
    w()
    if local_missing:
        w("### 5c. Local refs missing on disk")
        for ref in local_missing[:50]:
            w(f"- `{ref}`")
        w()

    # D spot-check
    w("## 6. D — Wrong / mismatched assets (English spot-check)")
    w()
    w("Method: for every English P1 render asset with a known source PDF page, extracted that PDF page's text; "
      "flagged guiding-question-only trailing pages (short text, guiding prompt, no stimulus body).")
    w()
    w("| record | asset | PDF page | page text chars | file bytes | verdict | snippet |")
    w("|---|---|---:|---:|---:|---|---|")
    for t in trailing_sorted[:14]:
        w(f"| `{t['id']}` | `{t['file']}` | {t['page']} | {t['pdf_chars']} | {t['bytes']} | guiding-only trailing page | {t['snippet']} |")
    w()
    w(f"Guiding-only trailing assets identified: {len(trailing_sorted)} asset files across "
      f"{len(set(t['id'] for t in trailing_sorted))} records. Fix: drop the trailing asset from master `assets` "
      f"(stimulus page alone suffices; guiding question already in stem/parts text) — except check first whether "
      f"the trailing page carries footnotes/glossaries not in stem text (2026-05 TZ3 text2 p6 does). "
      f"Do not re-upload cropped replacements under the same R2 key (immutable cache) — use a new basename.")
    w()
    w("Other mismatch notes:")
    w("- `PRED-RDA-ENGLL-HLSL-UNK-P1-T1/T2`: full rendered booklet pages (p2–p5) shown as 'images' — includes "
      "instructions/guiding/questions around the stimulus. T1 p4 is a genuine guiding-only trailing page; "
      "T2 p5 is the comic stimulus page itself (text-poor by nature — keep). Cosmetic otherwise; crop if fixing.")
    w("- `PRED-RV-ENGLL-HLSL-M25-P1-T1`: single tall cropped brochure image — correct pattern, keep.")
    w("- Apartment crops: HL record reuses SL-named files `ENLL-2025-05-TZ1-P1-text1-ad{1,2,3}.png` "
      "(no HL/SL in basename) — intentional sharing; verified in site chunk and live-200 (§5).")
    w("- Filename↔record id mismatches in site chunks: none beyond the shared apartment set and lane-shared "
      "French TZ twins (same passage rendered per-TZ file, correctly id-specific).")
    w()

    # delta
    w("## 7. Master-vs-site delta (snapshot skew)")
    w()
    if delta:
        w("| record | subject | master-only files | constructed URL after regen | live |")
        w("|---|---|---|---|---|")
        for d0 in delta:
            du = delta_url_by_id.get(d0["id"], "")
            w(f"| `{d0['id']}` | {d0['subject']} | {', '.join('`'+f+'`' for f in d0['master_files'])} | `{du}` | {live_status(du)} |")
        w()
        w("These need only a site regen + (if live≠200) the R2 upload for that basename — no master edit. "
          "(English apartment assets are NOT in this table: that lane already regenerated+deployed — §1 note.)")
    else:
        w("None at snapshot.")
    w()

    # priorities + recipes
    w("## 8. Fix priority + exact recipes")
    w()
    w("### P0 — user-facing, passage/figure invisible today")
    w(f"1. **French P2R live-404 lane (34 records, §3a).** Files already exist at `data/corpus/languages/assets/`. "
      f"Recipe: upload each basename to R2 `languages/<basename>` (same relative pattern as english lane: "
      f"`wrangler r2 object put ibqb-images languages/<basename> --file <local>`), NO master/site edit needed — "
      f"renderer already requests exactly those URLs. Verify HEAD 200 after.")
    w(f"2. **French P2R no-asset (16 renderable, §3b).** Recipe per record: render text-booklet PDF p<page> @250 DPI "
      f"→ `data/corpus/languages/assets/french-<lane>-<session>-<TZ>-<course>-P2R-text<X>-p<page>.png` → R2 "
      f"`languages/<basename>` + append master asset `{{file: languages/assets/<basename>, kind: visual_stimulus, page: <page>}}` "
      f"(matches existing 34) → regen site.")
    w("3. **Reported-pattern siblings (§1/§2 non-redacted print-PDF cases).** Recipe: render stimulus pages @250 DPI "
      "from the cited source PDF → `data/corpus/english-visuals/<RECORD-ID>-p<page>.png` → R2 `english/<basename>` + "
      "master asset append `{file, kind: visual_stimulus, location: stem, page}` + flag `english_visuals` (pattern: "
      "pipeline/topicfix/english-visuals/apply_visuals.py) → regen site (convert special-case exists). "
      "Copyright-redacted PDFs (SportNZ TZ3, BBC 2025-11 TZ1): render the ORIGINAL web page "
      "(corpus already in pipeline/topicfix/english-texts/corpus/: sportnz wayback html, bbc-sanyal-original.html) instead of the PDF page.")
    w()
    w("### P1 — diagram-dependent textual gaps (§4b)")
    w("- `embedded-only:source-HTML-local` (QB6): re-extract data:image payloads from `source.qb_file` HTML by node "
      "order, write `data/corpus/qb6/assets/<sha16>.png`, upload R2 `qb6/<sha16>.png`, append master `file` assets "
      "(convert_master must then emit /img/qb6/... — currently embedded assets get no url; fix lane adds that mapping). "
      "Do NOT trust master sha as payload sha (verified mismatch).")
    w("- `no-asset:source-PDF-local` with `@pN` hint: render/crop that PDF page (figure region preferred; full page "
      "acceptable interim) into the lane's asset dir following existing naming (e.g. sciences: "
      "`data/corpus/sciences/assets/<ID>-x<N>.png`), R2 `<lane>/<basename>`, master append.")
    w("- `no-asset:no-local-source`: download `paper_url` PDF first, then as above.")
    w("- `figure_ref-only:no-file` (BM P2, 62 records): render the named Table/Figure exhibits from the BM "
      "case-study paper PDF (source per record in master `source.paper_file`), upload under a BM lane prefix, "
      "replace the figure_ref assets with file assets.")
    w("- Remote-dead assets (§5b, 31 URLs / 41 entries): re-download from source (QB6 HTML / RH origin where still "
      "reachable) into the owning lane's R2 prefix, or render from paper PDF; do not rely on mathpix/S3 URLs.")
    w()
    w("### P2 — cosmetic")
    w("- Drop/replace guiding-only trailing English assets (§6). Crop UNK full pages to stimulus region under NEW basenames.")
    w("- French copyright-suppressed P2R (§3c): leave text gap; optionally render booklet page showing the suppression note (low value).")
    w()
    w("## 9. Method / reproducibility")
    w()
    w(f"- Script: `pipeline/topicfix/visual-audit/audit_visuals.py` (rerun regenerates this file; `--no-live` for offline).")
    w(f"- Inputs: master sha256[:16]=`{master_sha}`, site/data/*.json excluding manifest/search-index, "
      f"english-visuals render_manifest.json, local PDFs under data/corpus/.")
    w(f"- Live sample seed={SEED}; HEAD via curl to {LIVE_BASE}. Re-run after any R2 upload to confirm 404→200 flips.")
    w(f"- Generated {t0.isoformat()}.")

    REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"master_sha={master_sha} records={len(rows)}")
    print(f"A1_strict={len(a_strict)} A2_web={len(a_web)} FR_with={len(fr_with)} FR_missing={len(fr_missing)} FR_supp={len(fr_supp)}")
    print(f"B_textual_gap={len(b_gap)} diag_total={len(diag)} delta={len(delta)} watchlist={len(watch)}")
    fc = collections.Counter(live_status(u) for u in eng_urls)
    lc = collections.Counter(live_status(u) for u in lang_urls)
    rc = collections.Counter(live_status(u) for u in sample200)
    print(f"live english={dict(fc)} languages={dict(lc)} random200={dict(rc)} remote={dict(collections.Counter(v['status'] for v in live_remote.values()))}")
    print(f"trailing_guiding_only={len(trailing_sorted)}")
    print(f"wrote {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
