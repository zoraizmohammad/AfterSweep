# A 90-second walkthrough

Before presenting, start the full local stack with `make up`, then `make seed` in
a disposable installation. Have the [local dashboard](http://127.0.0.1:8080),
[connected Codex workspace](../README.md#install-the-read-only-shift-brief-in-codex)
and a terminal ready. Authenticate the client in advance. Prepare a fresh
request ID for the [keyed POST](../README.md#retry-a-creation-safely).
The timings are a speaking guide. Allow extra time for live model responses.

| Time | Show and tell |
| --- | --- |
| 0–15 s | Open [AfterSweep on Vercel](https://aftersweep.vercel.app/). Five failure events affected four jobs. Two still need attention. A third current failure predates the window. |
| 15–35 s | Start the guide. Open both `wing-mesh-17` histories. One completed, the other failed twice. Set the second to Running. Only one recent failure remains open. Both events still count. These edits live in this tab. |
| 35–50 s | Switch to the local Docker dashboard. Its original counts are intact. Identify the same job by the printed seed mapping for reference 102, then apply Running there. Django appends a PostgreSQL event. |
| 50–70 s | In the local agent workspace ask “Use $shift-brief to tell me which jobs failed overnight and which still need attention.” Inspect the live `get_morning_handoff` call. Compare the returned IDs and counts with the local dashboard. If the agent is unavailable, identify the MCP Explorer examples as recordings. |
| 70–90 s | In the terminal send the same local creation POST twice with one fresh key. Compare 201 then 200, the same ID and the replay flag. Refresh the dashboard and inspect one Pending event. This demonstrates the database protection behind MCP creation. No solver starts. |

Keep agent write approval enabled. The write above is a deliberate local REST
demonstration. The evaluated model’s write proposal was blocked before transport.
