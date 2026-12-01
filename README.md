# Charles submission automation

One ordinary GitHub Actions workflow invokes a headless Copilot sample agent
when Charles files are pushed to `main`. No Agentic Workflows compiler, generated
lock file, or Python helper is required.

**Flow:** push Charles files -> Actions checks out the commit -> Copilot runs
the sample agent -> acknowledgment appears in the run log.

> **This repository is public. Use synthetic files only.** Real captures can
> contain credentials, cookies, personal data, and internal endpoints. Use an
> approved private repository before submitting actual captures.

## Setup and demo

1. Enable GitHub Actions and use an account entitled to use Copilot CLI.
2. Create an approved fine-grained token with your personal account as
   **Resource owner**. Under **Permissions > Account > Add permissions**, select
   **Copilot Requests**. In the repository's **Settings > Secrets and variables >
   Actions**, save it as a **repository secret** named **`COPILOT_GITHUB_TOKEN`**.
   Never put the token in source or chat.
3. Land `.github/workflows/charles-submission.yml` and the sample agent on `main`.
4. Push or web-upload a synthetic `submissions/demo.chlz` file to `main`.
   Plain text saying `Synthetic placeholder, not a Charles capture` is enough
   for this presence-only demo; it is not a valid Charles session.
5. Open **Actions > Charles submission > acknowledge > Invoke the sample agent**.
   The log should say `Submission agent invoked`, identify the commit, and list
   the submitted files it observed.

The workflow installs a pinned Copilot CLI version and invokes it directly with
`--agent submission-receipt --prompt ...`. The instructions live in
`.github/agents/submission-receipt.agent.md`; replace those instructions later
when integrating the existing validation agent.

## Behavior and boundaries

- Watches `.chlz` and legacy `.chls` files beneath `submissions/`, including
  nested directories and mixed-case extensions. `.chz` is not watched.
- Compares the entire push's before/after commits, not just its last commit.
  Added/modified files and rename destinations count; deletions do not.
- Skips the agent if no eligible files remain. Local commits, pushes to other
  branches, and unrelated changes do not invoke it. Merging a PR into `main`
  does, if it changes eligible files. Standard GitHub path-filter limits apply.
- Gives the agent only a shell tool with `ls` preapproved, to confirm file
  presence. No capture parsing, receipt system, artifacts, comments, commits,
  or external notifications are configured.
- The job has `contents: read` and does not persist checkout credentials.
  Direct CLI invocation does **not** provide the Agentic Workflows sandbox.
  Use trusted workflow/agent instructions and synthetic data for this demo.
- Installation/authentication/CLI errors fail the run. The acknowledgment is
  the agent's response, not an independently verified receipt. Inspect its log;
  a successful exit alone is not proof that all files were observed.

Workflow changes are ordinary YAML edits; no compilation is needed. Changing
the trigger or Copilot invocation requires no Python code.

See [GitHub's Copilot CLI in Actions documentation][actions] for authentication
alternatives and the additional guardrails provided by Agentic Workflows.

[actions]: https://docs.github.com/en/copilot/how-tos/copilot-cli/automate-copilot-cli/automate-with-actions
