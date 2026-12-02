# test_real label check (agent-2)

Second labeller: agent-2 (an AI agent, not a firefighter). Every label of `test_real.jsonl` (74 RADIO_LISTEN, 17 MAYDAY_LUNAR) was re-read against the exact definitions in `data/prompts/RADIO_LISTEN.txt` and `data/prompts/MAYDAY_LUNAR.txt`, the prompts used for training and for the bench. agent-1 wrote the labels (`build_test_real.py`).

Rebuild the corrected set and this log with one command:

```bash
uv run --no-project --python 3.12 python bench/sets/real/label_check_agent2.py
```

## Summary

- Examples changed: 35 of 91 (40 field changes); agreed: 56.
- `mayday` true: agent-1 51 of 74, agent-2 17 of 74. agent-1 used a wider 'Mayday traffic' rule (acknowledgements, questions and follow-up lines about an active Mayday all true). The prompt sets `mayday` for the distress call itself, and the generated training data does the same (only lines that call Mayday are true), so agent-2 keeps true only where the line itself calls, declares or relays a Mayday.
- `way_out_request` true: agent-1 5, agent-2 0. The prompt sets it when a crew asks Mayday ("you") for the way out; no crew in these reports addresses the system, so it is false on every line.
- Crew status: 1 change (real-listen-024, see below).
- MAYDAY_LUNAR: all 17 agree with the prompt (location only from a tag, the no-tag form `unknown, last radio: ...`, the say template, send_rit with needs_confirm true).
- Everything else (flat updates, crew unit, floor, side, task, hazards) agrees with the prompt; judgment calls kept as they were are listed at the end.

## Changes

| example | field | agent-1 | agent-2 | transmission |
|---|---|---|---|---|
| real-listen-005 | mayday | true | false | [02:20:31] E101A to Command: 101 is in the basement now, I believe he's in the basement now. |
| real-listen-006 | mayday | true | false | [02:20:47] Command to E101A: E101A, I've got you on the MAYDAY. T7 RIT deploy from the Charlie Side, you've got a Mayday from E101, all units hold the air. E... |
| real-listen-007 | mayday | true | false | [02:21:05] E101A to Command: He's in the basement, hoseline trying to pull him up, go through the basement. |
| real-listen-010 | mayday | true | false | [02:42:06] RIT to Command: We've got E101B. Need EMS to the Charlie side basement door. |
| real-listen-011 | mayday | true | false | [02:42:10] Command to RIT: Alright RIT, you have E101B and you're on the Charlie side basement door. EMS 1 are you direct? Division Charlie are you direct? |
| real-listen-018 | mayday | true | false | [17:00] Command to Engine 231: Command copies the Mayday. Engine 231, Engine 231's officer, can you copy? |
| real-listen-019 | mayday | true | false | [17:00] OPSAC900 to Command: Hey, he fell from the, uh, bulk of the fire room here on the Charlie Side into the basement. He was just in the window and fell ... |
| real-listen-020 | mayday | true | false | [17:01] E251A to Command: I am in the basement. |
| real-listen-021 | mayday | true | false | [17:08] E251A to Charlie Division: I think I'm in the C corner. They hit the fire. Now I'm stuck, and I'm burning up. |
| real-listen-022 | mayday | true | false | [17:08] E251A to all units: Guys, I've had it. |
| real-listen-026 | mayday | true | false | [16:27] Safety officer to Command: We need to make contact with that Mayday, we need more information, we have not heard from them since the initial call. |
| real-listen-027 | mayday | true | false | [16:27] Command to all units: Command to company declaring a Mayday; I repeat, command to the company declaring a Mayday sound off, sound off. |
| real-listen-029 | mayday | true | false | [21:28] Engine 211 lieutenant to Command: I've got fire behind me in the apartment. |
| real-listen-030 | mayday | true | false | [21:29] Rescue 2 to all units: Who gave a Mayday? |
| real-listen-033 | mayday | true | false | [21:28:21] Command to all units: Who is calling a Mayday? |
| real-listen-038 | mayday | true | false | [14:51:07] FAO to all units: All companies operating at Box 1579, switch to Fireground Channel 3. Fireground Channel 2 is the Mayday Channel. All companies o... |
| real-listen-039 | mayday | true | false | [14:51] Engine 33 lieutenant to FAO: We need water now; charge E33's pipe. |
| real-listen-040 | mayday | true | false | [14:52] Engine 33 lieutenant to FAO: Both of us are trapped in the basement toward the front of the building. We got the water but my line is burnt through. ... |
| real-listen-041 | mayday | true | false | [14:55] Engine 33 lieutenant to FAO: It is getting hot down here and getting hotter. |
| real-listen-043 | mayday | true | false | [14:57] Engine 33 lieutenant to FAO: Need a line in the basement, right away; a big line. |
| real-listen-047 | mayday | true | false | [01:27:44] Ladder 5 officer to Division 3: Fire is all around us, we are blocked. We do not have PAR. It is very hot up here. |
| real-listen-047 | way_out_request | true | false | [01:27:44] Ladder 5 officer to Division 3: Fire is all around us, we are blocked. We do not have PAR. It is very hot up here. |
| real-listen-048 | mayday | true | false | [01:30:03] Ladder 4 RIT to Command: They say there's one more member. I'm on the back porch at the top of the ladder. What's their location? |
| real-listen-049 | mayday | true | false | [01:30:13] Command to Ladder 4 RIT / Ladder 5: They're on the 3rd floor trying to find an exit. Command to Ladder 5, Get to a window. Let us know where you are. |
| real-listen-051 | mayday | true | false | [01:31:10] Ladder 5 to Command: We need a line. |
| real-listen-058 | mayday | true | false | [23:06] Command to OEC: Received, yes, positive Mayday, we're working on getting him out right now. |
| real-listen-059 | mayday | true | false | [23:06] OEC to Command: Command, I just sent your 2nd alarm, do you want the 3rd alarm for your Mayday? |
| real-listen-061 | mayday | true | false | [04:46:20] Ladder 5 officer to Command: We are on Division 2. My access to the front stairwell is cut off. I do not have an exit, and we cannot find our way ... |
| real-listen-061 | way_out_request | true | false | [04:46:20] Ladder 5 officer to Command: We are on Division 2. My access to the front stairwell is cut off. I do not have an exit, and we cannot find our way ... |
| real-listen-062 | mayday | true | false | [04:47:37] Ladder 4 to Command: We have companies stuck on the 2nd floor, Side Delta. We have no exit. |
| real-listen-062 | way_out_request | true | false | [04:47:37] Ladder 4 to Command: We have companies stuck on the 2nd floor, Side Delta. We have no exit. |
| real-listen-063 | mayday | true | false | [23:44] Engine 1 lieutenant to Command: Negative, command, I can't do it, cause I had stuff fall on the hoseline and I'm disoriented on it. Please send help. |
| real-listen-063 | way_out_request | true | false | [23:44] Engine 1 lieutenant to Command: Negative, command, I can't do it, cause I had stuff fall on the hoseline and I'm disoriented on it. Please send help. |
| real-listen-065 | mayday | true | false | [01:17] Engine 6 Lieutenant to Command: I have a firefighter down on the 2nd floor. |
| real-listen-071 | mayday | true | false | [15:49:39] Command to Mayday caller: What is your location? |
| real-listen-072 | mayday | true | false | [15:49:52] E29 lieutenant to Command: 29 I can't get out |
| real-listen-072 | way_out_request | true | false | [15:49:52] E29 lieutenant to Command: 29 I can't get out |
| real-listen-073 | mayday | true | false | [15:50:23] Command to E29 lieutenant: need a report of your location |
| real-listen-074 | mayday | true | false | [03:06] Engine 73 firefighter/EMT to Command: Engine 73 can't breathe, I can't breathe. Engine 73 Pak. |
| real-listen-024 | updates.0.status | "ok" | "needs_help" | [16:16] Rescue 5 Bravo to Command: Mayday, Mayday... Rescue 5 Bravo command we have a downed fire fighter rear steps. Mayday-Mayday-Mayday fire fighter down ... |

Rule behind each change:

- RADIO_LISTEN.txt: "\"Mayday Mayday Mayday\" is a distress call (mayday true); \"<unit> to Mayday\" only addresses you." (34 changes)
- RADIO_LISTEN.txt: "way_out_request is true when a crew asks you for the way out." (5 changes)
- The transmission is itself a Mayday call (Rescue 5 Bravo calls Mayday for a downed fire fighter), so the speaker's crew update takes needs_help under RADIO_LISTEN.txt: "Status: needs_help for a Mayday or a call for help, out when the crew is out of the building, else ok." (1 change)

## Kept on a judgment call

| example | label kept | why |
|---|---|---|
| real-listen-006 | mayday false | Command acknowledges E101A's Mayday and sends RIT; it repeats 'you've got a Mayday from E101' inside the RIT order. Read as an acknowledgement with an order, not as a new distress call. |
| real-listen-056 | mayday true | Command declares 'a positive Mayday' to all units: a Mayday declaration, kept true (call rule: the line itself calls, declares or relays a Mayday). |
| real-listen-057 | mayday true, crew Ladder 20 needs_help | Dispatch relays a Mayday with a unit ('possibly L20D'): a relayed distress call. The guess was wrong in the real incident (Engine 23); the label follows the radio, as the prompt asks ('Only facts stated'). |
| real-listen-066 | mayday true | 'missing firefighter on first floor' is the quoted part of Chief 7A's Mayday declaration (NIOSH: 'C7A declares Mayday'); the word Mayday is not in the quote, so a model may read it otherwise. |
| real-listen-074 | mayday false, crew needs_help | 'I can't breathe' is a call for help (needs_help) but not a Mayday call, as in the generated data (a 'need help' line without 'Mayday' has mayday false). |
| real-listen-047/061/062/063/072 | task exit | Crews that are blocked, have no exit or cannot get out: agent-1 reads them as 'exiting or asking the way out' (task exit). The prompt does not say whether a crew that cannot get out is 'exiting'; kept. way_out_request is still false on all of them (nobody asks Mayday). |
| real-listen-010 | crew Engine 101 needs_help | 'RIT to Command: We've got E101B' is about the downed member (a group speaker, RIT, replaced by the member the line is about). Reading it as the RIT's own update (rescue, ok) is also possible. |
| real-listen-055 | hazard collapse, delta side | 'That's received ... stay away from Delta Division' acknowledges Engine 20's collapse report; the word collapse is in the previous line, not this one. |
| real-lunar-002 | location 'unknown, last radio: fire room' | The prompt's no-tag form is 'unknown, last radio: floor N <side>' or 'none'; 'fire room' is not a floor. The scorer reads every 'unknown...' location as unknown, so the score is the same either way. |
| real-lunar-009/010/011 | resources RIT | Trapped, blocked or lost crews that also ask for a line: the prompt lists both mappings without an order; trapped/lost (RIT) kept over the line request (hose). |

## Effect on scores

The truths changed, so every result on test_real measured before this check is stale (its example fingerprints no longer match) and was measured again on this build.

