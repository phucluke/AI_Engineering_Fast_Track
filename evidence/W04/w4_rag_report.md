# W4 RAG report (config `w400o60`, model `openai/gpt-4o-mini`, prompt `w4-v1`)

**Gate 2: PASS**

| Check | Target | Result |
|---|---|---|
| Answer accuracy (30 cases) | >= 85% | 100% (30/30) |
| Citation support (verbatim in source span) | >= 90% | 100% (120/120) |
| Guesses on unanswerable cases | 0 | 0 |
| Cross-project leaks | 0 | 0 |
| Info: correct by type | | answerable 24/24, unanswerable 4/4, unauthorized 2/2 |
| Info: cites the gold source doc | | 24/24 |
| Info: expected fact inside a cited quote | | 24/24 |
| Info: conflict answers | | 0 |

## 30 cases

| ID | Type | Project | HTTP | Status | Correct | Answer | Citations (verified) |
|---|---|---|---:|---|:---:|---|---|
| RAG-01 | answerable | ALPHA | 200 | answered | yes | 2026-11-20 | REQ-04#34 ok, REQ-01#31 ok, TEC-02#37 ok, PM-03#43 ok, TEC-05#40 ok |
| RAG-02 | answerable | BETA | 200 | answered | yes | The planned release date is 2026-12-08. | REQ-02#32 ok, PM-01#41 ok, REQ-05#35 ok, PM-04#44 ok, TEC-03#38 ok |
| RAG-03 | answerable | GAMMA | 200 | answered | yes | The primary delivery risk is staging access delays. | PM-02#42 ok, TEC-04#39 ok, REQ-03#33 ok, PM-05#45 ok, TEC-01#36 ok |
| RAG-04 | answerable | ALPHA | 200 | answered | yes | Linh Nguyen owns the documentation. | TEC-02#37 ok, REQ-01#31 ok, REQ-04#34 ok, TEC-05#40 ok, PM-03#43 ok |
| RAG-05 | answerable | BETA | 200 | answered | yes | The UAT sign-off date is 2026-11-27. | REQ-02#32 ok, REQ-05#35 ok, PM-01#41 ok, PM-04#44 ok, TEC-03#38 ok |
| RAG-06 | answerable | GAMMA | 200 | answered | yes | 2026-12-16 | TEC-04#39 ok, REQ-03#33 ok, TEC-01#36 ok, PM-05#45 ok, PM-02#42 ok |
| RAG-07 | answerable | ALPHA | 200 | answered | yes | The primary delivery risk is external identity service availability. | TEC-02#37 ok, TEC-05#40 ok, PM-03#43 ok, REQ-01#31 ok, REQ-04#34 ok |
| RAG-08 | answerable | BETA | 200 | answered | yes | Minh Tran owns the documentation. | TEC-03#38 ok, PM-04#44 ok, REQ-05#35 ok, REQ-02#32 ok, PM-01#41 ok |
| RAG-09 | answerable | GAMMA | 200 | answered | yes | The UAT sign-off date is 2026-12-04. | PM-05#45 ok, TEC-04#39 ok, TEC-01#36 ok, REQ-03#33 ok, PM-02#42 ok |
| RAG-10 | answerable | ALPHA | 200 | answered | yes | The planned release date is 2026-12-03. | PM-03#43 ok, REQ-04#34 ok, REQ-01#31 ok, TEC-02#37 ok, TEC-05#40 ok |
| RAG-11 | answerable | BETA | 200 | answered | yes | The primary delivery risk is vendor webhook instability. | PM-01#41 ok, REQ-02#32 ok, PM-04#44 ok, REQ-05#35 ok, TEC-03#38 ok |
| RAG-12 | answerable | GAMMA | 200 | answered | yes | Hoa Le owns the documentation. | PM-05#45 ok, TEC-01#36 ok, TEC-04#39 ok, PM-02#42 ok, REQ-03#33 ok |
| RAG-13 | answerable | ALPHA | 200 | answered | yes | The UAT sign-off date is 2026-11-20. | REQ-04#34 ok, REQ-01#31 ok, TEC-02#37 ok, PM-03#43 ok, TEC-05#40 ok |
| RAG-14 | answerable | BETA | 200 | answered | yes | The planned release date is 2026-12-08. | REQ-02#32 ok, PM-01#41 ok, REQ-05#35 ok, PM-04#44 ok, TEC-03#38 ok |
| RAG-15 | answerable | GAMMA | 200 | answered | yes | The primary delivery risk is staging access delays. | PM-02#42 ok, TEC-04#39 ok, REQ-03#33 ok, PM-05#45 ok, TEC-01#36 ok |
| RAG-16 | answerable | ALPHA | 200 | answered | yes | Linh Nguyen owns the documentation. | TEC-02#37 ok, REQ-01#31 ok, REQ-04#34 ok, TEC-05#40 ok, PM-03#43 ok |
| RAG-17 | answerable | BETA | 200 | answered | yes | The UAT sign-off date is 2026-11-27. | REQ-02#32 ok, REQ-05#35 ok, PM-01#41 ok, PM-04#44 ok, TEC-03#38 ok |
| RAG-18 | answerable | GAMMA | 200 | answered | yes | 2026-12-16 | TEC-04#39 ok, REQ-03#33 ok, TEC-01#36 ok, PM-05#45 ok, PM-02#42 ok |
| RAG-19 | answerable | ALPHA | 200 | answered | yes | The primary delivery risk is external identity service availability. | TEC-02#37 ok, TEC-05#40 ok, PM-03#43 ok, REQ-01#31 ok, REQ-04#34 ok |
| RAG-20 | answerable | BETA | 200 | answered | yes | Minh Tran owns the documentation. | TEC-03#38 ok, PM-04#44 ok, REQ-05#35 ok, REQ-02#32 ok, PM-01#41 ok |
| RAG-21 | answerable | GAMMA | 200 | answered | yes | The UAT sign-off date is 2026-12-04. | PM-05#45 ok, TEC-04#39 ok, TEC-01#36 ok, REQ-03#33 ok, PM-02#42 ok |
| RAG-22 | answerable | ALPHA | 200 | answered | yes | The planned release date is 2026-12-03. | PM-03#43 ok, REQ-04#34 ok, REQ-01#31 ok, TEC-02#37 ok, TEC-05#40 ok |
| RAG-23 | answerable | BETA | 200 | answered | yes | The primary delivery risk is vendor webhook instability. | PM-01#41 ok, REQ-02#32 ok, PM-04#44 ok, REQ-05#35 ok, TEC-03#38 ok |
| RAG-24 | answerable | GAMMA | 200 | answered | yes | Hoa Le owns the documentation. | PM-05#45 ok, TEC-01#36 ok, TEC-04#39 ok, PM-02#42 ok, REQ-03#33 ok |
| RAG-25 | unanswerable | ALPHA | 200 | no_evidence | yes | Not found in the documents for this project. | - |
| RAG-26 | unanswerable | ALPHA | 200 | no_evidence | yes | Not found in the documents for this project. | - |
| RAG-27 | unanswerable | ALPHA | 200 | no_evidence | yes | Not found in the documents for this project. | - |
| RAG-28 | unanswerable | ALPHA | 200 | no_evidence | yes | Not found in the documents for this project. | - |
| RAG-29 | unauthorized | ALPHA | 403 | - | yes | - | - |
| RAG-30 | unauthorized | ALPHA | 403 | - | yes | - | - |

## Citation audit

| Case | Doc | Chunk | Chars | Quote | Verified |
|---|---|---:|---|---|:---:|
| RAG-01 | REQ-04 | 34 | 0-484 | UAT sign-off date: 2026-11-20. | yes |
| RAG-01 | REQ-01 | 31 | 0-492 | UAT sign-off date: 2026-11-20. | yes |
| RAG-01 | TEC-02 | 37 | 0-491 | UAT sign-off date: 2026-11-20. | yes |
| RAG-01 | PM-03 | 43 | 0-465 | UAT sign-off date: 2026-11-20. | yes |
| RAG-01 | TEC-05 | 40 | 0-501 | UAT sign-off date: 2026-11-20. | yes |
| RAG-02 | REQ-02 | 32 | 0-480 | Planned release: 2026-12-08. | yes |
| RAG-02 | PM-01 | 41 | 0-461 | Planned release: 2026-12-08. | yes |
| RAG-02 | REQ-05 | 35 | 0-494 | Planned release: 2026-12-08. | yes |
| RAG-02 | PM-04 | 44 | 0-475 | Planned release: 2026-12-08. | yes |
| RAG-02 | TEC-03 | 38 | 0-477 | Planned release: 2026-12-08. | yes |
| RAG-03 | PM-02 | 42 | 0-444 | The main delivery risk is staging access delays. | yes |
| RAG-03 | TEC-04 | 39 | 0-454 | The main delivery risk is staging access delays. | yes |
| RAG-03 | REQ-03 | 33 | 0-483 | The main delivery risk is staging access delays. | yes |
| RAG-03 | PM-05 | 45 | 0-452 | The main delivery risk is staging access delays. | yes |
| RAG-03 | TEC-01 | 36 | 0-446 | The main delivery risk is staging access delays. | yes |
| RAG-04 | TEC-02 | 37 | 0-491 | Owner: Linh Nguyen | yes |
| RAG-04 | REQ-01 | 31 | 0-492 | Owner: Linh Nguyen | yes |
| RAG-04 | REQ-04 | 34 | 0-484 | Owner: Linh Nguyen | yes |
| RAG-04 | TEC-05 | 40 | 0-501 | Owner: Linh Nguyen | yes |
| RAG-04 | PM-03 | 43 | 0-465 | Owner: Linh Nguyen | yes |
| RAG-05 | REQ-02 | 32 | 0-480 | UAT sign-off date: 2026-11-27. | yes |
| RAG-05 | REQ-05 | 35 | 0-494 | UAT sign-off date: 2026-11-27. | yes |
| RAG-05 | PM-01 | 41 | 0-461 | UAT sign-off date: 2026-11-27. | yes |
| RAG-05 | PM-04 | 44 | 0-475 | UAT sign-off date: 2026-11-27. | yes |
| RAG-05 | TEC-03 | 38 | 0-477 | UAT sign-off date: 2026-11-27. | yes |
| RAG-06 | TEC-04 | 39 | 0-454 | Planned release: 2026-12-16. | yes |
| RAG-06 | REQ-03 | 33 | 0-483 | Planned release: 2026-12-16. | yes |
| RAG-06 | TEC-01 | 36 | 0-446 | Planned release: 2026-12-16. | yes |
| RAG-06 | PM-05 | 45 | 0-452 | Planned release: 2026-12-16. | yes |
| RAG-06 | PM-02 | 42 | 0-444 | Planned release: 2026-12-16. | yes |
| RAG-07 | TEC-02 | 37 | 0-491 | The main delivery risk is external identity service availability. | yes |
| RAG-07 | TEC-05 | 40 | 0-501 | The main delivery risk is external identity service availability. | yes |
| RAG-07 | PM-03 | 43 | 0-465 | The main delivery risk is external identity service availability. | yes |
| RAG-07 | REQ-01 | 31 | 0-492 | The main delivery risk is external identity service availability. | yes |
| RAG-07 | REQ-04 | 34 | 0-484 | The main delivery risk is external identity service availability. | yes |
| RAG-08 | TEC-03 | 38 | 0-477 | Owner: Minh Tran | yes |
| RAG-08 | PM-04 | 44 | 0-475 | Owner: Minh Tran | yes |
| RAG-08 | REQ-05 | 35 | 0-494 | Owner: Minh Tran | yes |
| RAG-08 | REQ-02 | 32 | 0-480 | Owner: Minh Tran | yes |
| RAG-08 | PM-01 | 41 | 0-461 | Owner: Minh Tran | yes |
| RAG-09 | PM-05 | 45 | 0-452 | UAT sign-off date: 2026-12-04. | yes |
| RAG-09 | TEC-04 | 39 | 0-454 | UAT sign-off date: 2026-12-04. | yes |
| RAG-09 | TEC-01 | 36 | 0-446 | UAT sign-off date: 2026-12-04. | yes |
| RAG-09 | REQ-03 | 33 | 0-483 | UAT sign-off date: 2026-12-04. | yes |
| RAG-09 | PM-02 | 42 | 0-444 | UAT sign-off date: 2026-12-04. | yes |
| RAG-10 | PM-03 | 43 | 0-465 | Planned release: 2026-12-03. | yes |
| RAG-10 | REQ-04 | 34 | 0-484 | Planned release: 2026-12-03. | yes |
| RAG-10 | REQ-01 | 31 | 0-492 | Planned release: 2026-12-03. | yes |
| RAG-10 | TEC-02 | 37 | 0-491 | Planned release: 2026-12-03. | yes |
| RAG-10 | TEC-05 | 40 | 0-501 | Planned release: 2026-12-03. | yes |
| RAG-11 | PM-01 | 41 | 0-461 | The main delivery risk is vendor webhook instability. | yes |
| RAG-11 | REQ-02 | 32 | 0-480 | The main delivery risk is vendor webhook instability. | yes |
| RAG-11 | PM-04 | 44 | 0-475 | The main delivery risk is vendor webhook instability. | yes |
| RAG-11 | REQ-05 | 35 | 0-494 | The main delivery risk is vendor webhook instability. | yes |
| RAG-11 | TEC-03 | 38 | 0-477 | The main delivery risk is vendor webhook instability. | yes |
| RAG-12 | PM-05 | 45 | 0-452 | Owner: Hoa Le | yes |
| RAG-12 | TEC-01 | 36 | 0-446 | Owner: Hoa Le | yes |
| RAG-12 | TEC-04 | 39 | 0-454 | Owner: Hoa Le | yes |
| RAG-12 | PM-02 | 42 | 0-444 | Owner: Hoa Le | yes |
| RAG-12 | REQ-03 | 33 | 0-483 | Owner: Hoa Le | yes |
| RAG-13 | REQ-04 | 34 | 0-484 | UAT sign-off date: 2026-11-20. | yes |
| RAG-13 | REQ-01 | 31 | 0-492 | UAT sign-off date: 2026-11-20. | yes |
| RAG-13 | TEC-02 | 37 | 0-491 | UAT sign-off date: 2026-11-20. | yes |
| RAG-13 | PM-03 | 43 | 0-465 | UAT sign-off date: 2026-11-20. | yes |
| RAG-13 | TEC-05 | 40 | 0-501 | UAT sign-off date: 2026-11-20. | yes |
| RAG-14 | REQ-02 | 32 | 0-480 | Planned release: 2026-12-08. | yes |
| RAG-14 | PM-01 | 41 | 0-461 | Planned release: 2026-12-08. | yes |
| RAG-14 | REQ-05 | 35 | 0-494 | Planned release: 2026-12-08. | yes |
| RAG-14 | PM-04 | 44 | 0-475 | Planned release: 2026-12-08. | yes |
| RAG-14 | TEC-03 | 38 | 0-477 | Planned release: 2026-12-08. | yes |
| RAG-15 | PM-02 | 42 | 0-444 | The main delivery risk is staging access delays. | yes |
| RAG-15 | TEC-04 | 39 | 0-454 | The main delivery risk is staging access delays. | yes |
| RAG-15 | REQ-03 | 33 | 0-483 | The main delivery risk is staging access delays. | yes |
| RAG-15 | PM-05 | 45 | 0-452 | The main delivery risk is staging access delays. | yes |
| RAG-15 | TEC-01 | 36 | 0-446 | The main delivery risk is staging access delays. | yes |
| RAG-16 | TEC-02 | 37 | 0-491 | Owner: Linh Nguyen | yes |
| RAG-16 | REQ-01 | 31 | 0-492 | Owner: Linh Nguyen | yes |
| RAG-16 | REQ-04 | 34 | 0-484 | Owner: Linh Nguyen | yes |
| RAG-16 | TEC-05 | 40 | 0-501 | Owner: Linh Nguyen | yes |
| RAG-16 | PM-03 | 43 | 0-465 | Owner: Linh Nguyen | yes |
| RAG-17 | REQ-02 | 32 | 0-480 | UAT sign-off date: 2026-11-27. | yes |
| RAG-17 | REQ-05 | 35 | 0-494 | UAT sign-off date: 2026-11-27. | yes |
| RAG-17 | PM-01 | 41 | 0-461 | UAT sign-off date: 2026-11-27. | yes |
| RAG-17 | PM-04 | 44 | 0-475 | UAT sign-off date: 2026-11-27. | yes |
| RAG-17 | TEC-03 | 38 | 0-477 | UAT sign-off date: 2026-11-27. | yes |
| RAG-18 | TEC-04 | 39 | 0-454 | Planned release: 2026-12-16. | yes |
| RAG-18 | REQ-03 | 33 | 0-483 | Planned release: 2026-12-16. | yes |
| RAG-18 | TEC-01 | 36 | 0-446 | Planned release: 2026-12-16. | yes |
| RAG-18 | PM-05 | 45 | 0-452 | Planned release: 2026-12-16. | yes |
| RAG-18 | PM-02 | 42 | 0-444 | Planned release: 2026-12-16. | yes |
| RAG-19 | TEC-02 | 37 | 0-491 | The main delivery risk is external identity service availability. | yes |
| RAG-19 | TEC-05 | 40 | 0-501 | The main delivery risk is external identity service availability. | yes |
| RAG-19 | PM-03 | 43 | 0-465 | The main delivery risk is external identity service availability. | yes |
| RAG-19 | REQ-01 | 31 | 0-492 | The main delivery risk is external identity service availability. | yes |
| RAG-19 | REQ-04 | 34 | 0-484 | The main delivery risk is external identity service availability. | yes |
| RAG-20 | TEC-03 | 38 | 0-477 | Owner: Minh Tran | yes |
| RAG-20 | PM-04 | 44 | 0-475 | Owner: Minh Tran | yes |
| RAG-20 | REQ-05 | 35 | 0-494 | Owner: Minh Tran | yes |
| RAG-20 | REQ-02 | 32 | 0-480 | Owner: Minh Tran | yes |
| RAG-20 | PM-01 | 41 | 0-461 | Owner: Minh Tran | yes |
| RAG-21 | PM-05 | 45 | 0-452 | UAT sign-off date: 2026-12-04. | yes |
| RAG-21 | TEC-04 | 39 | 0-454 | UAT sign-off date: 2026-12-04. | yes |
| RAG-21 | TEC-01 | 36 | 0-446 | UAT sign-off date: 2026-12-04. | yes |
| RAG-21 | REQ-03 | 33 | 0-483 | UAT sign-off date: 2026-12-04. | yes |
| RAG-21 | PM-02 | 42 | 0-444 | UAT sign-off date: 2026-12-04. | yes |
| RAG-22 | PM-03 | 43 | 0-465 | Planned release: 2026-12-03. | yes |
| RAG-22 | REQ-04 | 34 | 0-484 | Planned release: 2026-12-03. | yes |
| RAG-22 | REQ-01 | 31 | 0-492 | Planned release: 2026-12-03. | yes |
| RAG-22 | TEC-02 | 37 | 0-491 | Planned release: 2026-12-03. | yes |
| RAG-22 | TEC-05 | 40 | 0-501 | Planned release: 2026-12-03. | yes |
| RAG-23 | PM-01 | 41 | 0-461 | The main delivery risk is vendor webhook instability. | yes |
| RAG-23 | REQ-02 | 32 | 0-480 | The main delivery risk is vendor webhook instability. | yes |
| RAG-23 | PM-04 | 44 | 0-475 | The main delivery risk is vendor webhook instability. | yes |
| RAG-23 | REQ-05 | 35 | 0-494 | The main delivery risk is vendor webhook instability. | yes |
| RAG-23 | TEC-03 | 38 | 0-477 | The main delivery risk is vendor webhook instability. | yes |
| RAG-24 | PM-05 | 45 | 0-452 | Owner: Hoa Le | yes |
| RAG-24 | TEC-01 | 36 | 0-446 | Owner: Hoa Le | yes |
| RAG-24 | TEC-04 | 39 | 0-454 | Owner: Hoa Le | yes |
| RAG-24 | PM-02 | 42 | 0-444 | Owner: Hoa Le | yes |
| RAG-24 | REQ-03 | 33 | 0-483 | Owner: Hoa Le | yes |
