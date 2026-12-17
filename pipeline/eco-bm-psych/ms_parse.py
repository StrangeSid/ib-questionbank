#!/usr/bin/env python3
"""Parse a markscheme into {(question, part, sub): answer_text} blocks.

Markschemes echo the question numbering: "1. (a) (i) ..." then answer,
"Level / Marks" tables, markbands, etc.  The scanner is deliberately
conservative: question markers must look like "N." at the left margin and
part markers "(a)".."(h)"; sub-part markers "(i)".."(x)".  Everything else
is appended to the current block.
"""
import re

Q = re.compile(r"^\s{0,4}(\d{1,2})\.\s*(?=[(\u201c\"'A-Z0-9])")
P = re.compile(r"^\s{0,8}\(([a-h])\)\s*(?:\(([ivx]+)\))?\s*")
S = re.compile(r"^\s{0,10}\(([ivx]+)\)\s+")
PAGE = re.compile(
    r"^\s*(?:[–-]\s*\d{1,3}\s*[–-](?:\s+\d{4}\s*[–-]\s*\d{4}[A-Z]?(?:/\d{4}[A-Z]?)?)?\s*$"
    r"|\d{4}\s*[–-]\s*\d{4}[A-Z]?(?:/\d{4}[A-Z]?)?\s*$"
    r"|\d{2}[A-Z]{1,2}\d{2}\s*$"
    r"|Turn over\s*$)"
)
NOISE = re.compile(
    r"^\s*(?:©\s*International|Disclaimer:|References:|All other texts|"
    r"This markscheme is the property|candidate may be penalized|"
    r"OFR|own-figure rule|question-specific markscheme|"
    r"www\.brilliantlearning\.in\s*$|"
    r"[–-]\s*\d{1,3}\s*[–-](?:\s|$))"
)
INLINE_FOOTER_RE = re.compile(
    r"(?:\s*www\.brilliantlearning\.in\b"
    r"|\s+\d{2}[A-Z]{1,2}\d{2}\b"
    r"|\s*[–-]\s*\d{1,3}\s*[–-]\s*\d{4}\s*[–-]\s*\d{4}[A-Z]?(?:/\d{4}[A-Z]?)?"
    r"|\s+\d{4}\s*[–-]\s*\d{4}[A-Z]?(?:/\d{4}[A-Z]?)?\s*$)",
    re.I,
)


def _clean_ms_line(line):
    line = line.replace("\u2009", " ").replace("\u00a0", " ")
    line = INLINE_FOOTER_RE.sub("", line)
    return line


def parse(text):
    text = (text or "").replace("\f", "\n")
    blocks = {}
    order = []
    cur = (None, None, None)
    for raw_line in text.splitlines():
        line = _clean_ms_line(raw_line)
        if NOISE.match(line) or PAGE.match(line):
            continue
        s = line.rstrip()
        if not s.strip():
            continue
        mq = Q.match(s)
        if mq:
            rest = s[mq.end():]
            mp0 = re.match(r"^\s*\(([a-h])\)\s*(?:\(([ivx]+)\))?\s*", rest)
            if mp0:
                cur = (mq.group(1), mp0.group(1), mp0.group(2))
            else:
                cur = (mq.group(1), None, None)
            key = cur
            blocks.setdefault(key, [])
            order.append(key)
            blocks[key].append(s)
            continue
        mp = P.match(s)
        if mp:
            cur = (cur[0], mp.group(1), mp.group(2))
            key = cur
            blocks.setdefault(key, [])
            order.append(key)
            blocks[key].append(s)
            continue
        ms = S.match(s)
        if ms and cur[0] is not None:
            cur = (cur[0], cur[1], ms.group(1))
            key = cur
            blocks.setdefault(key, [])
            order.append(key)
            blocks[key].append(s)
            continue
        key = cur
        blocks.setdefault(key, [])
        blocks[key].append(s)
    return {k: "\n".join(v).strip() for k, v in blocks.items()}


def lookup(parsed, q, label):
    """Resolve a question/part label to the best markscheme block."""
    q = str(q)
    label = label or ""
    m = re.match(r"^([a-h])(?:\(([ivx]+)\))?$", label)
    if m:
        part, sub = m.group(1), m.group(2)
        for key in [(q, part, sub), (q, part, None), (q, None, None), (None, part, None)]:
            if key in parsed and parsed[key].strip():
                return _strip_echo(parsed[key])
    for key in [(q, None, None), (q, "", None)]:
        if key in parsed and parsed[key].strip():
            return _strip_echo(parsed[key])
    # fall back: concatenate everything under the question
    chunks = [v for k, v in parsed.items() if k[0] == q and v.strip()]
    return "\n".join(chunks) if chunks else ""


def _strip_echo(text):
    """Drop the echoed question prompt (everything through its [n] token)."""
    m = re.search(r"\[\d{1,2}\]", text)
    if m and m.start() < 400:
        return text[m.end():].strip()
    return text.strip()


def question_block(parsed, q):
    chunks = [v for k, v in parsed.items() if k[0] == str(q) and v.strip()]
    return "\n".join(chunks)
