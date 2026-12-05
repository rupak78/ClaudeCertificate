# Claude Certified Architect - Foundations: practice mock, set 1 (30 questions)

Take this blind: do NOT open answer_key.md / answer_key.json until you have finished.
Suggested time: 60 minutes. One correct answer per question. Answer every question.


---

## Scenario: Customer Support Resolution Agent

**Question 1**

Your support agent can call verify_identity and cancel_subscription. Audit logs show that in about 4% of conversations the agent cancels a subscription without ever calling verify_identity, and two of those cancellations hit the wrong account. Which change most reliably closes this gap?

- **A)** Rewrite the system prompt so the identity-check rule is the first instruction, written in capitals, with a short checklist the agent must complete before cancelling.
- **B)** Enforce the ordering in the tool-execution layer: reject any cancel_subscription call unless the session holds a verified customer ID, and return an error telling the agent to verify first.
- **C)** Add six few-shot conversations in which the agent always verifies identity before it cancels anything, including cases where the customer supplies the account number up front.
- **D)** Set the sampling temperature to 0 so the agent follows the system prompt's verification rule consistently across conversations.

**Question 2**

A billing dispute is beyond what the agent can resolve and must go to a human specialist. Specialists work from a queue, have about three minutes per case, and cannot see the agent's conversation transcript. Which handoff best serves them?

- **A)** Attach the full 80-turn transcript so that no detail is lost, and add a one-line note giving the ticket category.
- **B)** Send the customer's sentiment score and the category so the queue can be prioritised, and let the specialist ask the customer for details.
- **C)** Send a structured summary: customer ID, the dispute and amount, what the agent already checked and found, the likely root cause, and a recommended next action.
- **D)** Keep the agent available in the chat so the specialist can ask it questions about the case whenever they need more detail.

**Question 3**

Your agent calls three backend MCP tools. One returns dates as Unix epochs, one as ISO 8601 strings, and one as strings like "03/04/25"; one returns numeric status codes. The agent sometimes mis-orders events and misreads statuses. One backend is a vendor service you cannot change. What is the best fix?

- **A)** Add a PostToolUse hook that normalises timestamps and status codes into one consistent format before the model sees any tool result.
- **B)** Add a paragraph to the system prompt explaining each tool's date format and a table of status codes so the model can convert them itself.
- **C)** Ask each backend team to adopt a common format, and pause the agent's date-based features until they have done so.
- **D)** Give the agent a convert_date tool and instruct it to call that tool every time a date appears in a tool result.

**Question 4**

process_refund returns the text "Operation failed" for every problem. In testing, the agent retried a refund that exceeded the policy limit three times, then told the customer the system was down. What change best fixes this?

- **A)** Raise the retry cap so the agent has more attempts to get the refund through before it gives up, and configure the loop to log each failed attempt so the team can review them later.
- **B)** Wrap the agent loop so that any tool failure is escalated to a human immediately, with no retries, with the escalation message including whatever error text the tool returned to the human.
- **C)** Add a system prompt line telling the agent not to retry when a failure looks like a policy problem, so the model has a clear rule and does not guess when a refund is refused.
- **D)** Return the failure with isError set and structured metadata: an error category (transient, validation, permission, business), an isRetryable flag, and a customer-friendly explanation.

**Question 5**

In a 45-turn session the agent forgets that it promised a refund of $84.15 for order A-2291 by Friday. The running summary only says "refund being processed". Which design change best prevents this?

- **A)** Keep a persistent case-facts block of amounts, dates, order IDs and stated commitments, and include it in every prompt outside the summarised history.
- **B)** Switch to a model with a larger context window so that summarisation is rarely needed in a single session, and keep the case notes in the running history so the model re-reads them each turn.
- **C)** Summarise more aggressively and more often so the history stays short and the model attends to it more reliably, while asking the model to preserve numbers and dates wherever it can.
- **D)** Store the whole transcript externally and let the agent search it when it thinks it has forgotten a detail.

**Question 6**

A customer opens with: "I want to talk to a person, not a bot." Their question is a simple order-status check that the agent could answer in one tool call. What should the agent do?

- **A)** Escalate to a human right away, honouring the explicit request without first investigating.
- **B)** Look up the order and answer it, since quick resolution serves the customer best, then offer a human afterwards.
- **C)** Run a sentiment check first and escalate only if the customer seems frustrated enough.
- **D)** Ask the customer why they prefer a human and try to address those concerns before deciding.


---

## Scenario: Code Generation with Claude Code

**Question 7**

A new engineer joins and finds that Claude Code ignores the team's commit-message convention, though it works perfectly for the tech lead. The lead wrote the convention in ~/.claude/CLAUDE.md. What is the right diagnosis and fix?

- **A)** The new engineer is probably on a different model version; pin the same model in settings and ask the engineer to confirm that the CLI reports the same version as the lead's machine.
- **B)** Run /compact in the new engineer's session so the convention is reloaded from conversation history and ask the model to restate the project conventions at the start of the next turn.
- **C)** Move the convention into .claude/settings.local.json so it is applied automatically on the engineer's machine and have each engineer copy the lead's file contents into their own local settings by hand.
- **D)** User-level CLAUDE.md is personal and is not shared through version control; move the convention into the project's CLAUDE.md (or .claude/CLAUDE.md) and commit it.

**Question 8**

You want a reusable /audit-deps workflow. It reads many manifests and produces thousands of lines of intermediate analysis that should not clutter the main conversation, and it should be unable to modify files while it runs. How should you build it?

- **A)** Put the workflow instructions in the root CLAUDE.md so it is always available to every session, and ask developers to run it only when they need the dependency analysis.
- **B)** Create a skill under .claude/skills/ with an argument-hint, but leave tool access at its defaults, and ask developers to review the output before the skill is allowed to continue.
- **C)** Create a project skill in .claude/skills/ with SKILL.md frontmatter context: fork and allowed-tools limited to read-only tools such as Read, Grep and Glob.
- **D)** Create a command file in .claude/commands/ and ask developers to clear the conversation after running it so the output is cleared from the conversation after each run, and rely on a team note to enforce read-only use.

**Question 9**

Database migration scripts live in db/migrations/, services/*/migrations/ and tools/legacy/migrations/, and new services will add more. They must follow strict naming and idempotency rules, but these rules are irrelevant when editing any other code and should not take up context then. What is the most maintainable setup?

- **A)** Put the migration rules in the root CLAUDE.md under a clear heading so Claude can apply them when it recognises a migration and tell developers to apply them whenever they notice a migration, so the conventions are only read when wanted.
- **B)** Create a rules file in .claude/rules/ with YAML frontmatter paths such as "**/migrations/**/*.py", so it loads only when matching files are edited.
- **C)** Add a CLAUDE.md to each existing migrations directory and copy the rules into each one and keep those copies synchronised by hand whenever the rules change.
- **D)** Create a migration-rules skill and tell developers to invoke it whenever they touch a migration and keep the skill's body short so the instructions use few tokens.

**Question 10**

Which of these tasks is the best candidate for direct execution rather than plan mode?

- **A)** Replacing an HTTP client library across about 60 files whose usage patterns differ considerably.
- **B)** Choosing between two caching designs that need different infrastructure and have different failure modes.
- **C)** Fixing a null dereference in one function, where the stack trace identifies the exact line and the intended behaviour is obvious.
- **D)** Splitting the authentication code into its own module that three services currently import in different ways.

**Question 11**

You must add offline sync to a mobile app, a domain you have never worked in. You are worried Claude will build a plausible design that misses concerns such as conflict resolution and cache invalidation that you have not thought of. Which approach best surfaces them before implementation?

- **A)** Write the most detailed specification you can and tell Claude to follow it exactly and require every team member to follow it for each change they make, in every module.
- **B)** Ask Claude to interview you about the design: have it ask questions about considerations like invalidation and failure modes before it writes code.
- **C)** Give Claude three input/output examples of the sync behaviour you expect, then let it implement and run the same chain unchanged for every module so that results are comparable.
- **D)** Let Claude implement a first version directly, then iterate on whatever tests fail and keep the settings low-effort so the response times remain short.


---

## Scenario: Multi-Agent Research System

**Question 12**

Your research coordinator always invokes the web-search, document-analysis, synthesis and report subagents in sequence, even for simple lookups such as "which year was RFC 9110 published?". Cost and latency are high on simple questions. What is the best change?

- **A)** Cap the number of turns each subagent may use so every query finishes quickly and cap each subagent at a fixed number of turns to keep costs predictable.
- **B)** Have the coordinator assess each query's complexity and dynamically choose which subagents to invoke, skipping stages that are not needed.
- **C)** Route queries shorter than ten words directly to the web-search agent using a fixed length rule and escalate to the full pipeline only when the web-search agent returns an error.
- **D)** Run all four subagents in parallel for every query so the added stages no longer add latency and only report the synthesis once all four agents have returned.

**Question 13**

The synthesis subagent's reports contain claims with no source attribution, although the search subagent returned URLs and dates. The coordinator's prompt to synthesis reads: "Synthesise the research findings from the earlier steps." What is the best fix?

- **A)** Add "Task" to the synthesis agent's allowedTools so it can retrieve the earlier agents' results itself and ask the coordinator to forward its entire conversation history to every subagent in each call.
- **B)** Enable shared memory between subagents so synthesis can read the search agent's results and ask the search agent to write its results to a file that the synthesis agent may open.
- **C)** Tell the synthesis agent in its system prompt to always include citations in the report and add a closing step that checks the report has a bibliography section.
- **D)** Pass the complete findings explicitly in the synthesis prompt in a structured form that separates each claim from its metadata (source URL, document name, date).

**Question 14**

Your agent has well-written descriptions for read_internal_wiki and search_web, yet it keeps calling read_internal_wiki for questions about public industry reports. You find this line in the system prompt: "For any question about reports, consult the internal wiki first." What should you do?

- **A)** Remove or rewrite the keyword-triggered instruction so that it does not override the tool descriptions, for example by stating the actual criterion for internal-only content.
- **B)** Lengthen both tool descriptions further with more example queries and add a note to each description that says to prefer search_web for any question that mentions a company name.
- **C)** Add five few-shot examples where public reports are researched through search_web and include a line telling the model to choose carefully between the two tools each time.
- **D)** Set tool_choice to force search_web on every request and let the model add the wiki as a fallback if search_web returns nothing, for a safe route.

**Question 15**

The web-search subagent was given all 16 tools from the organisation's MCP servers. It sometimes calls file-writing and ticketing tools, and picks the wrong search tool. What is the best remedy?

- **A)** Rewrite the descriptions of all 16 tools so each is more detailed and review each tool name so that the verbs are consistent across the whole set.
- **B)** Set tool_choice to "any" so it always calls a tool and cannot drift into free text and rely on the descriptions to steer the model to the right search tool.
- **C)** Add a routing layer that predicts which of the 16 tools the subagent will need each turn and train it on past queries so that the choice is stable over time.
- **D)** Restrict the subagent to the handful of tools its role needs, such as search, page fetch and a validated document loader.

**Question 16**

The search subagent can fail in two ways: a request times out, or a query succeeds but finds nothing for a niche topic. Currently both return an empty list. The coordinator then either wastes effort or reports false gaps. What is the best design?

- **A)** Return structured error context for the timeout (failure type, attempted query, partial results, alternatives), and a successful response with zero matches for the empty search.
- **B)** Treat both outcomes as failures and have the coordinator retry each one with rephrased queries, and have the coordinator also try the rephrased queries on a second search provider.
- **C)** Treat both outcomes as success with an empty result set, to keep the interface simple, and let the coordinator infer from the surrounding context whether any gap occurred.
- **D)** Raise an exception for both cases so a top-level handler stops the workflow and alerts an operator and then ask the coordinator to restart the whole research task from the beginning.


---

## Scenario: Developer Productivity with Claude

**Question 17**

A developer's agentic loop stops when the assistant's reply contains the words "TASK COMPLETE" or after 15 iterations. It sometimes stops mid-task when the model writes explanatory text next to a tool call, and sometimes runs to the cap. What is the correct control flow?

- **A)** Stop as soon as a response contains any text block, since text signals that the model has finished and then check the extended reply for a closing sentence that sounds like a conclusion.
- **B)** Raise the cap to 50 iterations and keep the "TASK COMPLETE" check as the primary exit and log the iteration count so that unfinished jobs can be investigated later.
- **C)** Ask the model to return a JSON field "done": true when finished, and stop when it appears and ignore any tool calls that arrive after the flag, since the work is considered finished.
- **D)** Continue while stop_reason is "tool_use", appending tool results to the conversation each time, and finish when stop_reason is "end_turn".

**Question 18**

Yesterday your agent analysed 40 files of a legacy billing module in a named session. Overnight teammates changed three of those files; the rest are untouched. You want to continue the investigation. What is the best approach?

- **A)** Resume the named session and tell the agent exactly which three files changed so it re-analyses only those.
- **B)** Resume the session and continue as is; the earlier analysis is probably still accurate enough.
- **C)** Start a fresh session with a summary of the previous analysis, including what was concluded about the three changed files.
- **D)** Use fork_session from yesterday's baseline and continue in the fork without mentioning the changes.

**Question 19**

Your team shares a ticket-tracking MCP server that needs an API token. One developer also runs an experimental server of their own. How should these be configured?

- **A)** Define both in each developer's ~/.claude.json and document the token in the team wiki and share the token through the team wiki so that everyone can set up the connection quickly.
- **B)** Define the shared server in .mcp.json with the token written inline for convenience, and ask developers to avoid committing changes to it and ask developers to review any change to that file carefully before committing it.
- **C)** Define the shared server in the project .mcp.json using environment variable expansion for the token (such as ${TICKET_TOKEN}), and the experimental server in the developer's user-level ~/.claude.json.
- **D)** Define the shared server at user level on one machine and export its configuration to the others on request and have developers copy the URL and token from a shared note whenever they need to connect.

**Question 20**

You need every caller of calculate_proration, including callers that reach it through wrapper modules that re-export it under different names. What is the most reliable approach with the built-in tools?

- **A)** Use Glob for files matching *proration*, and read each of them, and then read each matching file in full, trusting that no other name is in use.
- **B)** Grep for calculate_proration, identify the wrapper modules that re-export it, then Grep for each exported alias.
- **C)** Read every file in the billing directory in order and note each call you see, and take note of each call that appears in the files while reading.
- **D)** Use Bash to cat all source files and scan the output for the function name, and filter the output down to lines that mention the function.

**Question 21**

Two hours into exploring a 2,000-file monorepo, your agent starts answering with phrases like "services typically use a repository pattern" instead of naming the classes it found earlier. What is the best response?

- **A)** Instruct the agent to always be specific and name concrete classes in every answer and have it list the exact class names at the end of each answer, to show diligence.
- **B)** Persist key findings to a scratchpad file the agent re-reads, delegate verbose exploration to subagents that return summaries, and use /compact when needed.
- **C)** Restart the session every hour and rediscover the structure from scratch each time and paste the previous session's final answers into each new session as its context.
- **D)** Move to a model with a larger window so the early findings stay in view and then ask the agent to keep every file it has read in view at the same time.


---

## Scenario: Claude Code for Continuous Integration

**Question 22**

You are asked to "add comprehensive tests to a legacy codebase" with little documentation and an unknown structure. Which decomposition is most appropriate?

- **A)** A fixed chain: for each file in alphabetical order, generate tests, with identical instructions for every file, and have the model write each file's tests in the same style regardless of the module's purpose.
- **B)** One prompt asking for a comprehensive test suite for the whole repository and let the model plan its own internal order of work as it goes through the repository.
- **C)** Map the structure first, identify high-impact areas, build a prioritised plan, and adapt the plan as dependencies are discovered.
- **D)** Launch one parallel agent per top-level directory with the same instruction and merge the output and wait until every agent has finished before looking at the results of any of them.

**Question 23**

Your CI job runs claude -p to review pull requests, and a script parses the free-text output with regular expressions to post inline comments. Parsing breaks whenever the wording shifts. What is the best fix?

- **A)** Add "respond only in JSON" to the prompt and keep the parser and add a regular expression to the parser that tolerates small changes in the wording.
- **B)** Pass --verbose so the output includes more structure to parse and write the full trace into the CI log so that parsing problems can be diagnosed later.
- **C)** Use --output-format json with --json-schema describing findings (file, line, severity, description, suggested fix), and post comments from the validated structure.
- **D)** Pipe the review through a second Claude call that rewrites it into a rigid format and then check the second call's output for the same wording problems before posting.

**Question 24**

Your review prompt says "only report issues you are highly confident about", yet 40% of comments are about naming and style, and developers have started ignoring the bot, including its real bug reports. What is the best change?

- **A)** Tell the model to be more conservative and report only when it is almost certain and add a rule that a finding is only valid if the model has seen similar code before.
- **B)** Have the model rate its confidence from 1 to 10 for each finding and drop anything below 8 and re-run the job automatically when a pull request gets new comments from reviewers.
- **C)** Upgrade to a larger model so that its judgments of importance are better and run the review on a smaller diff each time, because the model sees less to confuse it.
- **D)** Replace it with explicit categorical criteria: report correctness and security defects, skip minor style and local conventions, with a concrete code example for each severity level.

**Question 25**

Nightly, you want Claude to generate regression tests for 500 legacy modules, with results needed by morning. Using the Message Batches API, 12 requests fail because the modules exceeded the context limit; the rest succeed. What do you do?

- **A)** Resubmit the whole batch so everything is processed consistently and keep the 488 successful results unchanged, to save the cost of running them twice.
- **B)** Resubmit only the 12 failed requests, identified by custom_id, with the modules split into smaller chunks.
- **C)** Move the entire workload to synchronous calls to avoid failures and accept the higher cost, since the synchronous API has no delay in returning each result.
- **D)** Drop the 12 modules from the suite, as most of the work has succeeded and record in the test plan that those modules are not yet covered by regression tests.

**Question 26**

Claude Code generates a feature, and in the same session you ask it to "review your own changes carefully". It misses subtle issues a colleague later finds. What is the best improvement?

- **A)** Run the review in a separate, independent Claude instance that does not have the generator's reasoning context.
- **B)** Turn on extended thinking and ask the same session to review more slowly and make sure it takes extra time over each file before it gives the final answer.
- **C)** Add instructions telling the session to be sceptical and assume there are at least three bugs and run it twice, flagging only the issues that appear in both of the runs.
- **D)** Ask the same session to write a review checklist first and then apply it and make sure the same session verifies each item on the checklist before finishing.


---

## Scenario: Structured Data Extraction

**Question 27**

Your extraction prompt handles clean invoices well, but suppliers often write quantities informally ("about two dozen", "a couple of pallets"). The model returns null for some and invents numbers for others, even though the prompt explains the rules in detail. What is the most effective next step?

- **A)** Make the quantity field required in the schema so the model never leaves it blank and let the model fill the field with its best single number for every vague phrase.
- **B)** Add a regular-expression post-processor that converts informal phrases to numbers after extraction.
- **C)** Add two to four targeted few-shot examples showing how informal quantities are interpreted or left null, with a brief note on why.
- **D)** Repeat the quantity rules at the end of the prompt in bold and move the rule paragraph to the top of the prompt as well.

**Question 28**

Incoming documents may be invoices, receipts or purchase orders, and you cannot tell the type beforehand. You define one extraction tool per type. Occasionally the model replies with conversational text instead of calling any tool. How do you guarantee structured output?

- **A)** Set tool_choice to "auto" and strengthen the instruction to always call a tool and ask it to say which type of document it is processing before it begins extraction.
- **B)** Force a specific tool, extract_invoice, with tool_choice so that a tool call is always made.
- **C)** Add a retry that re-sends the request whenever the reply contains no tool call and increase the output limit so that the model has room to produce a tool call.
- **D)** Set tool_choice to "any", so the model must call a tool but can choose the one that matches the document.

**Question 29**

Two problems appear. (1) Extracted line items are schema-valid but do not add up to the stated total. (2) For some orders the PO number is missing because the document says "see attached order form", which is not provided. Which approach is correct?

- **A)** Retry the sum mismatch with the document, the failed extraction and the specific validation error; do not expect retries to supply the PO number, and instead leave it null and route for review.
- **B)** Retry both problems up to five times, since feedback eventually corrects any extraction error, and log each failed attempt together with its error message for later analysis.
- **C)** Do not retry either: both indicate the model cannot extract this document type, and route all of those documents to a human team that handles unusual layouts.
- **D)** Retry the missing PO number with a more insistent prompt, and fix the sum mismatch in downstream code and add a dashboard to track how many documents carry a missing PO number.

**Question 30**

Your pipeline reports 97% accuracy overall, and operations wants to auto-approve high-confidence extractions and drop human review. What should you do first?

- **A)** Approve the change; 97% is above any reasonable threshold, since ongoing manual review of every extraction is costly and slows the invoice team.
- **B)** Trust any extraction where the model's self-reported confidence exceeds 0.9, and review the remainder and send the remaining extractions to human reviewers, based on the model's own scores.
- **C)** Measure accuracy by document type and by field, calibrate field-level confidence on a labelled validation set, and keep stratified sampling of high-confidence outputs.
- **D)** Review a uniform random 1% of all documents and extend automation if no errors appear and increase the sample size only if more than one error is found in the first batch.
