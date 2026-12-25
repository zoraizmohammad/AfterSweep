# How I directed Codex on AfterSweep

I split the assignment into five phases and worked one scoped request at a time. I described what a reviewer should be able to do, what could go wrong and where to stop. For example, I asked for a clean `make test` before building job operations, then required the dashboard and the agent to agree on the same records.

## One coordinator, four specialists and an independent judge

```mermaid
flowchart TD
    Me["Mohammad Zoraiz"]
    Lead["Codex orchestrator"]
    Judge["Independent judge"]
    Team["Engineering team"]
    Me -->|Scope| Lead
    Lead -->|Questions| Me
    Lead -->|Test or retest| Judge
    Judge -->|Verdict| Lead
    Lead -->|Task or fix| Team
    Team -->|Evidence| Lead
    Team --- Infra["Infrastructure"]
    Team --- Data["Django and PostgreSQL"]
    Team --- Tools["MCP and skill"]
    Team --- UI["Frontend and product"]
```

I kept these [development roles](.codex/agents/) separate from the [read-only reporting skill](.agents/skills/shift-brief/SKILL.md). An engineer asking for an overnight report needs only the skill and live MCP tools.

## How a change moved through review

1. **Define success first.** The judge wrote expected outcomes from the brief and my request before implementation. It owned acceptance tests and benchmarks and never edited production code.
2. **Divide the work.** The orchestrator assigned distinct files and ran independent work in parallel when practical. Infrastructure owned Docker and Make, the backend specialist owned records and REST, the MCP specialist owned tools and skill instructions, and the frontend specialist owned dashboard interactions.
3. **Keep decisions visible.** For a consequential choice, I asked for one question with options, a recommendation and the impact. The optional watcher can flag pending decisions while unrelated work continues.
4. **Retest the original failure.** The orchestrator returned defects to the original owner. The judge reran the same check and added a fresh challenge at each phase boundary before issuing **PASS**, **FAIL** or **BLOCKED**.
5. **Leave a checkpoint.** Only the orchestrator integrated changes, updated the [engineering log](handoff.md), reviewed the staged diff and committed. I could resume from the recorded result and next action.

## A failure the status label couldn't show

I asked what would happen if an engineer recorded **Failed** twice and lost the second response. The judge dropped a successful reply. Job #63 still showed Failed, but its history had gained event #86. Following the original advice to check the list could lead to a third submission.

The frontend specialist added **View history** to the warning. On rerun, the judge verified one PATCH and one new event. The action also opened the right history after a Running update removed the job from the Failed filter.

[Browser evidence](dev/ui/review.md#lost-status-response--25-december-2026) · [Later intermittent results](handoff.md#2026-12-25--p5--submission-documentation-and-independent-review) · [Working rules](AGENTS.md)
