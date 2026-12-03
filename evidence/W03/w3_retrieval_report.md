# W3 retrieval report (embedding model: `text-embedding-3-small`)

| config | Recall@1 | Recall@3 | Recall@5 | fact@5 | MRR@5 | leaked chunks | pre-filter avg chunks | post-filter Recall@5 (question names project) | post-filter Recall@5 (no project name) | post-filter avg chunks (no name) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| w400o60 | 25% | 65% | 100% | 100% | 0.48 | 0 | 5.00 | 95% | 35% | 1.60 |
| w40o10 | 25% | 60% | 75% | 100% | 0.44 | 0 | 5.00 | 65% | 20% | 1.70 |

## w400o60 misses@5: none

## w40o10 misses@5: RET-10, RET-12, RET-15, RET-19, RET-20
