#!/usr/bin/env python3
"""Conservative CS-only reflow of flattened code text in the master bank.

Evidence (2026-12-14): 0/181 CS records preserve any newline in stem/parts —
PDF extraction flattened Java/pseudocode into flowing prose. This script
inserts line breaks (and brace indentation for Java-style text) at
deterministic code boundaries in CS records' stem_text and parts[].text
only. Markscheme text is untouched (already one answer per line).

Rules (applied only when a field contains >=2 strong code anchors):
 1. newline before Java declaration/statement starts
    (public/private + type, System.out., return ...)
 2. newline after ';' when the next token looks like a code start
 3. newline before IB pseudocode anchors (OUTPUT/INPUT, loop X from,
    if CAPS[, WHILE/REPEAT/FUNCTION/PROCEDURE/DECLARE/SET x = ...)
 4. brace-depth indentation when the field contains '{'
Collapses 3+ newlines to 2. Prose fields without anchors are untouched.

Usage:
  python3 reflow_cs_code.py --dry-run   # print before/after samples, no writes
  python3 reflow_cs_code.py --apply     # rewrite data/master/questions.jsonl (CS only)
Backup must exist at master-questions.jsonl.bak next to this script.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MASTER = HERE.parent.parent.parent / "data" / "master" / "questions.jsonl"
BACKUP = HERE / "master-questions.jsonl.bak"

ANCHORS = [
    r"public\s+(class|static|void|String|int|double|boolean|float|char)\b",
    r"private\s+(String|int|double|boolean|float|char|static)\b",
    r"System\.out\.",
    r"\bOUTPUT\b", r"\bINPUT\b",
    r"\bloop\s+\w+\s+from\b",
    r"\bFUNCTION\b", r"\bPROCEDURE\b", r"\bDECLARE\b",
    r"\bENDWHILE\b", r"\bENDIF\b", r"\bENDFOR\b",
    r"\bprintln\b", r"\bnew\s+[A-Z]\w*\[",
]
ANCHOR_RE = re.compile("|".join("(?:%s)" % a for a in ANCHORS))

JAVA_START = re.compile(
    r"\s+(public\s+(?:class|static|void|String|int|double|boolean|float|char)\b"
    r"|private\s+(?:String|int|double|boolean|float|char|static)\b"
    r"|System\.out\.|return\s)")
SEMI_NEXT = re.compile(
    r";\s+(?=(?:public|private|protected|return|this\.|System\.|"
    r"[A-Z][A-Za-z0-9_]*(\[\])?\s*(?:=|\(|;|\.)|[a-z_]\w*\s*=))")
PSEUDO_START = re.compile(
    r"\s+(OUTPUT\b|INPUT\b|loop\s+\w+\s+from\b|WHILE\b|REPEAT\b|UNTIL\b|"
    r"FUNCTION\b|PROCEDURE\b|DECLARE\b|SET\s+\w+\s*=|ENDWHILE\b|ENDIF\b|ENDFOR\b|"
    r"if\s+[A-Z][A-Z0-9_]*(\[|\s*(?:<|>|=)))")


def indent_braces(text):
    out = []
    depth = 0
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            out.append("")
            continue
        if stripped.startswith("}"):
            depth = max(0, depth - 1)
        out.append("    " * depth + stripped)
        depth = max(0, depth + stripped.count("{") - stripped.count("}"))
    return "\n".join(out)


def reflow_field(text):
    if not text or len(ANCHOR_RE.findall(text)) < 2:
        return text, False
    t = JAVA_START.sub(r"\n\1", text)
    t = SEMI_NEXT.sub(";\n", t)
    t = PSEUDO_START.sub(r"\n\1", t)
    if "{" in t:
        t = indent_braces(t)
    t = re.sub(r"[ \t]+\n", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    return t, (t != text)


def is_cs(rec):
    return (rec.get("subject") in ("cs", "Computer Science")
            or rec.get("canonical_lane") == "cs"
            or (rec.get("id") or "").startswith(("PESTLE-CS", "CS-")))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--dry-run"
    assert mode in ("--dry-run", "--apply"), mode
    if mode == "--apply":
        assert BACKUP.exists() and BACKUP.stat().st_size > 0, "backup missing: %s" % BACKUP
    records_changed = 0
    fields_changed = 0
    samples = []
    cs_seen = 0
    out_lines = []
    with open(MASTER, encoding="utf-8") as fh:
        for line in fh:
            rec = json.loads(line)
            if not is_cs(rec):
                if mode == "--apply":
                    out_lines.append(line if line.endswith("\n") else line + "\n")
                continue
            cs_seen += 1
            changed = False
            for field in ("stem_text",):
                new, did = reflow_field(rec.get(field) or "")
                if did:
                    rec[field] = new
                    changed = True
                    fields_changed += 1
                    if len(samples) < 2 and rec.get("id") in (
                            "PESTLE-CS-18M.2.SL.TZ0.11", "PESTLE-CS-19M.1.SL.TZ0.16"):
                        samples.append((rec["id"], field, rec.get(field) or "", new))
            for part in rec.get("parts") or []:
                new, did = reflow_field(part.get("text") or "")
                if did:
                    part["text"] = new
                    changed = True
                    fields_changed += 1
            if changed:
                records_changed += 1
            if mode == "--apply":
                out_lines.append(json.dumps(rec, ensure_ascii=False) + "\n")
    print("cs records=%d changed_records=%d changed_fields=%d mode=%s"
          % (cs_seen, records_changed, fields_changed, mode))
    for rid, field, before, after in samples:
        print("=" * 30, rid, field)
        print("BEFORE:", repr(before[:360]))
        print("AFTER :", repr(after[:360]))
    if mode == "--apply":
        MASTER.write_text("".join(out_lines), encoding="utf-8")
        print("wrote", MASTER)
    return 0


if __name__ == "__main__":
    sys.exit(main())
