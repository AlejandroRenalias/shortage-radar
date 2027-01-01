# Who reviews the change

The reviewer must not be the agent that wrote the change. Codex reviews when it can be reached, because it is another model and does not share the writer's blind spots. It runs only on the owner's computer.

1. Push the branch first. Then find out whether Codex can be reached:
   - The session runs on the owner's computer: `codex login status`.
   - The session runs in the cloud and has a tool that starts a session on the owner's computer: start one in its copy of this repository and give it the steps under "Codex". Ask once.
   - Anything else: take the Claude subagent.
2. Take the Claude subagent (step 6 of `SKILL.md`) also when the computer is off, the request is declined or not answered within about 15 minutes, or Codex is missing, signed out, out of its usage limit, fails, or gives no review within 20 minutes. Do not sign in for the owner and do not use an API key.
3. Say in the report who reviewed: "Reviewed by Codex (model, reasoning effort)", as the header of `codex review` names them, or "Reviewed by a Claude subagent, because ...". Never present the second as the first.

## Codex

Work in a temporary worktree outside the repository, so that open work there is not touched:

```
git fetch origin main <branch>
git worktree add --detach <temporary folder> origin/<branch>
cd <temporary folder>
git merge-base origin/main HEAD
codex review -c 'sandbox_mode="read-only"' -c 'model="<model>"' -c 'model_reasoning_effort="high"' --base <the commit that merge-base printed>
```

The effort is always high. The model depends on what the change can do:

| Model | The change can |
|---|---|
| `gpt-6.3-astra` | alter what the site says about a medicine's shortage status, alter a safety sentence or a strength, or affect how the daily data is read or saved |
| `gpt-6.2-sol` | do none of these, for example layout, docs and tests |

- Sol uses a quarter of the credits per token of Astra, and the owner's limit does not allow Astra for every review. On one small change Astra found three real problems and Sol one of them.
- When the Codex limit is low, a change of the first row gets Sol and a separate Claude subagent. The report says so.
- Always keep the read-only part: the owner's own Codex settings can allow more. Do not loosen it when a command of the review fails.
- The models in the command are set for it alone: do not change the owner's Codex settings. Check that the header names the right one. If a model is refused, say so and do not take a more expensive one.
- It takes two to five minutes, so run it in the background. Remove the worktree afterwards with `git worktree remove <temporary folder>`.
- Return the review word for word, with the model and the reasoning effort of its header. Codex changes nothing and posts nothing on GitHub.
- Run it once for each pull request, when the change is finished: every run uses the owner's Codex limit. Run it again only when the owner asks or the fixes changed the approach.
- Read only, Codex cannot build the site or run pytest. Steps 1 to 4 of `SKILL.md` are still needed.
- For a change that needs the `verify-medicine` skill, a Claude subagent also reviews the medical facts: in an earlier review Codex could not open Fimea or EMA.
- `/codex:review` and `/codex:adversarial-review` of the Codex plugin start only when the owner types them. The second questions the approach itself, so suggest it for a large or risky change.
