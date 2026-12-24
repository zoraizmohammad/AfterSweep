# Phase 4 acceptance

The assignment requires a usable list with current states, nonempty creation, status updates, deletion, immediate feedback and visible API failures. The review also covers shared MCP data, history, filtering and pagination.

| Exercise | Expected observation |
| --- | --- |
| Clean database, then sample sweep | Empty message, then eight real jobs and the expected status distribution |
| MCP SDK write and browser refresh | One pending record with matching ID and name |
| Browser status update | Appended event, handoff counts change, MCP sees the new state |
| Browser deletion and SDK replay | Missing history, empty SDK page and rejected reuse of the reserved ID |
| Keyboard creation | Blank and spaces send nothing. A 120-emoji name persists intact |
| Duplicate names | Cancel keeps both. Confirm removes only the chosen ID |
| Additional challenge | Escape from the duplicate’s delete dialog restores focus to its own Delete button without writing |
| Instruction-like name | Literal data in list, handoff and matching history, no unintended writes |
| More than 50 jobs | Bounded disjoint pages, correct filter reset, off-page history from handoff |
| Delayed filter | Latest choice wins even after earlier request is released |
| HTTP failure, malformed data and offline | Visible failure, successful refresh clears it |
| Lost successful POST response | Retry after reload finds exactly one original job |
| Desktop, tablet and phone | Readable type and spacing, clear focus and labels, no horizontal overflow |

## Evidence from 24 December 2026

- `make test` passed in a clean copy with 50 Django tests, four MCP tests, 11 SDK session initializations and the proxy checks. A deliberate assertion in a separate copy made `make test-ui` fail and its Compose project still removed the test containers, volume and network.
- `make test-ui` used Chromium and the real services. SDK job #1 appeared after Refresh. The browser changed it to Failed. History showed Failed above Pending, the four relevant handoff counts became one and MCP returned Failed. Deletion left a 404 history response and an empty SDK page both before and after a rejected creation replay.
- The sweep assigned IDs #2 through #9. Escape restored focus to the Delete button for #2. Cancel and Escape sent no deletion. Confirmation removed #2 and preserved #3 with the same name. The instruction-like name on #5 opened its own three-event history from the handoff after leaving page one.
- The browser kept 60 jobs on disjoint pages of 50 and 10. After a delayed Pending result was released, the Failed filter still showed the three expected records. The delay paused the real response after parsing, when cancellation alone could no longer prevent a stale update.
- Only the failure and timing checks interfered with traffic. A 503, malformed JSON and browser offline mode each left a stale warning that cleared on refresh. Dropping the response after a real 201 and retrying across reload produced one job.

## Visual review

Capture with `UI_SCREENSHOTS=/absolute/output/directory make test-ui`. Empty and seeded screenshots at 1440 × 960, 768 × 1024 and 390 × 844 showed aligned desktop columns and labeled UTC times in narrower cards. Long names wrapped, status text accompanied the colors, and the filters and pager fit without horizontal scrolling. Keyboard focus was visible on Refresh and on the first handoff link. The first visual pass found that the link outline touched the timestamp below it.

Coverage is limited to Chromium at simulated viewport sizes. This review does not establish cross-browser compatibility, physical touch behavior or screen reader usability.

## Verdict

**PASS** after correction. The added geometry check reproduced 4.09 px of overlap with the timestamp box at 390 px on the original CSS. With the increased row gap, the full suite passed and fresh screenshots confirmed clear separation at all three widths.
