#!/usr/bin/env python3
"""Topic code normalization, human display badges, and title cleanup.

Turns raw internal dotted topic slugs (`en.all.*`, `en.ll.*`, `en.alit.*`,
`fr.b.*`, `fr.ab.*`, `TOOL.*`, `PSY27.*`, History `p1.*`/`p2.*`/`p3.*`) into:
  - `code`: clean, URL-safe, slash-free canonical topic code (unique per subject)
  - `displayCode`: concise human badge for UI pills/chips
  - `title`: clean human title without duplicated SL/HL prefixes
  - `hl`: accurate HL-only boolean
"""
import re

_TOOL_CODES = {
    "TOOL.ANSOFF": ("Ansoff", "Ansoff"),
    "TOOL.BCG": ("BCG", "BCG"),
    "TOOL.BUSINESS_PLAN": ("Business Plan", "Business Plan"),
    "TOOL.CIRCULAR": ("Circular Models", "Circular Models"),
    "TOOL.CIRCULAR_BUSINESS_MODELS": ("Circular Models", "Circular Models"),
    "TOOL.CONTRIBUTION": ("Contribution", "Contribution"),
    "TOOL.CRITICAL_PATH_ANALYSIS": ("Critical Path", "Critical Path"),
    "TOOL.DECISION_TREES": ("Decision Trees", "Decision Trees"),
    "TOOL.DESCRIPTIVE_STATISTICS": ("Stats", "Stats"),
    "TOOL.FORCE_FIELD_ANALYSIS": ("Force Field", "Force Field"),
    "TOOL.GANTT_CHART": ("Gantt Chart", "Gantt Chart"),
    "TOOL.HOFSTEDE": ("Hofstede", "Hofstede"),
    "TOOL.PORTER": ("Porter", "Porter"),
    "TOOL.STEEPLE": ("STEEPLE", "STEEPLE"),
}

_PSY27_CODES = {
    "PSY27.CONCEPT.BIAS": ("Bias", "Bias", False),
    "PSY27.CONCEPT.CAUSALITY": ("Causality", "Causality", False),
    "PSY27.CONCEPT.MEASUREMENT": ("Measurement", "Measurement", False),
    "PSY27.CONCEPT.PERSPECTIVE": ("Perspective", "Perspective", False),
    "PSY27.CONCEPT.RESPONSIBILITY": ("Responsibility", "Responsibility", False),
    "PSY27.CONTENT.BIO": ("Biological", "Biological", False),
    "PSY27.CONTENT.COG": ("Cognitive", "Cognitive", False),
    "PSY27.CONTENT.RM": ("Research Methods", "Research Methods", False),
    "PSY27.CONTENT.SOCIO": ("Sociocultural", "Sociocultural", False),
    "PSY27.CONTEXT.DEVELOPMENT": ("Development", "Development", False),
    "PSY27.CONTEXT.HEALTH": ("Health", "Health", False),
    "PSY27.CONTEXT.LEARNING": ("Learning", "Learning", False),
    "PSY27.HL.DATA": ("Data Analysis", "Data Analysis", True),
    "PSY27.HL.TECHNOLOGY": ("Technology", "Technology", True),
}

_EN_SHORT = {
    "advertisement": "Adv",
    "advertorial": "Advertorial",
    "article": "Article",
    "blog-entry-concert-review": "Blog / Review",
    "blog-entry-/-concert-review": "Blog / Review",
    "cartoon-comic-strip": "Cartoon / Comic",
    "cartoon-/-comic-strip": "Cartoon / Comic",
    "fact-sheet": "Fact Sheet",
    "infographic": "Infographic",
    "interview": "Interview",
    "manifesto": "Manifesto",
    "online-article": "Online Article",
    "opinion-piece": "Opinion",
    "website": "Website",
    "brochure": "Brochure",
    "review": "Review",
    "blog": "Blog",
    "comic": "Comic",
    "speech": "Speech",
    "drama": "Drama",
    "fiction": "Fiction",
    "nonfiction": "Non-fiction",
    "poetry": "Poetry",
    "unknown": "Text",
}

_EN_SLUG = {
    "advertisement": "Adv",
    "advertorial": "Advertorial",
    "article": "Article",
    "blog-entry-concert-review": "Blog-Review",
    "blog-entry-/-concert-review": "Blog-Review",
    "cartoon-comic-strip": "Cartoon-Comic",
    "cartoon-/-comic-strip": "Cartoon-Comic",
    "fact-sheet": "Fact-Sheet",
    "infographic": "Infographic",
    "interview": "Interview",
    "manifesto": "Manifesto",
    "online-article": "Online-Article",
    "opinion-piece": "Opinion",
    "website": "Website",
    "brochure": "Brochure",
    "review": "Review",
    "blog": "Blog",
    "comic": "Comic",
    "speech": "Speech",
    "drama": "Drama",
    "fiction": "Fiction",
    "nonfiction": "Non-fiction",
    "poetry": "Poetry",
    "unknown": "Text",
}

_HIST_P1_SHORT = {
    "kosovo": ("Kosovo", "Kosovo"),
    "rwanda": ("Rwanda", "Rwanda"),
    "conquest-of-mexico-and-peru": ("Mexico-Peru", "Mexico & Peru"),
    "final-stages-of-muslim-rule-in-spain": ("Muslim-Spain", "Muslim Spain"),
    "china-political-reform": ("China-Reform", "China Reform"),
    "cold-war-and-the-middle-east": ("Cold-War-ME", "Cold War ME"),
    "league-of-nations": ("League-of-Nations", "League of Nations"),
    "genghis-khan": ("Genghis-Khan", "Genghis Khan"),
    "richard-i-of-england": ("Richard-I", "Richard I"),
    "german-and-italian-expansion": ("German-Italian-Exp", "German & Italian Exp"),
    "japanese-expansion-in-east-asia": ("Japanese-Exp", "Japanese Exp"),
    "apartheid-south-africa": ("Apartheid-SA", "Apartheid SA"),
    "civil-rights-movement-in-the-united-states": ("US-Civil-Rights", "US Civil Rights"),
}

_LEVEL_PREFIX_RE = re.compile(r"^(?:HL/SL|HL|SL)\s*·\s*")


def clean_topic_title(title):
    """Strip redundant level prefixes and alias-code markers from a topic title."""
    if not title:
        return title
    t = _LEVEL_PREFIX_RE.sub("", str(title).strip())
    t = re.sub(r"\s*\(alias code\)\s*$", "", t, flags=re.I)
    return t.strip()


def _title_words(slug):
    parts = [p for p in re.split(r"[-_/]+", slug) if p]
    return " ".join(p.capitalize() for p in parts)


def _slug_words(slug):
    parts = [p for p in re.split(r"[-_/]+", slug) if p]
    return "-".join(p.capitalize() for p in parts)


def normalize_topic_code(sid, raw_code, fr_multi_keys=None):
    """Return (clean_code, display_code, hl_flag_or_None) for raw_code."""
    c = str(raw_code or "").strip()
    if not c or c == "—":
        return "—", "—", False

    if c in _TOOL_CODES:
        code, disp = _TOOL_CODES[c]
        return code, disp, False

    if c in _PSY27_CODES:
        code, disp, hl = _PSY27_CODES[c]
        return code, disp, hl

    # English A / Literature: en.all.<lvl>.p1.tt-<type>.<NN> | en.ll.<lvl>.p1.<type>.<NN> | ...p2.q<N>
    m = re.match(r"^en\.(all|ll|alit)\.(hl|sl|hs)\.p([12])\.(.+)$", c)
    if m:
        stream, lvl, paper, rest = m.group(1), m.group(2), m.group(3), m.group(4)
        hl = (lvl == "hl")
        lvl_tok = "" if lvl == "hs" else f".{lvl.upper()}"
        if paper == "2" and re.fullmatch(r"q(\d+)", rest):
            qn = int(rest[1:])
            # Keep en.ll.hl / en.all.sl distinct; en.ll.hs vs en.alit.hs live in different subjects
            stream_tok = ".LL" if (stream == "ll" and lvl == "sl") else ""
            code = f"P2{lvl_tok}{stream_tok}.Q{qn}"
            disp = f"P2 · Q{qn}"
            return code, disp, hl
        m_txt = re.match(r"^(?:tt-)?(.+?)\.0*(\d+)$", rest)
        if m_txt:
            raw_type, num = m_txt.group(1), int(m_txt.group(2))
            slug = _EN_SLUG.get(raw_type) or _slug_words(raw_type)
            short = _EN_SHORT.get(raw_type) or _title_words(raw_type)
            code = f"P{paper}{lvl_tok}.{slug}-{num}"
            disp = f"P{paper} · {short} ({num})"
            return code, disp, hl

    # French B / French ab initio
    m = re.match(r"^fr\.(b|ab)\.(hl|sl)\.p([12])\.(wrt|lis|read)\.([A-EX]\d?)\.(?:task([A-Z]\d?)|0*(\d+))$", c)
    if m:
        course, lvl, paper, skill, theme, task, num = m.groups()
        hl = (lvl == "hl")
        lvl_tok = "" if course == "ab" else f".{lvl.upper()}"
        if skill == "wrt":
            code = f"P{paper}{lvl_tok}.Wrt-{theme}-{task}"
            disp = f"P{paper} · Wrt {theme} ({task})"
            return code, disp, hl
        n = int(num)
        skill_code = "List" if skill == "lis" else "Read"
        code = f"P{paper}{lvl_tok}.{skill_code}-{theme}-{n}"
        multi_key = (sid, course, lvl, paper, skill, theme)
        has_multi = fr_multi_keys is None or multi_key in fr_multi_keys
        disp = f"P{paper} · {skill_code} {theme} ({n})" if has_multi else f"P{paper} · {skill_code} {theme}"
        return code, disp, hl

    # History: p1.<topic>.<subtopic> | p2.t<NN> | p3.op<N>.s<NN> | p3.legacy.<slug>
    m = re.match(r"^p1\.([^.]+)\.(.+)$", c)
    if m:
        topic_slug = m.group(2)
        if topic_slug in _HIST_P1_SHORT:
            slug, short = _HIST_P1_SHORT[topic_slug]
        else:
            slug, short = _slug_words(topic_slug), _title_words(topic_slug)
        return f"P1.{slug}", f"P1 · {short}", False

    m = re.match(r"^p2\.t0*(\d+)$", c)
    if m:
        n = int(m.group(1))
        return f"P2.T{n}", f"P2 · Topic {n}", False

    m = re.match(r"^p3\.op(\d+)\.s0*(\d+)$", c)
    if m:
        op, sec = int(m.group(1)), int(m.group(2))
        return f"P3.Op{op}.S{sec}", f"P3 · Op{op} S{sec}", False

    m = re.match(r"^p3\.legacy\.(.+)$", c)
    if m:
        slug = m.group(1)
        if slug == "greek-war-of-independence":
            return "P3.Greek-War", "P3 · Greek War", False
        return f"P3.{_slug_words(slug)}", f"P3 · {_title_words(slug)}", False

    return c, c, None
