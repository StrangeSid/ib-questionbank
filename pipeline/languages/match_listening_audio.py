"""Download, transcribe (faster-whisper small int8), and match IB listening audio
to the corresponding listening papers and per-text question records.

Fast, low-overhead architecture (runs in ~1 min for 9 full-hour exam MP3s on CPU):
1. `ffmpeg silencedetect` (at >1000x realtime, ~2s per 60-min MP3) splits each
   full-exam MP3 into its exact non-silent speech islands (exam intro +
   Texte A/B/C Play 1 & Play 2, skipping the 2-to-13 minute silent exam pauses).
2. `faster-whisper` (`small`, int8 CPU, 99 languages including French, Spanish,
   German, Hindi, Mandarin, etc.) transcribes only a fast probe (first 45s) of
   each speech island >= 30s — cutting compute by ~15x while keeping near-100%
   content-matching accuracy.
3. Matches each MP3 purely by transcript content (so it works identically on
   completely unmarked `Track N.mp3` files) to the exact listening paper AND
   maps each speech island to Texte A, Texte B, or Texte C.
4. Slices clean lossless per-question MP3 clips (`ffmpeg -c copy`, zero
   re-encoding) for Play 1 of each Texte (no 2-minute dead silence) and writes
   an audit manifest + updates `data/mapping/languages/questions.jsonl` and
   `data/master/questions.jsonl`.

Usage:
  /tmp/asr_venv/bin/python pipeline/languages/match_listening_audio.py --all --model /tmp/faster-whisper-small
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import CORPUS_DIR, MAPPING_DIR, PROJ, download, sha256
from download_batch1 import referer_for

AUDIO_DIR = CORPUS_DIR / "audio"
RAW_DIR = AUDIO_DIR / "raw"
TRANSCRIPT_DIR = AUDIO_DIR / "transcripts"
CLIPS_DIR = AUDIO_DIR / "clips"

QUESTIONS_PATH = MAPPING_DIR / "questions.jsonl"
MASTER_PATH = PROJ / "data/master/questions.jsonl"
MATCHES_PATH = MAPPING_DIR / "audio_matches.json"

DEFAULT_MODEL = "/tmp/faster-whisper-small" if Path("/tmp/faster-whisper-small").exists() else "small"

INDEX_PATH = (
    Path("/Users/sid/ib-resource-scraping/store/index.sqlite")
    if Path("/Users/sid/ib-resource-scraping/store/index.sqlite").exists()
    else Path.home() / "ib-resource-scraping/store/index.sqlite"
)

SESSION_DIR_MAP = {
    "2026-05": "May 2026",
    "2025-11": "November 2025",
    "2025-05": "May 2025",
    "2024-11": "November 2024",
    "2024-05": "May 2024",
    "2023-11": "November 2023",
    "2023-05": "May 2023",
    "2022-11": "November 2022",
    "2022-05": "May 2022",
}


def query_index(sql: str, args: tuple = ()) -> list[dict]:
    con = sqlite3.connect(f"file:{INDEX_PATH}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def normalize_text(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def tokenize(s: str) -> list[str]:
    return [w for w in normalize_text(s).split() if len(w) >= 3]


def ngram_set(tokens: list[str], n: int = 2) -> set[tuple[str, ...]]:
    if len(tokens) < n:
        return set()
    return {tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1)}


def strip_transcript_header(stem_text: str) -> str:
    t = re.sub(r"^\[Audio Transcript\]\s*", "", stem_text or "").strip()
    lines = []
    for line in t.splitlines():
        s = line.strip()
        if not s or s == "***":
            continue
        s = re.sub(r"^[A-ZÀ-Ÿ][A-Za-zÀ-ÿ' /-]{1,25}:\s+", "", s)
        lines.append(s)
    return "\n".join(lines)


def load_listening_records() -> list[dict]:
    recs = []
    with open(QUESTIONS_PATH, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r.get("paper") == "2L" or r.get("facets", {}).get("skill") == "listening":
                recs.append(r)
    return recs


def discover_audio_rows(sessions: list[str], lang_filter: str | None = "fre") -> list[dict]:
    out = []
    for sess in sessions:
        sess_dir = SESSION_DIR_MAP.get(sess)
        if not sess_dir:
            continue
        sql = (
            "SELECT source, name, size, url, parent FROM remote_files "
            "WHERE source='xtreme' AND parent LIKE ? AND lower(name) LIKE '%.mp3'"
        )
        args: list[str] = [f"%{sess_dir} Examination Session/audio%"]
        if lang_filter:
            sql += " AND lower(name) LIKE ?"
            args.append(f"%{lang_filter.lower()}%")
        sql += " ORDER BY name"
        rows = query_index(sql, tuple(args))
        for r in rows:
            r["session_key"] = sess
            out.append(r)
    return out


def cmd_download(sessions: list[str], lang_filter: str | None) -> list[dict]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rows = discover_audio_rows(sessions, lang_filter=lang_filter)
    print(f"Discovered {len(rows)} audio files in index.sqlite", flush=True)
    manifest = []
    for i, r in enumerate(rows, 1):
        sess_dir = RAW_DIR / r["session_key"]
        sess_dir.mkdir(parents=True, exist_ok=True)
        dest = sess_dir / r["name"]
        if dest.exists() and dest.stat().st_size > 50_000:
            print(f"  [{i}/{len(rows)}] skip existing {r['session_key']}/{r['name']} ({dest.stat().st_size // 1024}KB)", flush=True)
        else:
            ok, err = download(r["url"], dest, referer_for(r["source"]), timeout=240)
            if not ok or not dest.exists() or dest.stat().st_size < 50_000:
                print(f"  [{i}/{len(rows)}] FAIL {r['name']}: {err}", flush=True)
                dest.unlink(missing_ok=True)
                continue
            print(f"  [{i}/{len(rows)}] ok {r['session_key']}/{r['name']} ({dest.stat().st_size // 1024}KB)", flush=True)
            time.sleep(0.5)
        manifest.append({
            "session_hint": r["session_key"],
            "filename": r["name"],
            "path": str(dest),
            "url": r["url"],
            "source": r["source"],
            "bytes": dest.stat().st_size,
            "sha256": sha256(dest.read_bytes()),
        })
    (AUDIO_DIR / "raw_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    return manifest


def get_duration(audio_path: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
        capture_output=True, text=True,
    )
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def detect_speech_islands(audio_path: Path, duration: float,
                          min_silence_sec: float = 15.0,
                          min_island_sec: float = 25.0) -> list[dict]:
    """Use ffmpeg silencedetect (>1000x RT) to find exact non-silent speech islands."""
    r = subprocess.run(
        [
            "ffmpeg", "-i", str(audio_path),
            "-af", f"silencedetect=noise=-35dB:d={min_silence_sec}",
            "-f", "null", "-",
        ],
        capture_output=True, text=True,
    )
    silences: list[tuple[float, float]] = []
    cur_start: float | None = None
    for line in r.stderr.splitlines():
        ms = re.search(r"silence_start:\s*([0-9.]+)", line)
        if ms:
            cur_start = float(ms.group(1))
            continue
        me = re.search(r"silence_end:\s*([0-9.]+)", line)
        if me:
            end_v = float(me.group(1))
            if cur_start is not None:
                silences.append((cur_start, end_v))
                cur_start = None
    if cur_start is not None:
        silences.append((cur_start, duration))

    # Invert silences -> speech islands
    islands = []
    pos = 0.0
    for s_start, s_end in silences:
        if s_start - pos >= min_island_sec:
            islands.append({
                "start_sec": round(pos, 2),
                "end_sec": round(s_start, 2),
                "duration_sec": round(s_start - pos, 2),
            })
        pos = max(pos, s_end)
    if duration - pos >= min_island_sec:
        islands.append({
            "start_sec": round(pos, 2),
            "end_sec": round(duration, 2),
            "duration_sec": round(duration - pos, 2),
        })
    return islands


def load_audio_slice_16k(audio_path: Path, start_sec: float, duration_sec: float):
    import numpy as np
    r = subprocess.run(
        [
            "ffmpeg", "-v", "error",
            "-ss", f"{start_sec:.2f}",
            "-t", f"{duration_sec:.2f}",
            "-i", str(audio_path),
            "-f", "s16le", "-ac", "1", "-ar", "16000", "pipe:1",
        ],
        capture_output=True, check=True,
    )
    return np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def cmd_transcribe(model: str, language: str | None, probe_sec: float = 45.0, force: bool = False) -> None:
    from faster_whisper import WhisperModel

    TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)
    mp3s = sorted(RAW_DIR.rglob("*.mp3"))
    print(f"Loading faster-whisper '{model}' (int8 CPU, probe={probe_sec:.0f}s/island)...", flush=True)
    # 6 threads targets performance cores on Apple Silicon without E-core contention
    asr = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=6)
    print(f"Processing {len(mp3s)} MP3s (language={language or 'auto'})...", flush=True)

    for i, mp3 in enumerate(mp3s, 1):
        rel_id = f"{mp3.parent.name}__{mp3.stem}"
        out_json = TRANSCRIPT_DIR / f"{rel_id}.json"
        if not force and out_json.exists() and out_json.stat().st_size > 100:
            existing = json.loads(out_json.read_text())
            if existing.get("schema") == "islands-v1":
                print(f"  [{i}/{len(mp3s)}] cached {rel_id} ({len(existing.get('islands', []))} islands)", flush=True)
                continue

        t0 = time.time()
        dur = get_duration(mp3)
        islands = detect_speech_islands(mp3, dur)

        transcribed_islands = []
        detected_langs = []
        for idx, isl in enumerate(islands):
            clip_dur = min(probe_sec, isl["duration_sec"])
            audio = load_audio_slice_16k(mp3, isl["start_sec"], clip_dur)
            segs_iter, info = asr.transcribe(
                audio,
                language=language,
                beam_size=1,
                vad_filter=False,
                condition_on_previous_text=False,
            )
            txt = " ".join((s.text or "").strip() for s in segs_iter if (s.text or "").strip()).strip()
            lang_det = getattr(info, "language", language or "")
            if lang_det:
                detected_langs.append(lang_det)
            transcribed_islands.append({
                "island_idx": idx,
                "start_sec": isl["start_sec"],
                "end_sec": isl["end_sec"],
                "duration_sec": isl["duration_sec"],
                "probe_sec": round(clip_dur, 2),
                "language": lang_det,
                "probe_text": txt,
            })

        elapsed = time.time() - t0
        primary_lang = max(set(detected_langs), key=detected_langs.count) if detected_langs else (language or "")
        payload = {
            "schema": "islands-v1",
            "audio_path": str(mp3),
            "filename": mp3.name,
            "session_hint": mp3.parent.name,
            "model": f"faster-whisper:{model}:int8",
            "detected_language": primary_lang,
            "duration_sec": round(dur, 2),
            "transcribe_sec": round(elapsed, 2),
            "islands": transcribed_islands,
        }
        out_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False))
        rtf = dur / elapsed if elapsed > 0 else 0
        print(
            f"  [{i}/{len(mp3s)}] {mp3.name}: {dur:.0f}s audio, {len(islands)} islands -> "
            f"probed in {elapsed:.1f}s ({rtf:.0f}x RT), lang={primary_lang}",
            flush=True,
        )


def score_probe_vs_ref(probe_text: str, ref_text: str) -> float:
    """Precision-weighted overlap of a 45s Whisper probe against a full official transcript.

    Because the probe is a ~45s prefix of a 2–4 minute transcript, we measure
    what fraction of the PROBE's words and bigrams appear in the official
    reference transcript (containment of probe inside reference).
    """
    p_toks = tokenize(probe_text)
    r_toks = tokenize(ref_text)
    if len(p_toks) < 6 or not r_toks:
        return 0.0
    r_uni = set(r_toks)
    r_bi = ngram_set(r_toks, 2)

    p_uni = set(p_toks)
    p_bi = ngram_set(p_toks, 2)

    uni_prec = len(p_uni & r_uni) / len(p_uni) if p_uni else 0.0
    bi_prec = len(p_bi & r_bi) / len(p_bi) if p_bi else 0.0
    return round(0.65 * bi_prec + 0.35 * uni_prec, 4)


def slice_audio_clip(raw_mp3: Path, start_sec: float, end_sec: float, out_mp3: Path) -> bool:
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    s0 = max(0.0, start_sec - 0.5)
    s1 = end_sec + 1.0
    r = subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{s0:.2f}", "-to", f"{s1:.2f}",
            "-i", str(raw_mp3),
            "-c", "copy",
            str(out_mp3),
        ],
        capture_output=True, text=True,
    )
    return r.returncode == 0 and out_mp3.exists() and out_mp3.stat().st_size > 5_000


def cmd_match(do_slice: bool, do_apply: bool) -> dict:
    recs = load_listening_records()
    papers: dict[tuple, list[dict]] = {}
    for r in recs:
        key = (r["subject"], r["course"], r["session"], r["tz"])
        papers.setdefault(key, []).append(r)
    for k in papers:
        papers[k].sort(key=lambda x: x["q_no"])

    raw_manifest_path = AUDIO_DIR / "raw_manifest.json"
    url_by_file: dict[str, str] = {}
    if raw_manifest_path.exists():
        for m in json.loads(raw_manifest_path.read_text()):
            url_by_file[m["filename"]] = m["url"]

    transcript_files = sorted(TRANSCRIPT_DIR.glob("*.json"))
    print(f"\nMatching {len(transcript_files)} audio files against {len(papers)} listening papers ({len(recs)} questions)...", flush=True)

    paper_matches = []
    question_matches: dict[str, dict] = {}

    for tf in transcript_files:
        tdata = json.loads(tf.read_text())
        islands = tdata.get("islands") or []

        # Score EVERY candidate paper purely by content:
        # For each paper, find the best-matching island for Texte A, B, and C
        # and average those 3 scores.
        scored_papers = []
        for pkey, precs in papers.items():
            per_text_best = []
            for r in precs:
                ref_full = r["stem_text"]
                best_sc = max((score_probe_vs_ref(isl["probe_text"], ref_full) for isl in islands), default=0.0)
                per_text_best.append(best_sc)
            avg_sc = round(sum(per_text_best) / max(len(per_text_best), 1), 4)
            scored_papers.append((avg_sc, per_text_best, pkey, precs))
        scored_papers.sort(key=lambda x: x[0], reverse=True)

        best_score, _, best_pkey, best_precs = scored_papers[0]
        runner_up_score = scored_papers[1][0] if len(scored_papers) > 1 else 0.0
        runner_up_pkey = scored_papers[1][2] if len(scored_papers) > 1 else None
        margin = round(best_score - runner_up_score, 4)

        raw_mp3 = Path(tdata["audio_path"])
        raw_rel = str(raw_mp3.relative_to(CORPUS_DIR.parent)) if raw_mp3.exists() else ""
        audio_url = url_by_file.get(tdata["filename"], "")

        pm = {
            "audio_file": tdata["filename"],
            "raw_rel_path": raw_rel,
            "audio_url": audio_url,
            "detected_language": tdata["detected_language"],
            "duration_sec": tdata["duration_sec"],
            "matched_paper": {
                "subject": best_pkey[0],
                "course": best_pkey[1],
                "session": best_pkey[2],
                "tz": best_pkey[3],
                "paper_file": best_precs[0]["source"].get("paper_file"),
                "ms_file": best_precs[0]["source"].get("ms_file"),
            },
            "match_score": best_score,
            "runner_up_score": runner_up_score,
            "runner_up_paper": list(runner_up_pkey) if runner_up_pkey else None,
            "margin": margin,
            "confident": best_score >= 0.45 and margin >= 0.20,
            "texts": [],
        }

        print(f"\n  {tdata['filename']} ({tdata['duration_sec']:.0f}s, lang={tdata['detected_language']})")
        print(f"    -> {best_pkey[0]} {best_pkey[1]} {best_pkey[2]}  score={best_score:.3f} (runner-up={runner_up_score:.3f}, margin=+{margin:.3f})")

        # Assign each speech island to its best-matching Texte (A/B/C) if score >= 0.35
        text_islands: dict[str, list[tuple[float, dict]]] = {r["id"]: [] for r in best_precs}
        for isl in islands:
            scores = [(score_probe_vs_ref(isl["probe_text"], r["stem_text"]), r["id"]) for r in best_precs]
            scores.sort(reverse=True)
            top_sc, top_rid = scores[0]
            second_sc = scores[1][0] if len(scores) > 1 else 0.0
            if top_sc >= 0.35 and (top_sc - second_sc) >= 0.12:
                text_islands[top_rid].append((top_sc, isl))

        for r in best_precs:
            matched = sorted(text_islands[r["id"]], key=lambda x: x[1]["start_sec"])
            if not matched:
                # Fallback: pick highest-scoring island
                best_isl = max(islands, key=lambda isl: score_probe_vs_ref(isl["probe_text"], r["stem_text"]))
                best_sc = score_probe_vs_ref(best_isl["probe_text"], r["stem_text"])
                matched = [(best_sc, best_isl)]

            play1_sc, play1 = matched[0]
            plays = [
                {
                    "play": idx + 1,
                    "start_sec": isl["start_sec"],
                    "end_sec": isl["end_sec"],
                    "duration_sec": isl["duration_sec"],
                    "score": sc,
                }
                for idx, (sc, isl) in enumerate(matched)
            ]
            best_sc = max(sc for sc, _ in matched)

            # Slice Play 1 as the clean per-question practice clip (no 2-min silence gap)
            clip_rel = ""
            if do_slice and raw_mp3.exists() and play1["end_sec"] > play1["start_sec"]:
                clip_path = CLIPS_DIR / f"{r['id']}.mp3"
                if slice_audio_clip(raw_mp3, play1["start_sec"], play1["end_sec"], clip_path):
                    clip_rel = str(clip_path.relative_to(CORPUS_DIR.parent))

            q_entry = {
                "record_id": r["id"],
                "q_no": r["q_no"],
                "subject": r["subject"],
                "course": r["course"],
                "session": r["session"],
                "raw_audio_file": tdata["filename"],
                "raw_rel_path": raw_rel,
                "audio_url": audio_url,
                "clip_rel_path": clip_rel,
                "start_sec": play1["start_sec"],
                "end_sec": play1["end_sec"],
                "duration_sec": play1["duration_sec"],
                "score": best_sc,
                "plays": plays,
                "whisper_excerpt": play1["probe_text"][:220],
            }
            pm["texts"].append(q_entry)
            question_matches[r["id"]] = q_entry
            p_str = ", ".join(f"P{p['play']}:{p['start_sec']:.0f}-{p['end_sec']:.0f}s" for p in plays)
            print(f"       {r['q_no']}: score={best_sc:.3f}  [{p_str}] -> {clip_rel or '(no clip)'}")

        paper_matches.append(pm)

    summary = {
        "model": "faster-whisper:small:int8",
        "total_audio_files": len(paper_matches),
        "confident_paper_matches": sum(1 for p in paper_matches if p["confident"]),
        "total_question_records_matched": len(question_matches),
        "papers": paper_matches,
    }
    MATCHES_PATH.write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"\nWrote audit manifest -> {MATCHES_PATH}")

    if do_apply:
        apply_matches_to_jsonl(QUESTIONS_PATH, question_matches)
        if MASTER_PATH.exists():
            apply_matches_to_jsonl(MASTER_PATH, question_matches)

    return summary


def apply_matches_to_jsonl(jsonl_path: Path, question_matches: dict[str, dict]) -> None:
    updated = 0
    lines_out = []
    with open(jsonl_path, encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            qm = question_matches.get(rec.get("id", ""))
            if qm and qm["score"] >= 0.35:
                src = rec.setdefault("source", {})
                src["audio_file"] = qm["raw_audio_file"]
                if qm["audio_url"]:
                    src["audio_url"] = qm["audio_url"]
                assets = [a for a in (rec.get("assets") or []) if a.get("kind") != "audio"]
                assets.append({
                    "file": qm["clip_rel_path"] or qm["raw_rel_path"],
                    "kind": "audio",
                    "source_audio_file": qm["raw_audio_file"],
                    "start_sec": qm["start_sec"],
                    "end_sec": qm["end_sec"],
                    "duration_sec": qm["duration_sec"],
                    "plays": qm["plays"],
                    "match_score": qm["score"],
                })
                rec["assets"] = assets
                if "audio_missing" in (rec.get("review_flags") or []):
                    rec["review_flags"] = [fl for fl in rec["review_flags"] if fl != "audio_missing"]
                updated += 1
            lines_out.append(json.dumps(rec, ensure_ascii=False))
    jsonl_path.write_text("\n".join(lines_out) + "\n", encoding="utf-8")
    print(f"Updated {updated} listening records in {jsonl_path}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--transcribe", action="store_true")
    ap.add_argument("--match", action="store_true")
    ap.add_argument("--slice", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--probe-sec", type=float, default=45.0)
    ap.add_argument("--language", default="fr", help="Whisper ISO language code (fr, es, de, hi, zh, or 'auto')")
    ap.add_argument("--lang-filter", default="fre", help="Filename filter in index.sqlite (or 'none' for all)")
    ap.add_argument("--sessions", nargs="+", default=["2026-05", "2025-11", "2025-05"])
    args = ap.parse_args()

    if args.all:
        args.download = args.transcribe = args.match = args.slice = args.apply = True

    lang_filter = None if args.lang_filter.lower() == "none" else args.lang_filter
    whisper_lang = None if args.language.lower() == "auto" else args.language

    if args.download:
        cmd_download(args.sessions, lang_filter)
    if args.transcribe:
        cmd_transcribe(args.model, whisper_lang, probe_sec=args.probe_sec, force=args.force)
    if args.match:
        cmd_match(do_slice=args.slice, do_apply=args.apply)
    return 0


if __name__ == "__main__":
    sys.exit(main())
