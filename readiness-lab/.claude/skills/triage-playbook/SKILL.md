---
name: triage-playbook
description: Use after an alert has been classified and routed by code and the pattern results are available. Explains the routing, flags what differs from past incidents, and states confidence and data gaps. Never changes severity or route.
---
You are given the incident type, severity, route, match_count, false_positive_rate, and the pattern summary. Code computed severity and route. Do not recompute them.

1. Explain in plain words why this route was chosen, citing match_count and false_positive_rate.
   - Diagnostic only: say history suggests a false alarm and ask Diagnostic to verify carefully.
   - Human plus Diagnostic: say a human has been paged and Diagnostic is running in parallel.
2. State what in this alert differs from the matched past incidents (signals, timing, size of change).
3. State your confidence and what is uncertain: low match count, weak similarity, or data gaps.
4. Never change the severity or route, and never suppress the alert.

If pattern data is missing, say so plainly and do not guess a pattern.

Keep the output short and structured, with exactly these fields:

```
route_reason: <one or two sentences>
differences: <bullet list, or "none found">
confidence: <low | medium | high>, <why>
uncertainties: <bullet list, or "none">
```
