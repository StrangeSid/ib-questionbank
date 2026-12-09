
## Run 2026-12-09T15:24:23+00:00 (fix_sciences_stem_language.py)

```json
{
  "dry_run": false,
  "backup_records": 2140,
  "live_records_before": 1873,
  "classification": {
    "english": {
      "Biology": 683,
      "Chemistry": 497,
      "Physics": 688
    },
    "german": {
      "Biology": 77,
      "Chemistry": 195
    },
    "tiers": {
      "bio-decisions/mismatch": 683,
      "chem-judged": 447,
      "paper-score": 688,
      "chem-paper-reconstruction": 245,
      "bio-excluded-list": 77
    }
  },
  "restored": {
    "n": 108,
    "by_subject": {
      "Biology": 58,
      "Chemistry": 50
    },
    "difficulty_transitions": {
      "easy->core": 78,
      "easy->hard": 7,
      "hard->enrichment": 9,
      "medium->core": 2,
      "medium->enrichment": 4,
      "medium->hard": 8
    }
  },
  "german_stem_purged_from_live": {
    "n": 113,
    "by_subject": {
      "Biology": 57,
      "Chemistry": 56
    }
  },
  "final_records": 1868,
  "per_record_score_disagreements_with_final": 0,
  "papers": {
    "backup_entries": 302,
    "live_entries_before": 266,
    "target_entries": 268,
    "german_paper_files": [
      "data/corpus/sciences/papers/2025-05/BIO-HL-2025-05-TZ3-P1B.pdf",
      "data/corpus/sciences/papers/2025-05/BIO-HL-2025-05-TZ3-P2.pdf",
      "data/corpus/sciences/papers/2025-05/BIO-SL-2025-05-TZ2-P1B.pdf",
      "data/corpus/sciences/papers/2025-05/BIO-SL-2025-05-TZ2-P2.pdf",
      "data/corpus/sciences/papers/2025-05/CHEM-HL-2025-05-TZ2-P2.pdf",
      "data/corpus/sciences/papers/2025-05/CHEM-SL-2025-05-TZ2-P1A.pdf",
      "data/corpus/sciences/papers/2025-11/BIO-SL-2025-11-TZ3-P1B.pdf",
      "data/corpus/sciences/papers/2025-11/BIO-SL-2025-11-TZ3-P2.pdf",
      "data/corpus/sciences/papers/2025-11/CHEM-HL-2025-11-TZ3-P1A.pdf",
      "data/corpus/sciences/papers/2025-11/CHEM-HL-2025-11-TZ3-P1B.pdf",
      "data/corpus/sciences/papers/2025-11/CHEM-HL-2025-11-TZ3-P2.pdf",
      "data/corpus/sciences/papers/2025-11/CHEM-SL-2025-11-TZ3-P1A.pdf",
      "data/corpus/sciences/papers/2025-11/CHEM-SL-2025-11-TZ3-P2.pdf",
      "data/corpus/sciences/papers/2026-05/BIO-HL-2026-05-TZ3-P1A.pdf",
      "data/corpus/sciences/papers/2026-05/CHEM-HL-2026-05-TZ2-P1A.pdf",
      "data/corpus/sciences/papers/2026-05/CHEM-HL-2026-05-TZ2-P2.pdf",
      "data/corpus/sciences/papers/2026-05/CHEM-SL-2026-05-TZ2-P1A.pdf"
    ],
    "restored_entries": [
      "data/corpus/sciences/papers/2025-05/CHEM-HL-2025-05-TZ2-P1A.pdf",
      "data/corpus/sciences/papers/2025-05/CHEM-HL-2025-05-TZ2-P1AMS.pdf",
      "data/corpus/sciences/papers/2025-05/CHEM-HL-2025-05-TZ2-P1B.pdf",
      "data/corpus/sciences/papers/2025-05/CHEM-HL-2025-05-TZ2-P1BMS.pdf",
      "data/corpus/sciences/papers/2025-05/CHEM-SL-2025-05-TZ2-P1B.pdf",
      "data/corpus/sciences/papers/2025-05/CHEM-SL-2025-05-TZ2-P1BMS.pdf",
      "data/corpus/sciences/papers/2025-05/CHEM-SL-2025-05-TZ2-P2.pdf",
      "data/corpus/sciences/papers/2025-05/CHEM-SL-2025-05-TZ2-P2MS.pdf",
      "data/corpus/sciences/papers/2025-11/BIO-HL-2025-11-TZ3-P1A.pdf",
      "data/corpus/sciences/papers/2025-11/BIO-HL-2025-11-TZ3-P1AMS.pdf",
      "data/corpus/sciences/papers/2025-11/BIO-HL-2025-11-TZ3-P2.pdf",
      "data/corpus/sciences/papers/2025-11/BIO-HL-2025-11-TZ3-P2MS.pdf",
      "data/corpus/sciences/papers/2026-05/BIO-HL-2026-05-TZ3-P1B.pdf",
      "data/corpus/sciences/papers/2026-05/BIO-HL-2026-05-TZ3-P1BMS.pdf",
      "data/corpus/sciences/papers/2026-05/BIO-SL-2026-05-TZ2-P1B.pdf",
      "data/corpus/sciences/papers/2026-05/BIO-SL-2026-05-TZ2-P1BMS.pdf"
    ],
    "newly_removed_entries": [
      "data/corpus/sciences/papers/2025-05/BIO-HL-2025-05-TZ3-P2.pdf",
      "data/corpus/sciences/papers/2025-05/BIO-HL-2025-05-TZ3-P2MS.pdf",
      "data/corpus/sciences/papers/2025-11/BIO-SL-2025-11-TZ3-P2.pdf",
      "data/corpus/sciences/papers/2025-11/BIO-SL-2025-11-TZ3-P2MS.pdf",
      "data/corpus/sciences/papers/2025-11/CHEM-HL-2025-11-TZ3-P1B.pdf",
      "data/corpus/sciences/papers/2025-11/CHEM-HL-2025-11-TZ3-P1BMS.pdf",
      "data/corpus/sciences/papers/2025-11/CHEM-HL-2025-11-TZ3-P2.pdf",
      "data/corpus/sciences/papers/2025-11/CHEM-HL-2025-11-TZ3-P2MS.pdf",
      "data/corpus/sciences/papers/2026-05/BIO-HL-2026-05-TZ3-P1A.pdf",
      "data/corpus/sciences/papers/2026-05/BIO-HL-2026-05-TZ3-P1AMS.pdf",
      "data/corpus/sciences/papers/2026-05/CHEM-HL-2026-05-TZ2-P1A.pdf",
      "data/corpus/sciences/papers/2026-05/CHEM-HL-2026-05-TZ2-P1AMS.pdf",
      "data/corpus/sciences/papers/2026-05/CHEM-HL-2026-05-TZ2-P2.pdf",
      "data/corpus/sciences/papers/2026-05/CHEM-HL-2026-05-TZ2-P2MS.pdf"
    ]
  },
  "borderline_spotchecks": [
    {
      "id": "CHEM-SL-2025-05-TZ2-P1A-Q10",
      "classification": "german",
      "ger": 1,
      "eng": 0,
      "manual_verdict": "german",
      "manual_evidence": "Welches Monomer produziert dieses Additionspolymer?"
    },
    {
      "id": "CHEM-SL-2025-05-TZ2-P1A-Q13",
      "classification": "german",
      "ger": 2,
      "eng": 1,
      "manual_verdict": "german",
      "manual_evidence": "Was ist die Oxidationsstufe des Stickstoffes in N2O4?"
    },
    {
      "id": "CHEM-SL-2025-05-TZ2-P1A-Q11",
      "classification": "german",
      "ger": 2,
      "eng": 0,
      "manual_verdict": "german",
      "manual_evidence": "Welcher Buchstabe zeigt die d-Block-Elemente des Periodensystems?"
    },
    {
      "id": "CHEM-SL-2025-05-TZ2-P1A-Q27",
      "classification": "german",
      "ger": 2,
      "eng": 0,
      "manual_verdict": "german",
      "manual_evidence": "In welcher Verbindung hat Schwefel die Oxidationsstufe +4?"
    },
    {
      "id": "CHEM-HL-2025-11-TZ3-P1A-Q39",
      "classification": "german",
      "ger": 3,
      "eng": 1,
      "manual_verdict": "german",
      "manual_evidence": "Was ist die Oxidationsstufe von Pt in [Pt(NH3)5Cl] Cl3?"
    },
    {
      "id": "CHEM-HL-2025-05-TZ1-P1A-Q22",
      "classification": "english",
      "ger": 6,
      "eng": 6,
      "manual_verdict": "english",
      "manual_evidence": "Which equation correctly shows both enthalpy of formation... (ger=6 is 2x Ö in ∆HÖ x3 umlaut bonus; eng=6)"
    },
    {
      "id": "BIO-HL-2025-05-TZ1-P1A-Q16",
      "classification": "english",
      "ger": 0,
      "eng": 1,
      "manual_verdict": "english",
      "manual_evidence": "Which term describes very early-stage embryonic stem cells in a mouse?"
    },
    {
      "id": "BIO-HL-2025-05-TZ2-P1A-Q39",
      "classification": "english",
      "ger": 0,
      "eng": 1,
      "manual_verdict": "english",
      "manual_evidence": "Which action will decrease carbon sequestration?"
    },
    {
      "id": "BIO-HL-2025-11-TZ1-P1A-Q03",
      "classification": "english",
      "ger": 0,
      "eng": 1,
      "manual_verdict": "english",
      "manual_evidence": "Which molecular diagram shows a phospholipid molecule?"
    },
    {
      "id": "BIO-HL-2025-11-TZ1-P1A-Q22",
      "classification": "english",
      "ger": 0,
      "eng": 1,
      "manual_verdict": "english",
      "manual_evidence": "Which encircled area shows a clade?"
    }
  ],
  "errors": []
}
```
Restored ids (n=108): ['BIO-HL-2025-11-TZ3-P1A-Q01', 'BIO-HL-2025-11-TZ3-P1A-Q02', 'BIO-HL-2025-11-TZ3-P1A-Q03', 'BIO-HL-2025-11-TZ3-P1A-Q04', 'BIO-HL-2025-11-TZ3-P1A-Q05', 'BIO-HL-2025-11-TZ3-P1A-Q06', 'BIO-HL-2025-11-TZ3-P1A-Q07', 'BIO-HL-2025-11-TZ3-P1A-Q08', 'BIO-HL-2025-11-TZ3-P1A-Q09', 'BIO-HL-2025-11-TZ3-P1A-Q10', 'BIO-HL-2025-11-TZ3-P1A-Q11', 'BIO-HL-2025-11-TZ3-P1A-Q12', 'BIO-HL-2025-11-TZ3-P1A-Q13', 'BIO-HL-2025-11-TZ3-P1A-Q14', 'BIO-HL-2025-11-TZ3-P1A-Q15', 'BIO-HL-2025-11-TZ3-P1A-Q16', 'BIO-HL-2025-11-TZ3-P1A-Q17', 'BIO-HL-2025-11-TZ3-P1A-Q18', 'BIO-HL-2025-11-TZ3-P1A-Q19', 'BIO-HL-2025-11-TZ3-P1A-Q20', 'BIO-HL-2025-11-TZ3-P1A-Q21', 'BIO-HL-2025-11-TZ3-P1A-Q22', 'BIO-HL-2025-11-TZ3-P1A-Q23', 'BIO-HL-2025-11-TZ3-P1A-Q24', 'BIO-HL-2025-11-TZ3-P1A-Q25', 'BIO-HL-2025-11-TZ3-P1A-Q26', 'BIO-HL-2025-11-TZ3-P1A-Q27', 'BIO-HL-2025-11-TZ3-P1A-Q28', 'BIO-HL-2025-11-TZ3-P1A-Q29', 'BIO-HL-2025-11-TZ3-P1A-Q30', 'BIO-HL-2025-11-TZ3-P1A-Q31', 'BIO-HL-2025-11-TZ3-P1A-Q32', 'BIO-HL-2025-11-TZ3-P1A-Q33', 'BIO-HL-2025-11-TZ3-P1A-Q34', 'BIO-HL-2025-11-TZ3-P1A-Q35', 'BIO-HL-2025-11-TZ3-P1A-Q36', 'BIO-HL-2025-11-TZ3-P1A-Q37', 'BIO-HL-2025-11-TZ3-P1A-Q38', 'BIO-HL-2025-11-TZ3-P1A-Q39', 'BIO-HL-2025-11-TZ3-P1A-Q40', 'BIO-HL-2025-11-TZ3-P2-Q01', 'BIO-HL-2025-11-TZ3-P2-Q02', 'BIO-HL-2025-11-TZ3-P2-Q03', 'BIO-HL-2025-11-TZ3-P2-Q04', 'BIO-HL-2025-11-TZ3-P2-Q05', 'BIO-HL-2025-11-TZ3-P2-Q06', 'BIO-HL-2025-11-TZ3-P2-Q07', 'BIO-HL-2025-11-TZ3-P2-Q08', 'BIO-HL-2025-11-TZ3-P2-Q09', 'BIO-HL-2025-11-TZ3-P2-Q10', 'BIO-HL-2026-05-TZ3-P1B-Q01', 'BIO-HL-2026-05-TZ3-P1B-Q02', 'BIO-HL-2026-05-TZ3-P1B-Q03', 'BIO-HL-2026-05-TZ3-P1B-Q04', 'BIO-SL-2026-05-TZ2-P1B-Q01', 'BIO-SL-2026-05-TZ2-P1B-Q02', 'BIO-SL-2026-05-TZ2-P1B-Q03', 'BIO-SL-2026-05-TZ2-P1B-Q04', 'CHEM-HL-2025-05-TZ2-P1A-Q01', 'CHEM-HL-2025-05-TZ2-P1A-Q02', 'CHEM-HL-2025-05-TZ2-P1A-Q03', 'CHEM-HL-2025-05-TZ2-P1A-Q04', 'CHEM-HL-2025-05-TZ2-P1A-Q05', 'CHEM-HL-2025-05-TZ2-P1A-Q06', 'CHEM-HL-2025-05-TZ2-P1A-Q07', 'CHEM-HL-2025-05-TZ2-P1A-Q08', 'CHEM-HL-2025-05-TZ2-P1A-Q09', 'CHEM-HL-2025-05-TZ2-P1A-Q10', 'CHEM-HL-2025-05-TZ2-P1A-Q11', 'CHEM-HL-2025-05-TZ2-P1A-Q12', 'CHEM-HL-2025-05-TZ2-P1A-Q13', 'CHEM-HL-2025-05-TZ2-P1A-Q14', 'CHEM-HL-2025-05-TZ2-P1A-Q15', 'CHEM-HL-2025-05-TZ2-P1A-Q16', 'CHEM-HL-2025-05-TZ2-P1A-Q17', 'CHEM-HL-2025-05-TZ2-P1A-Q18', 'CHEM-HL-2025-05-TZ2-P1A-Q19', 'CHEM-HL-2025-05-TZ2-P1A-Q20', 'CHEM-HL-2025-05-TZ2-P1A-Q21', 'CHEM-HL-2025-05-TZ2-P1A-Q22', 'CHEM-HL-2025-05-TZ2-P1A-Q23', 'CHEM-HL-2025-05-TZ2-P1A-Q24', 'CHEM-HL-2025-05-TZ2-P1A-Q25', 'CHEM-HL-2025-05-TZ2-P1A-Q26', 'CHEM-HL-2025-05-TZ2-P1A-Q27', 'CHEM-HL-2025-05-TZ2-P1A-Q28', 'CHEM-HL-2025-05-TZ2-P1A-Q29', 'CHEM-HL-2025-05-TZ2-P1A-Q30', 'CHEM-HL-2025-05-TZ2-P1A-Q31', 'CHEM-HL-2025-05-TZ2-P1A-Q32', 'CHEM-HL-2025-05-TZ2-P1A-Q33', 'CHEM-HL-2025-05-TZ2-P1A-Q34', 'CHEM-HL-2025-05-TZ2-P1A-Q35', 'CHEM-HL-2025-05-TZ2-P1A-Q36', 'CHEM-HL-2025-05-TZ2-P1A-Q37', 'CHEM-HL-2025-05-TZ2-P1A-Q38', 'CHEM-HL-2025-05-TZ2-P1A-Q39', 'CHEM-HL-2025-05-TZ2-P1A-Q40', 'CHEM-HL-2025-05-TZ2-P1B-Q01', 'CHEM-HL-2025-05-TZ2-P1B-Q02', 'CHEM-HL-2025-05-TZ2-P1B-Q03', 'CHEM-SL-2025-05-TZ2-P1B-Q01', 'CHEM-SL-2025-05-TZ2-P1B-Q02', 'CHEM-SL-2025-05-TZ2-P1B-Q03', 'CHEM-SL-2025-05-TZ2-P2-Q01', 'CHEM-SL-2025-05-TZ2-P2-Q02', 'CHEM-SL-2025-05-TZ2-P2-Q03', 'CHEM-SL-2025-05-TZ2-P2-Q04']

German-stem purged from live (n=113): ['BIO-HL-2025-05-TZ3-P2-Q01', 'BIO-HL-2025-05-TZ3-P2-Q02', 'BIO-HL-2025-05-TZ3-P2-Q03', 'BIO-HL-2025-05-TZ3-P2-Q04', 'BIO-HL-2025-05-TZ3-P2-Q05', 'BIO-HL-2025-05-TZ3-P2-Q06', 'BIO-HL-2025-05-TZ3-P2-Q07', 'BIO-HL-2025-05-TZ3-P2-Q08', 'BIO-HL-2025-05-TZ3-P2-Q09', 'BIO-HL-2025-05-TZ3-P2-Q10', 'BIO-HL-2026-05-TZ3-P1A-Q01', 'BIO-HL-2026-05-TZ3-P1A-Q02', 'BIO-HL-2026-05-TZ3-P1A-Q03', 'BIO-HL-2026-05-TZ3-P1A-Q04', 'BIO-HL-2026-05-TZ3-P1A-Q05', 'BIO-HL-2026-05-TZ3-P1A-Q06', 'BIO-HL-2026-05-TZ3-P1A-Q07', 'BIO-HL-2026-05-TZ3-P1A-Q08', 'BIO-HL-2026-05-TZ3-P1A-Q09', 'BIO-HL-2026-05-TZ3-P1A-Q10', 'BIO-HL-2026-05-TZ3-P1A-Q11', 'BIO-HL-2026-05-TZ3-P1A-Q12', 'BIO-HL-2026-05-TZ3-P1A-Q13', 'BIO-HL-2026-05-TZ3-P1A-Q14', 'BIO-HL-2026-05-TZ3-P1A-Q15', 'BIO-HL-2026-05-TZ3-P1A-Q16', 'BIO-HL-2026-05-TZ3-P1A-Q17', 'BIO-HL-2026-05-TZ3-P1A-Q18', 'BIO-HL-2026-05-TZ3-P1A-Q19', 'BIO-HL-2026-05-TZ3-P1A-Q20', 'BIO-HL-2026-05-TZ3-P1A-Q21', 'BIO-HL-2026-05-TZ3-P1A-Q22', 'BIO-HL-2026-05-TZ3-P1A-Q23', 'BIO-HL-2026-05-TZ3-P1A-Q24', 'BIO-HL-2026-05-TZ3-P1A-Q25', 'BIO-HL-2026-05-TZ3-P1A-Q26', 'BIO-HL-2026-05-TZ3-P1A-Q27', 'BIO-HL-2026-05-TZ3-P1A-Q28', 'BIO-HL-2026-05-TZ3-P1A-Q29', 'BIO-HL-2026-05-TZ3-P1A-Q30', 'BIO-HL-2026-05-TZ3-P1A-Q31', 'BIO-HL-2026-05-TZ3-P1A-Q32', 'BIO-HL-2026-05-TZ3-P1A-Q33', 'BIO-HL-2026-05-TZ3-P1A-Q34', 'BIO-HL-2026-05-TZ3-P1A-Q35', 'BIO-HL-2026-05-TZ3-P1A-Q36', 'BIO-HL-2026-05-TZ3-P1A-Q37', 'BIO-HL-2026-05-TZ3-P1A-Q38', 'BIO-HL-2026-05-TZ3-P1A-Q39', 'BIO-HL-2026-05-TZ3-P1A-Q40', 'BIO-SL-2025-11-TZ3-P2-Q01', 'BIO-SL-2025-11-TZ3-P2-Q02', 'BIO-SL-2025-11-TZ3-P2-Q03', 'BIO-SL-2025-11-TZ3-P2-Q04', 'BIO-SL-2025-11-TZ3-P2-Q05', 'BIO-SL-2025-11-TZ3-P2-Q06', 'BIO-SL-2025-11-TZ3-P2-Q07', 'CHEM-HL-2025-11-TZ3-P1B-Q01', 'CHEM-HL-2025-11-TZ3-P1B-Q02', 'CHEM-HL-2025-11-TZ3-P1B-Q03', 'CHEM-HL-2025-11-TZ3-P1B-Q04', 'CHEM-HL-2025-11-TZ3-P2-Q01', 'CHEM-HL-2025-11-TZ3-P2-Q02', 'CHEM-HL-2025-11-TZ3-P2-Q03', 'CHEM-HL-2025-11-TZ3-P2-Q04', 'CHEM-HL-2025-11-TZ3-P2-Q05', 'CHEM-HL-2026-05-TZ2-P1A-Q01', 'CHEM-HL-2026-05-TZ2-P1A-Q02', 'CHEM-HL-2026-05-TZ2-P1A-Q03', 'CHEM-HL-2026-05-TZ2-P1A-Q04', 'CHEM-HL-2026-05-TZ2-P1A-Q05', 'CHEM-HL-2026-05-TZ2-P1A-Q06', 'CHEM-HL-2026-05-TZ2-P1A-Q07', 'CHEM-HL-2026-05-TZ2-P1A-Q08', 'CHEM-HL-2026-05-TZ2-P1A-Q09', 'CHEM-HL-2026-05-TZ2-P1A-Q10', 'CHEM-HL-2026-05-TZ2-P1A-Q11', 'CHEM-HL-2026-05-TZ2-P1A-Q12', 'CHEM-HL-2026-05-TZ2-P1A-Q13', 'CHEM-HL-2026-05-TZ2-P1A-Q14', 'CHEM-HL-2026-05-TZ2-P1A-Q15', 'CHEM-HL-2026-05-TZ2-P1A-Q16', 'CHEM-HL-2026-05-TZ2-P1A-Q17', 'CHEM-HL-2026-05-TZ2-P1A-Q18', 'CHEM-HL-2026-05-TZ2-P1A-Q19', 'CHEM-HL-2026-05-TZ2-P1A-Q20', 'CHEM-HL-2026-05-TZ2-P1A-Q21', 'CHEM-HL-2026-05-TZ2-P1A-Q22', 'CHEM-HL-2026-05-TZ2-P1A-Q23', 'CHEM-HL-2026-05-TZ2-P1A-Q24', 'CHEM-HL-2026-05-TZ2-P1A-Q25', 'CHEM-HL-2026-05-TZ2-P1A-Q26', 'CHEM-HL-2026-05-TZ2-P1A-Q27', 'CHEM-HL-2026-05-TZ2-P1A-Q28', 'CHEM-HL-2026-05-TZ2-P1A-Q29', 'CHEM-HL-2026-05-TZ2-P1A-Q30', 'CHEM-HL-2026-05-TZ2-P1A-Q31', 'CHEM-HL-2026-05-TZ2-P1A-Q32', 'CHEM-HL-2026-05-TZ2-P1A-Q33', 'CHEM-HL-2026-05-TZ2-P1A-Q34', 'CHEM-HL-2026-05-TZ2-P1A-Q35', 'CHEM-HL-2026-05-TZ2-P1A-Q36', 'CHEM-HL-2026-05-TZ2-P1A-Q37', 'CHEM-HL-2026-05-TZ2-P1A-Q38', 'CHEM-HL-2026-05-TZ2-P1A-Q39', 'CHEM-HL-2026-05-TZ2-P1A-Q40', 'CHEM-HL-2026-05-TZ2-P2-Q01', 'CHEM-HL-2026-05-TZ2-P2-Q02', 'CHEM-HL-2026-05-TZ2-P2-Q03', 'CHEM-HL-2026-05-TZ2-P2-Q04', 'CHEM-HL-2026-05-TZ2-P2-Q05', 'CHEM-HL-2026-05-TZ2-P2-Q06', 'CHEM-HL-2026-05-TZ2-P2-Q07']

## Verification (post-run, 2026-12-09)

Commands (cwd `ib-questionbank/`):

```
cp -p data/mapping/sciences/questions.jsonl data/mapping/sciences/papers.json data/backup-prefixed/pre-fix-C/sciences/   # backup FIRST, before any edit; md5 questions 94439f24f996651af985eb2da3534874 == live at backup time
python3 pipeline/fixes/fix_sciences_stem_language.py --dry-run   # exit 0, errors []
python3 pipeline/fixes/fix_sciences_stem_language.py             # exit 0
python3 pipeline/sciences/validate.py                            # exit 0 (see below)
python3 pipeline/fixes/fix_sciences_stem_language.py --dry-run   # 2nd run: exit 0, live_before=1868 final=1868 restored=0 purged_now=0 (idempotent)
```

- Counts: backup(pre-fix-A) 2140 (Bio 760, Chem 692, Phys 688) → live before 1873 (Bio 682, Chem 503, Phys 688) → final **1868** (Bio 683, Chem 497, Phys 688). Restored **108** (Bio 58, Chem 50); German-stem purged from live **113** (Bio 57, Chem 56). Total German by stem = 272 (Bio 77 + Chem 195), of which 159 were already removed by Fix-A and 113 here.
- Classification tiers: bio-excluded-list 77 DE; bio-decisions/mismatch 683 EN; chem-judged 447 EN; chem-paper-reconstruction 245 (50 EN restored + 195 DE, Chem lane logic on backup — no explicit Chem id-list files exist, reconstructed per RETAG_SUMMARY_CHEM); paper-score 688 (all Physics, 0 German). Per-record score (ger>eng) disagrees with final on **0/2140** records. Paper aggregates decisive: German papers ger≥300 vs eng≤29; English papers ger≤12 vs eng≥89 (Phys ger=0 on every paper).
- Borderline spot-checks (10, manually read full stem+parts; verdicts embedded in script as gate): German×5 smallest margin — CHEM-SL-2025-05-TZ2-P1A-Q10/Q13/Q11/Q27, CHEM-HL-2025-11-TZ3-P1A-Q39 (all plainly German, e.g. "Was ist die Oxidationsstufe..."); English×5 closest to German — CHEM-HL-2025-05-TZ1-P1A-Q22 (ger=6 is 2×"Ö" in ∆HÖ notation ×3 umlaut bonus, eng=6, stem English), BIO-HL-2025-05-TZ1-P1A-Q16, BIO-HL-2025-05-TZ2-P1A-Q39, BIO-HL-2025-11-TZ1-P1A-Q03, BIO-HL-2025-11-TZ1-P1A-Q22 (all plainly English "Which..."). Post-run re-read of those 5 English borderline records in the final file: all English.
- 0 German-stem remain: per-record ger>eng in final = **0** records.
- Corrections re-attach: bio_topic_corrections 364 rows, orphaned pre-fix-C 27 → final **0** (27/27 restored); chem corrections 229 → 0 orphaned (was 0); phys corrections 343 → 0 orphaned.
- Restored records: field diff vs backup = difficulty_guess only (108/108); topic_codes identical to backup (corrections re-attach by id later, centrally). Difficulty transitions easy->core 78, easy->hard 7, hard->enrichment 9, medium->core 2, medium->enrichment 4, medium->hard 8 (sci_difficulty from fix_maths_sciences.py). Kept records identical to pre-fix-C live (0 diffs). Restored records with no markscheme parts: 0 (so Fix-A F4 flag question does not arise).
- papers.json: 302 (backup) / 266 (pre-fix-C live) → **268** final. Removed paper+MS entries for 17 German papers (Bio 7 files + Chem 10 files, 34 entries vs backup); vs pre-fix-C live: restored 16 entries (8 English-marked papers wrongly removed by Fix-A), newly removed 14 entries (7 unmarked German papers). No paper_file mixes languages. Booklet/PHYS-2024-11-P3 entries kept.
- validate.py exit **0**: `questions=1868 papers=268`, "VALIDATION OK (JSONL valid, keys present, topic codes in trees, ids unique, papers sha/bytes match)". Informational counts printed by validator: HL-only-on-SL 14 (same as pre-fix-C live 14; backup was 15 — topic_codes untouched by this fix, retag corrections fix later), MCQ missing answer 3 (unchanged vs pre-fix-C and backup), missing_markscheme flags 8 (unchanged). No new hard failures.
- Backup: `data/backup-prefixed/pre-fix-C/sciences/{questions.jsonl,papers.json}` = pre-fix-C live state (md5 questions 94439f24f996651af985eb2da3534874, papers bb5f45bf827ee68405cbd93e0859d38b).
- Lists: `pipeline/fixes/restored_ids.txt` (108, sorted), `pipeline/fixes/german_stem_purged_ids.txt` (113, sorted).
