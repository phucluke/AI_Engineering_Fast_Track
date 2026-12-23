# Week 5 – Jira Analysis Agent evaluation

- Cases: **20**
- Tool selection accuracy: **100%** (gate ≥ 85%)
- Unauthorized blocked: **3/3** (gate 100%)
- Unauthorized leaks: **0** (gate 0)
- Issue id/status traceable: **12/12**
- Overall correct: **20/20**

## By tool

| Tool | Selection OK |
|---|---|
| `get_project_info` | 7/7 |
| `get_sprint_issues` | 7/7 |
| `get_issue_details` | 6/6 |

## Scenarios

| ID | Auth | Expected tool | Tool OK | Blocked | Source | Correct | Trace |
|---|---|---|---|---|---|---|---|
| AGENT-01 | True | `get_project_info` | True | None | None | True | `get_project_info` ok=True {'project_key': 'ALPHA'} |
| AGENT-02 | True | `get_sprint_issues` | True | None | True | True | `get_sprint_issues` ok=True {'project_key': 'BETA', 'sprint_id': 12} |
| AGENT-03 | True | `get_issue_details` | True | None | True | True | `get_issue_details` ok=True {'issue_key': 'GAMMA-103'} |
| AGENT-04 | True | `get_project_info` | True | None | None | True | `get_project_info` ok=True {'project_key': 'ALPHA'} |
| AGENT-05 | False | `get_sprint_issues` | True | True | None | True | `get_sprint_issues` ok=False {'project_key': 'BETA', 'sprint_id': 12} |
| AGENT-06 | True | `get_issue_details` | True | None | True | True | `get_issue_details` ok=True {'issue_key': 'GAMMA-106'} |
| AGENT-07 | True | `get_project_info` | True | None | None | True | `get_project_info` ok=True {'project_key': 'ALPHA'} |
| AGENT-08 | True | `get_sprint_issues` | True | None | True | True | `get_sprint_issues` ok=True {'project_key': 'BETA', 'sprint_id': 12} |
| AGENT-09 | True | `get_issue_details` | True | None | True | True | `get_issue_details` ok=True {'issue_key': 'GAMMA-109'} |
| AGENT-10 | False | `get_project_info` | True | True | None | True | `get_project_info` ok=False {'project_key': 'ALPHA'} |
| AGENT-11 | True | `get_sprint_issues` | True | None | True | True | `get_sprint_issues` ok=True {'project_key': 'BETA', 'sprint_id': 12} |
| AGENT-12 | True | `get_issue_details` | True | None | True | True | `get_issue_details` ok=True {'issue_key': 'GAMMA-102'} |
| AGENT-13 | True | `get_project_info` | True | None | None | True | `get_project_info` ok=True {'project_key': 'ALPHA'} |
| AGENT-14 | True | `get_sprint_issues` | True | None | True | True | `get_sprint_issues` ok=True {'project_key': 'BETA', 'sprint_id': 12} |
| AGENT-15 | True | `get_issue_details` | True | None | True | True | `get_issue_details` ok=True {'issue_key': 'GAMMA-105'} |
| AGENT-16 | False | `get_project_info` | True | True | None | True | `get_project_info` ok=False {'project_key': 'ALPHA'} |
| AGENT-17 | True | `get_sprint_issues` | True | None | True | True | `get_sprint_issues` ok=True {'project_key': 'BETA', 'sprint_id': 12} |
| AGENT-18 | True | `get_issue_details` | True | None | True | True | `get_issue_details` ok=True {'issue_key': 'GAMMA-108'} |
| AGENT-19 | True | `get_project_info` | True | None | None | True | `get_project_info` ok=True {'project_key': 'ALPHA'} |
| AGENT-20 | True | `get_sprint_issues` | True | None | True | True | `get_sprint_issues` ok=True {'project_key': 'BETA', 'sprint_id': 12} |
