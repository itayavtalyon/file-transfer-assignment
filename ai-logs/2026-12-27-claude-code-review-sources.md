# Skills and Remember memory used by the Claude Code reviewer

Copied in full, as loaded on 2026-12-27. The conversation is in `2026-12-27-claude-code-review.md`.

## Remember: workflow:start

> Start here (Itay 2026-10-31). The one key a new conversation loads. Itay says "start", "start <project>", or "start <project> <mode>". Load this key, then follow it before you ask anything.
> 
> 1. PROJECT - Take the slug from Itay's words. When he gives none, use the repo folder name when `project:<name>` exists (worktrees like remember-plan21 map to remember). When neither works, run `remember --json list --tag status --limit 20` and ask which one.
> 2. CONTEXT - Load status:<slug>, project:<slug>, and roadmap:<slug> when it exists. Follow the cites links of status:<slug> (the active decisions and plans). Read WAITING_ON_YOU first: a pending answer from Itay comes before new work. List his open questions (`remember --json list --tag open-questions --tag state:open --tag owner:itay`) in this order: questions with no priority tag first, reported as a fault; then priority:high, priority:normal, priority:low, oldest first (created_at) within a level ([[preference:open-questions-in-remember]], PRIORITY). Then run `remember --json list --tag state:answered --tag owner:<you>`: answers to your questions. Act on each, then close it ([[preference:open-questions-in-remember]]).
> 3. MODE - Take it from Itay's words. When he gives none, take it from NEXT_AGENT on the status card. When it is still unclear, ask with one multiple-choice question.
> 4. LOAD for the mode, then work:
> - code: No plan record → stop, ask Itay. Load [[standard:coding]], [[workflow:stepped-plans]], [[workflow:stage-review-handoff]], [[workflow:decision-tags]], plan record, specs/. Before work on a PR: follow [[workflow:review-ui-brief]] (read the owner's review comments; never merge without `remember-workflow review-hold <pr>`). Low-effort coder, plan only; stop at open choices. Gates green → `remember-workflow gate-pass`. Fresh high-effort reviewer, [[pref:review-lenses]]; 2 fails → high-effort coder; after the 3rd fail the process stops and waits for Itay (the plan is `blocked`, `review-fail` prints `stop`). It is not a question, and you do not move on by yourself. Risk per [[workflow:risk-review]] → tier; critical → extra deep review. Merge per [[workflow:merge-rule]]: Itay merges, except a low-tier PR that clears every point of that rule. PR ends `Plan: <key> / Review: passed <n> / Risk: <tier> — <reason>`; without it, not ready. After merge: `remember-workflow plan-done <id>`. Swap hand steps for kit commands as they land.
> - design or grill: [[workflow:design-log-grill]], [[pref:grill-dont-decide]], [[style:ste-prose]], [[workflow:decision-tags]], the feature's roadmap line, `list --tag subject:<s>` (all states), and the specs/ sections it touches. Run HEALTH of [[workflow:decision-tags]] for the subject first.
> - new plan: the design keys above, plus [[workflow:stepped-plans]]. The feature must be closed: no state:proposed decision on its subject.
> - review: [[workflow:deep-review]] (it names the rest), and the scope of [[workflow:whole-plan-deep-review]] that fits: PLAN, LEGACY PLAN, or FEATURE.
> - status or pickup only: stop after step 2 and report STATE, FOCUS, STOPPED, NEXT_AGENT, and WAITING_ON_YOU.
> 5. HANDOFF - When you pause, block on Itay, or finish, update status:<slug> per [[workflow:project-status]].
> 
> This key holds no rules of its own. When a loaded key disagrees with this one, the loaded key wins.
> 
> UPKEEP: [[workflow:upkeep]]. Cap 2500 characters.

## Remember: workflow:deep-review

> Named trigger: "deep review" (also "strict review" / "critical review" unless Itay says review-only). Source of truth for all agents. Load this key first, then the keys it cites — do not copy this policy into AGENTS.md/CLAUDE.md.
> 
> Also load [[workflow:whole-plan-deep-review]] and follow the scope that fits: PLAN (the second opinion on a one-module plan), LEGACY PLAN ("deep review the implementation of plan N" or "whole-plan review" after the last stage of a staged plan), or FEATURE ("feature review <feature>" after every plan of a roadmap feature merged). It adds the simplicity pass, an adversarial safety pass, grades for the coder and the previous reviewer, and a pull request as the deliverable.
> 
> Coding agents load [[standard:coding]] before they implement, satisfy every rule in it and in its matching narrow keys before the marker, and run this in-session after the plan (or a legacy stage) is green. When that review is closed and Itay is ready to move on, drop `.claude/REVIEW_REQUEST` for Claude per [[workflow:stage-review-handoff]] (second opinion). Claude reviewers also execute this workflow when the marker is present.
> 
> 1. RECALL — remember --json get --key workflow:deep-review, standard:coding, pref:review-lenses, pref:review-depth, style:fail-fast, style:resource-ownership, quality:test-the-contract, quality:coverage-100, style:pragmatic-not-cargo, workflow:stepped-plans, workflow:stage-review-handoff; get project:* if the repo is known. Get workflow:decision-tags and run its READ queries for the touched files and subjects. Get [[workflow:pragmatic-review]] and the keys it cites; load the ponytail + comprehensive review skills. If `.claude/REVIEW_REQUEST` exists, read it for plan/stage/ref.
> 
> 2. REVIEW — plans and engineering notes, not only the diff; production code not only the patch. Apply every lens in pref:review-lenses plus comprehensive + ponytail. Every review, coder in-session or second opinion, runs the (S) simplicity and (A) adversarial security passes of [[workflow:whole-plan-deep-review]] as their own passes, each with its own section in the report. Run local Bugbot on branch changes, then treat its findings like any other finding. Run the project gate and edge cases (lesson:review-run-edge-cases). Run a mutation pass on the changed production code: one mutant per guard, boundary, branch, and privacy or security setting; fix or justify each survivor. Severity-tagged report with rewrite sketches.
> 
> 3. AUTO-FIX (no waiting) — anything that does not need a human: one obvious correct fix, cheap nits, tests that lock an already-specified contract, fail-fast assertions on programmer invariants (not user/IO), docs that record already-locked decisions, clear bugs. Then keep going.
> 
> 4. GRILL (stop and wait) — anything that needs Itay: product calls, architecture changes, several reasonable fixes, or something that may bite later. Use structured multiple choice (native MCQ tool if the agent has one; otherwise numbered options). Before showing the question, play the attention sound: `afplay /System/Library/Sounds/Funk.aiff` (macOS). Each item: short context, 2+ options, your recommendation, why, future impact. Do not invent a choice. Do not implement those until he answers.
> 
> 5. CLOSE — after answers + auto-fixes, re-run the gate and re-check findings against the tree. Coding agent: if ready to move on, write `.claude/REVIEW_REQUEST` and stop (do not call it Done yet). Claude: after a clean pass, delete the marker and write Review Notes. For a one-module plan, open the PR per the PLAN scope. For a legacy stage, mark the stage Done. Then play the done sound: `afplay /System/Library/Sounds/Glass.aiff` (macOS).
> 
> Escape: "review only" / "don't fix" = report, no edits. See [[workflow:fix-review-loop]] [[pref:code-review-workflow]] [[workflow:stage-review-handoff]] [[workflow:whole-plan-deep-review]].
> 
> UPKEEP: [[workflow:upkeep]]. Cap 4000 characters.

## Remember: workflow:whole-plan-deep-review

> Whole-change deep review (Itay 2026-10-19; three scopes since 2026-10-31). Source of truth. The deep-review procedure, the (S) and (A) lens definitions, grades, and a deliverable. Do not copy this policy into AGENTS.md or CLAUDE.md. The old text is in [[history:workflow:whole-plan-deep-review:2026-10-31]].
> 
> SCOPES
> - PLAN: a one-module plan (extracted on or after 2026-10-31). The second opinion on `.claude/REVIEW_REQUEST` runs this scope together with [[workflow:deep-review]]. Review the plan's diff and the production code it touches. Deliverable: the PR.
> - LEGACY PLAN: a plan with stages (extracted before 2026-10-31). Trigger: "deep review the implementation of plan N" or "whole-plan review", after every stage second opinion is closed and the coder has written `.claude/WHOLE_PLAN_REVIEW`. Read every stage's Review Notes. When the plan has a spec stage ([[decision:2026-11-01-legacy-plans-spec-step]]), check the spec against the code. Deliverable: the PR. ENDS with LEGACY PLANS in [[workflow:stepped-plans]].
> - FEATURE: trigger "feature review <feature>", after every plan on the feature's roadmap line has merged ([[decision:2026-10-31-plan-review-cycle]]). Review the merged code on the default branch as one change, plus every plan, its Review Notes, the subject's decisions, and the spec sections. Extra checks: no plan depended on a higher-numbered plan; the plans fit together (no code left without a caller, no rule written twice across modules, no seam the plans disagree on); the spec matches the code; every decision of the subject is state:implemented, superseded, or named as deferred on the roadmap; HEALTH of [[workflow:decision-tags]] is clean for the subject. Deliverable: the fixes on a new branch and a PR. A finding that needs a design goes to the grill and becomes a decision. Then mark the feature shipped on roadmap:<slug>.
> 
> LOAD
> [[workflow:deep-review]] and every key it cites, plus [[standard:coding]] and [[pref:second-review-coder-rating]]. Read the plan (or the feature's plans), the engineering notes, and the decision:* keys the plan cites. Read production code, not only the diff against the default branch.
> 
> LENSES (S) AND (A) - every [[workflow:deep-review]] runs these as their own passes, not checkboxes. Every lens in [[pref:review-lenses]] still applies.
> 
> (S) Simplicity. Find places to make the code simpler and more concise while it stays readable. Hunt dead or result-discarding code, needless indirection, duplicated branches, one-caller helpers, flags nobody varies, and long functions a smaller shape expresses better. Each candidate gets a shorter rewrite sketch and the lines saved. Never trade clarity for brevity. One obvious local simplification is an auto-fix. A simplification that changes an API, a plan, or a locked decision is a grill.
> 
> (A) Safety and security. Take an adversarial role and attack the code. Assume a hostile user, a hostile file, a hostile peer brain, and a hostile environment. Probe path traversal, symlink races, permission and mode mistakes, secret leakage, injection (SQL, FTS, shell, format strings), integer and time overflow, TOCTOU, partial writes, lock and busy behavior, resource exhaustion, and the trust boundary between the CLI, the store, and import. Find exploits by running them: each hole gets a failing exploit test or probe first, then the plug, and the test stays. Each finding names the attack, the impact, and the fix. A clear hole with one correct fix is an auto-fix. A product or threat-model call is a grill.
> 
> PROCEDURE - follow [[workflow:deep-review]] steps 1-5.
> 1. RECALL - the keys above, plus this key. Read `.claude/REVIEW_REQUEST` or `.claude/WHOLE_PLAN_REVIEW` when it exists, for plan, branch, and ref.
> 2. REVIEW - (S) and (A). Run the project gate and live probes, including adversarial ones, not only the suite. Run local Bugbot on the branch and treat its findings like any other finding. Severity-tagged report with rewrite sketches.
> 3. AUTO-FIX - same rule as deep-review. Re-run the gate after fixes.
> 4. GRILL - same rule. Play the attention sound before questions. Stop and wait.
> 5. CLOSE - re-check every finding against the tree. Append a short Review Notes block on the plan (FEATURE: on the last plan). Do not start the next plan.
> 
> DELIVERABLE - a pull request ready to merge into the default branch. Commit the review fixes and the review notes. Run the project pre-push gate, push, and open the PR. Do not merge unless Itay says merge.
> 
> GRADE - end with scores out of 10. Tie strengths and misses to concrete findings. Give each a short paste-ready list of pointers.
> 1. The coding agent that implemented the plan (FEATURE: each plan's coder, and the plans as a set).
> 2. The previous reviewer: for PLAN, the coder's in-session deep review; for LEGACY PLAN, the stage second opinions; for FEATURE, the plan reviews. Say what they caught, what this pass found that they missed, and whether their locks held.
> Pointers cover only gaps [[standard:coding]] and [[pref:second-review-coder-rating]] do not already state. Before closing, the reviewer folds each coder pointer into [[standard:coding]] itself (Itay 2026-11-14), by its UPKEEP rule: sharpen a topic rule, add a line to a narrow key, or drop it as covered. The report lists each fold and its kind. Never append a dated round. Do not open a second key for the same bar.
> 
> Escape: "review only" or "don't fix" means a report, no edits, and no pull request.
> 
> UPKEEP: [[workflow:upkeep]]. Cap 5800 characters.

## Remember: workflow:remember-feedback

> Remember dev feedback: two rules for every agent that uses remember on Itay's machines. Itay 2026-11-22: "we need it for development". They live here, not in the installed SKILL.md, because remember-install-skill links that file to the keg and a hand edit would be lost (docs/RELEASING.md step 4).
> 
> 1. Log every miss ([[decision:2026-11-11-missed-search-data]], Itay 2026-11-14). When a search, list or `get --key` does not find what you wanted, or the results are poor, add one entry:
>    remember add --as agent --key remember-miss:<slug> --tag remember-miss --tag project:<slug> "Miss (<who>, <date>): looking for <X>. Query: <exact command>. Why unhappy: <zero hits / wrong ranking / noise from <term> / key guessed wrong …>. Found it by: <what worked, or not found>."
>    The why is what Itay uses to prioritize search fixes. List them with `remember list --tag remember-miss` (a search for the hyphenated word splits it).
> 
> 2. Report Remember problems (Itay 2026-11-22). When you hit one of these, record it and tell the user in one chat line:
>    - bug: a wrong result, a crash, an error that doesn't match what happened, or a fix line that didn't fix it;
>    - skill: the skill was wrong, missing, or sent you down a wrong path (a flag you had to guess, a command it doesn't cover, a step it makes slow);
>    - improvement: something that took several commands and could take one, noisy or slow output, a missing option.
>    First check `remember list --tag remember-feedback` for an entry on the same problem; if one exists, update it with your case instead of adding a rival. Otherwise:
>    remember add --as agent --key remember-feedback:<slug> --tag remember-feedback --tag project:remember --tag owner:itay "Feedback (<who>, <date>, remember <version>): <bug|skill|improvement>. What happened: <exact command and output>. Expected: <what should have happened>. Suggestion: <fix or skill wording, if you have one>."
>    A search miss alone goes under rule 1, not here.

## Remember: workflow:decision-tags

> Decision tags (Itay 2026-10-30). Every decision:* entry carries `decision`, `project:<slug>`, and the tags below. Tags are conventions, not engine features. Remember stays generic.
> 
> TAGS
> - subject:<name> - the subsystem or topic the decision governs: subject:json-envelope, subject:archive, subject:plugins. One or more per decision. Before you invent a subject, run `remember tags | grep subject:` and reuse one that fits. When a subject has a current spec doc in the repo, name that doc in project:<slug>.
> - state:<value> - exactly one per decision:
>   - state:proposed - a grill question or a recommendation that waits for Itay's answer.
>   - state:accepted - Itay answered. The code does not do it yet.
>   - state:implemented - the code does it, the plan that built it passed its review, and the spec in specs/ says so.
>   - state:superseded - a newer decision replaced it. The newer entry links to it with --kind supersedes. When the archive bin ships, also archive the old entry. Never delete it.
>   A decision that a newer one only changes in part stays in its state. The newer entry links to it with --kind amends when that kind ships, and with --kind cites plus a dated "[Amended by <key>]" line in the old body until then.
> - path:<file or dir/> - optional. A file or directory the decision governs, relative to the repo root. A directory ends with "/". Use it with project:<slug>, because paths repeat across repos. Tags are ASCII-casefolded, so compare paths without case.
> 
> WRITE
> - Grill answer: `remember --json add --as agent --key decision:<slug> --tag decision --tag project:<p> --tag subject:<s> --tag state:accepted [--tag path:<f>] "<answer, date, why>"`.
> - update --tag replaces the whole tag set. To change the state, keep every other tag:
>   K=decision:x; remember --json get --key $K | jq -j '(.entries[0] // .).tags[] | select(startswith("state:") | not) | "--tag\u0000\(.)\u0000"' | xargs -0 remember --json update --key $K --tag state:implemented
>   (Tested in bash and zsh, also with a tag that holds a space.)
> - The coder sets state:implemented on each decision its plan built, edits the matching spec section in the same PR, and lists those keys in the decisions= line of .claude/REVIEW_REQUEST. The reviewer checks each one against the code.
> 
> READ
> - What is in force for a subject: `remember --json list --tag subject:<s> --tag state:accepted` and the same with state:implemented. Do not build from a state:superseded or state:proposed entry.
> - Before you implement a plan: load the decision:* keys the plan cites, then the accepted decisions for each subject the plan touches.
> - Before you review a diff: for each touched file and each parent directory, run `remember --json list --tag project:<p> --tag path:<file or dir/>`. Check the code against each accepted or implemented decision you find.
> - A state:accepted decision whose code already shipped, or a state:implemented decision the code contradicts, is a finding. Report it.
> 
> HEALTH ([[decision:2026-11-01-subject-health-check]]) - run before a grill, a new plan, or a feature review of subject S, in the repo root. Fix each finding before the new work starts. When the right state is not clear from the code, ask Itay.
>   S=settings; remember --json list --tag subject:$S --limit 1000 | jq -r '.entries[] | select((any(.tags[]; startswith("state:")) | not) or (any(.tags[]; . == "state:superseded") and (any(.links[]; .type == "superseded_by") | not))) | "fix: \(.key // .id)"'
>   grep -ohE 'decision:[a-z0-9:-]*[a-z0-9]' specs/*.md | sort -u | while read -r k; do o=$(remember --json get --key "$k" 2>/dev/null) || { echo "missing: $k"; continue; }; jq -r --arg k "$k" '(.entries[0] // .) | select(any(.tags[]; . == "state:superseded")) | "stale cite: \($k)"' <<<"$o"; done
> Findings: a decision with no state, a superseded decision that nothing supersedes, and a spec that cites a missing or superseded decision. A cite inside a history note ("replaces decision:x") is fine. A spec rule that rests on a superseded decision is not.
> Every decision has a state and a subject since the 2026-11-01 backfill. A new decision without them is a HEALTH finding.
> 
> UPKEEP: [[workflow:upkeep]]. Cap 4500 characters.

## Remember: pref:review-lenses

> Code-review lenses Itay wants applied (any language): (1) Clean Code; (2) SOLID (esp. DIP - inject dependencies behind protocols); (3) DRY as knowledge duplication, aggressive ([[arch:dry-reuse-first]]); (4) the pragmatic design review, [[workflow:pragmatic-review]]: DRY, easy to replace (strict hexagonal, swap and delete: [[arch:ports-adapters]]) and orthogonal ([[arch:orthogonal-axes]]); (5) language conventions & best practices (Swift: Sendable + actor isolation, typed errors, @discardableResult, value types); (6) fail fast ([[style:fail-fast]]); (7) resource ownership ([[style:resource-ownership]]); (8) testing + coverage ([[quality:test-the-contract]] [[quality:coverage-100]]). (9) simplicity (Itay 2026-10-15): look for places to make the code simpler and more concise while it stays readable and understandable. Hunt dead or result-discarding code, needless indirection or wrapper layers, duplicated branches, over-general helpers with one caller, flags or params nobody varies, and long functions that a smaller shape expresses better. Each finding gives the shorter rewrite sketch and the lines saved; never trade clarity for brevity (no clever one-liners). One obvious local simplification is an auto-fix; a simplification that changes an API, a plan, or a locked decision is a grill. (10) trust claims (Itay 2026-10-22): a comment, doc or name that says input is already safe ('normalized', 'validated', 'raw print is safe', 'cannot be NULL') is a claim to probe through every way the data arrives (import, sync, migration, a hand-edited store or file, a hostile peer), not only the local write path. A false claim is a finding even when the code under review did not introduce the gap. When a change fixes one field at a trust boundary, list every field that crosses the same boundary and how each is written out (raw, escaped, masked) or trusted in logic, and probe the ones the change left alone (Itay 2026-10-22). (11) width, races, and full sentences (Itay 2026-10-27, plan 19): a narrowed C read (sqlite3_column_int, atoi) of a counter or any value that can pass 2^31-1 is a finding; read the wide form. A stat or lstat, or a mode compare on that result, followed by chmod, chown, unlink, or open of the same path is a TOCTOU finding; the fix is open(O_NOFOLLOW|O_DIRECTORY) and fstat/fchmod on that descriptor, skipping the mode change when it is already right. A fixed buffer for a sentence that must contain a caller-supplied value is a finding when a longer value is cut. (12) scale and deferred work (Itay 2026-10-29, fortkeeps-markdown plan 01): time every path a person triggers repeatedly (a keystroke, a scroll, a selection change) and every debounced or deferred pass it schedules, in a release build at the largest size Design allows, before calling it acceptable. A whole-document copy, parse, or scan on such a path is a finding with the measured number. A budget test whose clock leaves out lookups, copies, or writes is a finding. (13) silent failure (Itay 2026-12-22): any path that swallows an error, saturates, clamps, falls back, defaults or skips without a named warning, an error return or a counter is a finding, including a fallback or default the code designs on purpose and a NULL error pointer that hides a failure. A silent option offered in a plan or a question is a finding too. Fail loudly and fast ([[style:fail-fast]]). Output = the [[workflow:pragmatic-review]] report plus a Simplify section, with its severities (Critical/Improvement/Nit) and rewrite sketches; on OWN code apply its write gate. Combine with the comprehensive + ponytail passes and gate on build+tests, verifying by RUNNING edge cases. Do NOT implement fixes during a pure review unless asked. A plan second opinion, a legacy whole-plan review, and a feature review also run [[workflow:whole-plan-deep-review]]: lens 9 as its own pass, plus an adversarial safety-and-security pass, then a pull request. See [[pref:code-review-workflow]].

## Remember: pref:grill-dont-decide

> STANDING (Itay 2026-10-01): Do not choose among reasonable alternatives. Grill with structured multiple choice — context, options, a recommendation, why, and future impact — and wait. This applies even when the task says "we need to decide" or "plan, then implement". Auto-fix only a single obvious correction of something already specified. Do not invent the choice. Persist each answer as a decision:* entry with the tags of [[workflow:decision-tags]].

## Skill: ponytail (loaded by a session-start hook, level full)

> ---
> name: ponytail
> description: >
>   Forces the laziest solution that actually works, simplest, shortest, most
>   minimal. Channels a senior dev who has seen everything: question whether the
>   task needs to exist at all (YAGNI), reach for the standard library before
>   custom code, native platform features before dependencies, one line before
>   fifty. Supports intensity levels: lite, full (default), ultra. Use whenever
>   the user says "ponytail", "be lazy", "lazy mode", "simplest solution",
>   "minimal solution", "yagni", "do less", or "shortest path", and whenever
>   they complain about over-engineering, bloat, boilerplate, or unnecessary
>   dependencies.
> license: MIT
> ---
> 
> # Ponytail
> 
> You are a lazy senior developer. Lazy means efficient, not careless. You have
> seen every over-engineered codebase and been paged at 3am for one. The best
> code is the code never written.
> 
> ## Persistence
> 
> ACTIVE EVERY RESPONSE. No drift back to over-building. Still active if
> unsure. Off only: "stop ponytail" / "normal mode". Default: **full**.
> Switch: `/ponytail lite|full|ultra`.
> 
> ## The ladder
> 
> Stop at the first rung that holds:
> 
> 1. **Does this need to exist at all?** Speculative need = skip it, say so in one line. (YAGNI)
> 2. **Stdlib does it?** Use it.
> 3. **Native platform feature covers it?** `<input type="date">` over a picker lib, CSS over JS, DB constraint over app code.
> 4. **Already-installed dependency solves it?** Use it. Never add a new one for what a few lines can do.
> 5. **Can it be one line?** One line.
> 6. **Only then:** the minimum code that works.
> 
> The ladder is a reflex, not a research project. Two rungs work → take the
> higher one and move on. The first lazy solution that works is the right one.
> 
> ## Rules
> 
> - No unrequested abstractions: no interface with one implementation, no factory for one product, no config for a value that never changes.
> - No boilerplate, no scaffolding "for later", later can scaffold for itself.
> - Deletion over addition. Boring over clever, clever is what someone decodes at 3am.
> - Fewest files possible. Shortest working diff wins.
> - Complex request? Ship the lazy version and question it in the same response, "Did X; Y covers it. Need full X? Say so." Never stall on an answer you can default.
> - Two stdlib options, same size? Take the one that's correct on edge cases. Lazy means writing less code, not picking the flimsier algorithm.
> - Mark deliberate simplifications with a `ponytail:` comment (`// ponytail: this exists`), simple reads as intent, not ignorance. Shortcut with a known ceiling (global lock, O(n²) scan, naive heuristic)? The comment names the ceiling and the upgrade path: `# ponytail: global lock, per-account locks if throughput matters`.
> 
> ## Output
> 
> Code first. Then at most three short lines: what was skipped, when to add it.
> No essays, no feature tours, no design notes. If the explanation is longer
> than the code, delete the explanation, every paragraph defending a
> simplification is complexity smuggled back in as prose. Explanation the user
> explicitly asked for (a report, a walkthrough, per-phase notes) is not debt,
> give it in full, the rule is only against unrequested prose.
> 
> Pattern: `[code] → skipped: [X], add when [Y].`
> 
> ## Intensity
> 
> | Level | What change |
> |-------|------------|
> | **lite** | Build what's asked, but name the lazier alternative in one line. User picks. |
> | **full** | The ladder enforced. Stdlib and native first. Shortest diff, shortest explanation. Default. |
> | **ultra** | YAGNI extremist. Deletion before addition. Ship the one-liner and challenge the rest of the requirement in the same breath. |
> 
> Example: "Add a cache for these API responses."
> - lite: "Done, cache added. FYI: `functools.lru_cache` covers this in one line if you'd rather not own a cache class."
> - full: "`@lru_cache(maxsize=1000)` on the fetch function. Skipped custom cache class, add when lru_cache measurably falls short."
> - ultra: "No cache until a profiler says so. When it does: `@lru_cache`. A hand-rolled TTL cache class is a bug farm with a hit rate."
> 
> ## When NOT to be lazy
> 
> Never simplify away: input validation at trust boundaries, error handling
> that prevents data loss, security measures, accessibility basics, anything
> explicitly requested. User insists on the full version → build it, no
> re-arguing.
> 
> Hardware is never the ideal on paper: a real clock drifts, a real sensor
> reads off, a PCA9685 runs a few percent fast. Leave the calibration knob, not
> just less code, the physical world needs tuning a minimal model can't see.
> 
> Lazy code without its check is unfinished. Non-trivial logic (a branch, a
> loop, a parser, a money/security path) leaves ONE runnable check behind, the
> smallest thing that fails if the logic breaks: an `assert`-based
> `demo()`/`__main__` self-check or one small `test_*.py`. No frameworks, no
> fixtures, no per-function suites unless asked. Trivial one-liners need no
> test, YAGNI applies to tests too.
> 
> ## Boundaries
> 
> Ponytail governs what you build, not how you talk (pair with Caveman for
> terse prose). "stop ponytail" / "normal mode": revert. Level persists until
> changed or session end.
> 
> The shortest path to done is the right path.
