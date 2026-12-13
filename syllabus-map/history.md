# History — syllabus map & topic codes

Persisted source of truth for History topic tagging in `data/master/questions.jsonl`
(all 2012 History records were `topic_codes: []` / "Unmapped" before this mapping).
Tagger: `pipeline/topicfix/history/map_history.py` → corrections in
`data/topicfix/history_corrections.jsonl`, titles in `data/topicfix/history_titles.json`.
Master/site are NOT modified by that lane; corrections are apply-ready proposals.

## Guide source

**Found.** IB History guide, *first examinations 2017* (OCC `OCC_d_3_histx_gui_1501_1_e.pdf`).
Local catalog (`~/ib-resource-scraping/store/index.sqlite`, fts) lists the History
subject-guide folder on pirateib mirrors, but the index page is Cloudflare-blocked (403);
the identical official PDF was retrieved via a school mirror (peda.net) found by web search
and text-extracted locally. Section/topic titles below are the guide's canonical titles,
cross-checked against the literal "Topic N:" / "Section N:" headers embedded in the
question stems themselves (2019+ papers).

Course valid for exam sessions 2017-05 → 2027 (successor course first assessed 2028;
no 2028-era records exist in master). Records from 2016-11 use the *previous* guide's
paper formats — handled as legacy (see below), never bulk-forced into modern codes
without a content match.

## Modern course structure (2017 guide)

| Paper | Who | Structure in master |
|---|---|---|
| Paper 1 — Prescribed subject (source-based) | SL+HL | 5 prescribed subjects × 2 case studies; paper = 5 blocks of 4 questions (q1–20), candidates answer one block set. Master `paper=1`, q1–20 across 2017-05…2022-05. |
| Paper 2 — World history topics (essay) | SL+HL | 12 topics, 2 questions each (q1–24), printed in topic order. Master `paper=2`. |
| Paper 3 — HL regional options (essay) | HL only | 4 options × 18 sections, 2 questions each (q1–36), printed in section order. Master `paper=3OP1…3OP4`. |

**Positional rule (proven, not assumed):** on every headed record, header number equals
`ceil(q_no/2)` — Paper 2: 178/178 agree; Paper 3: 863/863 agree, 0 disagreements.
Unheaded modern records (pre-2019-05 papers lack headers) are therefore assigned by
q-position, cross-checked by stem keywords in validation. Paper 1: header case-study's
prescribed subject always equals its 4-question block index (47/47 headers agree);
case study within subject is identified by block-pooled stem keywords.

## Topic tree & codes

Codes are ours (short/stable); titles are the guide's. Titles json carries the full
human string, e.g. `P3 · Europe · Section 6: The Reformation (1517–1572)`.

### Paper 1 — prescribed subjects (`p1.<subject>.<case>`)

1. `p1.military-leaders.genghis-khan` — Genghis Khan (c1200–1227)
2. `p1.military-leaders.richard-i-of-england` — Richard I of England (1173–1199)
3. `p1.conquest-and-its-impact.final-stages-of-muslim-rule-in-spain` — The final stages of Muslim rule in Spain
4. `p1.conquest-and-its-impact.conquest-of-mexico-and-peru` — The conquest of Mexico and Peru (1519–1551)
5. `p1.move-to-global-war.japanese-expansion-in-east-asia` — Japanese expansion in East Asia (1931–1941)
6. `p1.move-to-global-war.german-and-italian-expansion` — German and Italian expansion (1933–1940)
7. `p1.rights-and-protest.civil-rights-movement-in-the-united-states` — Civil rights movement in the United States (1954–1965)
8. `p1.rights-and-protest.apartheid-south-africa` — Apartheid South Africa (1948–1964)
9. `p1.conflict-and-intervention.rwanda` — Rwanda (1990–1998)
10. `p1.conflict-and-intervention.kosovo` — Kosovo (1989–2002)

### Paper 1 — legacy 2016-11 sections (`p1.legacy.*`, derived from records)

Previous-guide Paper 1 sections, present only in 2016-11 (`paper=1S1A/1S2A/1S3A`, 4 records each):

- `p1.legacy.league-of-nations` — League of Nations & the Abyssinian crisis (1S1A)
- `p1.legacy.cold-war-and-the-middle-east` — Cold War in the Middle East / Israel–Palestine (1S2A)
- `p1.legacy.china-political-reform` — Deng Xiaoping's China: political reform 1986–1989 (1S3A)

### Paper 2 — world history topics (`p2.t01`…`p2.t12`)

1. Society and economy (750–1400)
2. Causes and effects of wars (750–1500)
3. Dynasties and rulers (750–1500)
4. Societies in transition (1400–1700)
5. Early Modern states (1450–1789)
6. Causes and effects of Early Modern wars (1500–1750)
7. Origins, development and impact of industrialization (1750–2005)
8. Independence movements (1800–2000)
9. Emergence and development of democratic states (1848–2000)
10. Authoritarian states (20th century)
11. Causes and effects of 20th-century wars
12. The Cold War: Superpower tensions and rivalries (20th century)

### Paper 3 — HL options (`p3.op<N>.s<NN>`)

- **Option 1 — History of Africa and the Middle East** (`p3.op1.*`)
  s01 The ‘Abbasid dynasty (750–1258) · s02 The Fatimids (909–1171) · s03 The Crusades (1095–1291) ·
  s04 The Ottomans (1281–1566) · s05 Trade and the rise and decline of African states and empires (800–1600) ·
  s06 Pre-colonial African states (1800–1900) · s07 The slave trade in Africa and the Middle East (1500–1900) ·
  s08 European imperialism and the partition of Africa (1850–1900) · s09 Response to European imperialism (1870–1920) ·
  s10 Africa under colonialism (1890–1980) · s11 20th-century nationalist and independence movements in Africa ·
  s12 The Ottoman Empire (c1800–1923) · s13 War and change in the Middle East and North Africa (1914–1945) ·
  s14 Africa, international organizations and the international community (20th century) ·
  s15 Developments in South Africa (1880–1994) · s16 Social and cultural developments in Africa in the 19th and 20th centuries ·
  s17 Post-war developments in the Middle East (1945–2000) · s18 Post-independence politics in Africa to 2005
- **Option 2 — History of the Americas** (`p3.op2.*`)
  s01 Indigenous societies and cultures in the Americas (c750–1500) ·
  s02 European explorations and conquests in the Americas (c1492–c1600) ·
  s03 Colonial government in the New World (1500–1800) · s04 Religion in the New World (1500–1800) ·
  s05 Slavery and the New World (1500–1800) · s06 Independence movements (1763–1830) ·
  s07 Nation-building and challenges (c1780–c1870) ·
  s08 United States' Civil War: Causes, course and effects (1840–1877) ·
  s09 The development of modern nations (1865–1929) · s10 Emergence of the Americas in global affairs (1880–1929) ·
  s11 The Mexican Revolution (1884–1940) · s12 The Great Depression and the Americas (mid 1920s–1939) ·
  s13 The Second World War and the Americas (1933–1945) · s14 Political developments in Latin America (1945–1980) ·
  s15 Political developments in the United States (1945–1980) and Canada (1945–1982) ·
  s16 The Cold War and the Americas (1945–1981) · s17 Civil rights and social movements in the Americas post-1945 ·
  s18 The Americas (1980–2005)
- **Option 3 — History of Asia and Oceania** (`p3.op3.*`)
  s01 Trade and exchange: The Silk Road in the medieval world (750–1500) ·
  s02 Japan in the Age of the Samurai (1180–1333) ·
  s03 Exploration, trade and interaction in East Asia and South-East Asia (1405–1700) ·
  s04 The rise and fall of the Mughal Empire (1526–1712) ·
  s05 Colonialism and the development of nationalism in South-East Asia (c1750–1914) ·
  s06 India, Afghanistan and Burma (1750–1919) · s07 Challenges to traditional East Asian societies (1700–1868) ·
  s08 British colonialism and emerging national identities in Oceania (1788–1919) ·
  s09 Early modernization and imperial decline in East Asia (1860–1912) ·
  s10 Nationalism and independence in India (1919–1964) · s11 Japan (1912–1990) ·
  s12 China and Korea (1910–1950) · s13 Impact of the world wars on South-East Asia ·
  s14 The People's Republic of China (1949–2005) · s15 Cold War conflicts in Asia ·
  s16 Developments and challenges in South Asia after 1947 ·
  s17 Developments in Oceania after the Second World War (1945–2005) ·
  s18 Social, cultural and economic developments in Asia (excluding China, Japan and India) (1980–2005)
- **Option 4 — History of Europe** (`p3.op4.*`)
  s01 Monarchies in England and France (1066–1223) · s02 Muslims and Jews in medieval Europe (1095–1492) ·
  s03 Late medieval political crises (1300–1487) · s04 The Renaissance (c1400–1600) ·
  s05 The Age of Exploration and its impact (1400–1550) · s06 The Reformation (1517–1572) ·
  s07 Absolutism and Enlightenment (1650–1800) · s08 The French Revolution and Napoleon I (1774–1815) ·
  s09 France (1815–1914) · s10 Society, politics and economy in Britain and Ireland (1815–1914) ·
  s11 Italy (1815–1871) and Germany (1815–1890) ·
  s12 Imperial Russia, revolution and the establishment of the Soviet Union (1855–1924) ·
  s13 Europe and the First World War (1871–1918) · s14 European states in the inter-war years (1918–1939) ·
  s15 Versailles to Berlin: Diplomacy in Europe (1919–1945) ·
  s16 The Soviet Union and post-Soviet Russia (1924–2000) ·
  s17 Post-war western and northern Europe (1945–2000) · s18 Post-war central and eastern Europe (1945–2000)

Paper-header title variants in stems (e.g. OP4 s06 "Aspects of the Reformation (c1500–1563)",
OP4 s15 "Diplomacy in Europe") are later subject-brief rewordings of the same sections;
codes are unaffected.

## Legacy 2016-11 papers (previous guide)

Master's 2016-11 History records use previous-guide formats. They are mapped by content:

- `paper=2` (30 q): five 6-question topic blocks (20th-c wars / democratic states /
  authoritarian states / independence movements / Cold War). Each stem states its theme
  explicitly; mapped to modern `p2.t11/t09/t10/t08/t12` by block position + keyword check.
- `paper=3OP2` / `3OP3` (24 q each): previous-guide 12-topic lists for the Americas and
  Asia-Pacific. Mapped record-by-record by distinctive phrases to the modern sections
  covering the same content (e.g. Mexican Revolution → `p3.op2.s11`).
- `paper=3OP2A` (24 q): all-Africa paper. Mapped by keywords to `p3.op1.*` sections.
- `paper=3OP5A` (24 q): Europe + Middle East paper. Europe questions → `p3.op4.*`,
  Middle East questions → `p3.op1.*` by keywords. Two homeless items:
  - `p3.legacy.greek-war-of-independence` — Greek War of Independence causes (no modern section).
  - Unmapped (2): "one country of the region… changing social structure / urbanization over
    ~fifty years" — region (Middle East) inferable from paper context but period unspecified,
    so s13 vs s17 cannot be decided honestly. Left unmapped with reason in the summary.

## Era handling

All records are course-era 2017-guide except the 2016-11 legacy formats above
(102 records). No record is assigned across that boundary without a keyword content match.
New-guide (2028) structure does not affect these records.
