# Answer key (do not open before you finish the mock)

| Q | Domain | Task statement | Answer |
|---|---|---|---|
| 1 | D1 | 1.4 | B |
| 2 | D1 | 1.4 | C |
| 3 | D1 | 1.5 | A |
| 4 | D2 | 2.2 | D |
| 5 | D5 | 5.1 | A |
| 6 | D5 | 5.2 | A |
| 7 | D3 | 3.1 | D |
| 8 | D3 | 3.2 | C |
| 9 | D3 | 3.3 | B |
| 10 | D3 | 3.4 | C |
| 11 | D3 | 3.5 | B |
| 12 | D1 | 1.2 | B |
| 13 | D1 | 1.3 | D |
| 14 | D2 | 2.1 | A |
| 15 | D2 | 2.3 | D |
| 16 | D5 | 5.3 | A |
| 17 | D1 | 1.1 | D |
| 18 | D1 | 1.7 | A |
| 19 | D2 | 2.4 | C |
| 20 | D2 | 2.5 | B |
| 21 | D5 | 5.4 | B |
| 22 | D1 | 1.6 | C |
| 23 | D3 | 3.6 | C |
| 24 | D4 | 4.1 | D |
| 25 | D4 | 4.5 | B |
| 26 | D4 | 4.6 | A |
| 27 | D4 | 4.2 | B |
| 28 | D4 | 4.3 | D |
| 29 | D4 | 4.4 | A |
| 30 | D5 | 5.5 | C |

## Explanations

**Q1** (D1, task 1.4) - correct: **B**

A prerequisite gate in code gives a deterministic guarantee for a step with financial or account impact. Options A and C improve the odds but remain probabilistic, so a non-zero failure rate stays. D reduces randomness but does not make the rule enforceable. (1.4: programmatic enforcement vs prompt guidance)

**Q2** (D1, task 1.4) - correct: **C**

Humans without transcript access need a compact, actionable handoff: identifiers, root cause, amounts, actions taken and a recommendation. A raw transcript fails the three-minute constraint, B pushes rework onto the customer, and D adds a dependency the escalation was meant to remove. (1.4: structured handoff protocols)

**Q3** (D1, task 1.5) - correct: **A**

A PostToolUse hook transforms heterogeneous results deterministically and works even for backends you do not control. B and D leave conversion to the model on every call, and C is slow and impossible for the vendor service. (1.5: PostToolUse data normalisation)

**Q4** (D2, task 2.2) - correct: **D**

Structured error metadata lets the agent retry transient faults, fix validation problems, and explain business-rule refusals without retrying. Under a uniform message (C) the agent cannot tell policy errors from outages, A makes the wasted retries worse, and B discards recoverable cases. (2.2: structured error responses)

**Q5** (D5, task 5.1) - correct: **A**

Progressive summarisation turns exact values and commitments into vague prose. Extracting transactional facts into a dedicated block that is always included preserves them. B delays the problem, C worsens it, and D relies on the agent knowing that it forgot. (5.1: case-facts block)

**Q6** (D5, task 5.2) - correct: **A**

An explicit request for a human is honoured immediately. Offering to resolve first is for customers who are merely frustrated, not those who ask for a person. Sentiment is an unreliable proxy, and questioning the customer delays what they asked for. (5.2: escalation triggers)

**Q7** (D3, task 3.1) - correct: **D**

~/.claude/CLAUDE.md applies only to that user. Team conventions belong in project-level configuration under version control. settings.local.json is also personal and normally git-ignored, and neither /compact nor model pinning changes which files load. (3.1: CLAUDE.md hierarchy)

**Q8** (D3, task 3.2) - correct: **C**

context: fork runs the skill in an isolated sub-agent context so verbose output stays out of the main session, and allowed-tools restricts it to read-only tools. CLAUDE.md is always loaded, a default-tools skill could still edit files, and manual clearing is fragile. (3.2: skills frontmatter)

**Q9** (D3, task 3.3) - correct: **B**

Path-scoped rules with glob patterns load conditionally by file path, however many directories match, including future ones. Root CLAUDE.md always loads, per-directory files must be copied and only cover their own directory, and a skill depends on someone invoking it. (3.3: path-specific rules)

**Q10** (D3, task 3.4) - correct: **C**

A single-function fix with a clear trace and clear intent is well scoped; planning adds overhead. The others involve many files, architectural choices, or several valid approaches, where plan mode helps avoid rework. (3.4: plan mode vs direct execution)

**Q11** (D3, task 3.5) - correct: **B**

The interview pattern is meant for unfamiliar domains where you do not know what you do not know. A spec (A) and examples (C) only encode what you already know, and D discovers missed concerns late and expensively. (3.5: interview pattern)

**Q12** (D1, task 1.2) - correct: **B**

The coordinator's job includes deciding which subagents a query needs. A length rule (C) is brittle, parallelising everything (D) keeps the cost, and turn caps (A) degrade hard queries without fixing routing. (1.2: dynamic subagent selection)

**Q13** (D1, task 1.3) - correct: **D**

Subagents do not inherit the coordinator's history or share memory, so the findings, with their metadata, must be placed in the prompt. A tells it to cite sources it cannot see, and B and C do not exist or do not address the missing context. (1.3: explicit context passing)

**Q14** (D2, task 2.1) - correct: **A**

System prompt wording can create unintended keyword associations that outrank good descriptions. The root cause is the instruction. More descriptions or examples compete with it, and forcing a tool would also break wiki queries. (2.1: keyword-sensitive prompt wording)

**Q15** (D2, task 2.3) - correct: **D**

Fewer, role-relevant tools reduce decision complexity and prevent out-of-role misuse. Better descriptions help but leave the problem, "any" does not constrain which tool, and a router adds machinery that scoping avoids. (2.3: scoped tool distribution)

**Q16** (D5, task 5.3) - correct: **A**

Access failures and valid empty results mean different things for recovery. Collapsing them in either direction (B, C) or aborting the run (D) hides information or wastes the rest of the work. (5.3: access failure vs empty result)

**Q17** (D1, task 1.1) - correct: **D**

The loop should be driven by stop_reason. Natural-language markers, text presence and arbitrary caps as the main stopping mechanism are the anti-patterns. A "done" flag (C) is another model-emitted signal in place of the protocol's own. (1.1: agentic loop lifecycle)

**Q18** (D1, task 1.7) - correct: **A**

When most prior context is still valid, resume and inform the agent of specific changes for targeted re-analysis. B and D ignore stale results, and C injects out-of-date conclusions about the changed files. (1.7: resumption with change notification)

**Q19** (D2, task 2.4) - correct: **C**

Shared tooling goes in project-scoped .mcp.json with credentials from environment variables, so no secret is committed; personal servers go in user scope, and both are available together. Inline tokens leak, and user-level only setups are not shared. (2.4: MCP scoping and env expansion)

**Q20** (D2, task 2.5) - correct: **B**

Grep searches file contents; the right method is to find direct uses, find the wrappers and their exported names, then search for each name. Glob matches file names only, and reading whole directories wastes context. (2.5: Grep vs Glob and tracing wrappers)

**Q21** (D5, task 5.4) - correct: **B**

This is context degradation in a long session. A scratchpad plus subagent delegation preserves specifics while keeping the main context lean. Restarting loses findings, and a bigger window or an exhortation does not stop degradation. (5.4: large codebase context management)

**Q22** (D1, task 1.6) - correct: **C**

Open-ended tasks suit adaptive decomposition: explore, prioritise, and revise as new dependencies surface. Fixed chains suit predictable multi-aspect work; A, B and D ignore what is learned along the way. (1.6: adaptive decomposition)

**Q23** (D3, task 3.6) - correct: **C**

The CLI's --output-format json with --json-schema yields machine-parseable findings. A prompt instruction alone is not enforcement, --verbose adds noise, and a second call adds cost and another failure point. (3.6: structured CI output)

**Q24** (D4, task 4.1) - correct: **D**

Specific categorical criteria improve precision; vague conservatism and self-reported confidence do not, as the model is already confident about the style noise. Trust is restored by removing noisy categories. (4.1: explicit criteria and false positives)

**Q25** (D4, task 4.5) - correct: **B**

custom_id identifies exactly which requests failed, so only those are resubmitted, modified to fix the cause (chunking). Resubmitting everything wastes cost and moving it all to synchronous calls loses the 50% saving on a latency-tolerant job. (4.5: batch failure handling)

**Q26** (D4, task 4.6) - correct: **A**

A model that just generated the code retains its reasoning and is less likely to challenge it. An independent instance reviews with fresh eyes. More thinking, scepticism prompts or checklists stay inside the same biased context. (4.6: independent review instances)

**Q27** (D4, task 4.2) - correct: **B**

Few-shot examples demonstrate ambiguous-case handling and generalise to similar phrasing. A required field encourages fabrication, a regex covers only known phrases, and repeating the rules does not demonstrate the judgment. (4.2: few-shot for ambiguous extraction)

**Q28** (D4, task 4.3) - correct: **D**

"any" guarantees a tool call and still lets the model pick the right schema. Forcing one tool would misclassify the other types, "auto" permits text, and a retry loop works around a setting that already solves it. (4.3: tool_choice options)

**Q29** (D4, task 4.4) - correct: **A**

Retry with error feedback works for format and structural or semantic errors. It cannot recover information absent from the source. Extracting calculated and stated totals also helps flag discrepancies. (4.4: validation-retry limits)

**Q30** (D5, task 5.5) - correct: **C**

An aggregate figure can hide weak segments. Accuracy must be checked per document type and field, confidence calibrated against labelled data, and stratified samples of high-confidence output kept to catch novel errors. (5.5: human review and calibration)
