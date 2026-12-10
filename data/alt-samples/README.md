# alt-samples — evidence extracts for docs/ALT_SOURCES.md

Fetched 2026-12-09 from `repo.pirateib.sh` (UC-harvest + curl_cffi chain in
`~/ib-resource-scraping`), one-off sampling only — no bulk downloads.
Text extracts only; raw files kept outside this repo (session tmp).

| Extract | Source file | Shows |
|---|---|---|
| `sme-topicq-climate-change_Pts~sToE_L3Zs__P.txt` | `SaveMyExams/sme-assets-pdfs/Pts~sToE_L3Zs__P.pdf` | SME Bio HL MCQ sheet, 2025-tree topic (D4.3 names), answers via QR (no MS in dump) |
| `sme-topicq-mutations-gene-editing_wPG7lyWa6H4qRYoy.txt` | `SaveMyExams/sme-assets-pdfs/wPG7lyWa6H4qRYoy.pdf` | SME Bio HL "Mutations & Gene Editing" (D1.3) |
| `sme-topicq-cell-specialisation__h4Syx_pSum9D3lD.txt` | `SaveMyExams/sme-assets-pdfs/_h4Syx_pSum9D3lD.pdf` | SME Bio HL "Cell Specialisation" (B2.3) |
| `rda-exemplar-englishA-essay_2f8f66b5.txt` | `Revision Dojo Archive/exemplars/2f8f66b5-…pdf` | English A HL essay exemplar (student answer, not a question) |
| `rda-exemplar-unknown-imagepdf_b4851d7c.txt` | `Revision Dojo Archive/exemplars/b4851d7c-…pdf` | image-only PDF — no text layer (extract is 1 byte) |
| `rda-predicted-m26-psych-p1-sl.txt` | `Revision Dojo Archive/predictedpapers/m26-psychology-predicted-paper-1-sl.pdf` | "M26 Predicted paper — Prepared by RevisionDojo", fake code 2226–5819, old-syllabus Psych shape |
| `studyib-about.html.title.txt` | `StudyIB/about.html` | confirms studyib.net mirror |
| `thinkib-bio_psych-journalarticle_P132Klaus.txt` | `ThinkIB/bio_psych/P132Klaus.pdf` | 2013 Preslia journal article = InThinking teaching reading, not questions |

Method per file: `pdftotext -l 2 <pdf> <txt>` (poppler 26.09.0).
