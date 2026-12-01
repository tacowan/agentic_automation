# Charles submission automation

Push Charles session files to `submissions/` on `main` and a **GitHub Agentic
Workflow** invokes a real, headless Copilot sample agent. Web uploads and merged
pull requests work too. Local commits alone do not trigger it.

The sample only confirms invocation and file presence/size. It does **not** read
capture contents or perform analytics validation.

> **This repository is public. Use synthetic files only.** Real captures can
> contain credentials, cookies, personal data, and internal endpoints. Use an
> approved private repository and review data handling before real submissions.

## Setup

1. Enable GitHub Actions and have an account entitled to use Copilot.
2. Configure inference authentication. This personal-repository example follows
   [gh-aw's documented personal-repository setup][auth]: store an approved
   fine-grained token with the **Copilot Requests** account permission in the
   repository Actions secret **`COPILOT_GITHUB_TOKEN`**. Do not paste it into a
   prompt, source file, or command argument. Use the GitHub secrets UI.
3. Install the [Agentic Workflows compiler][quickstart]:
   `gh extension install github/gh-aw`. This workflow was compiled with v1.2.2.
   The documented authoring environments are Linux, macOS, or Windows with WSL.
4. Run `gh aw compile charles-submission` after changing workflow frontmatter.
   Commit both `.github/workflows/charles-submission.md` and the generated
   `.github/workflows/charles-submission.lock.yml`; never hand-edit the lock.
5. Land the workflow, sample agent, and helper scripts on `main`.

For an organization repository with supported centralized Copilot billing,
prefer `copilot-requests: write` alongside `contents: read` in the workflow
permissions, then recompile; gh-aw uses the per-run Actions token instead of a
stored PAT. Confirm organization policy first. GitHub's general CLI documentation
also describes personal-repository Actions-token billing, but gh-aw's auth
reference currently limits its documented secretless path to organizations;
verify runtime support before removing the personal-repository secret.

The agent job has read-only repository access. This compiler release retains
`issues: write` on its generated conclusion job even with reporting disabled;
all issue/comment creation and failure-reporting outputs are explicitly
disabled in the authored workflow.

## Try it

Using GitHub's web upload or an ordinary Git push, add a small **synthetic**
file such as `submissions/demo.chlz` to `main`. For this metadata-only demo,
plain text saying `Synthetic placeholder, not a Charles capture` is sufficient.
It is **not** a valid Charles session and proves nothing about parsing.

Open **Actions**, select **Charles submission**, and inspect the agent job's
summary. Download `charles-receipt-<run-id>-<attempt>` for:

- `inventory.json`: the files detected across the entire push.
- `acknowledgment.json`: produced only when the agent invokes its receipt tool.
- `summary.md`: the verified acknowledgment.

Authentication or agent failures fail the run; an inventory without an
acknowledgment is not a successful demonstration. The workflow never creates
issues, comments, commits, or external notifications. Artifacts expire after
seven days and inherit repository visibility/access policy.

## Intake contract

Files beneath `submissions/`, including nested directories, are eligible when
their extension is `.chlz` or legacy `.chls` (case-insensitive). `.chz` is not
watched. Added and updated files count, including rename destinations. Deletions
and unrelated file types do not invoke the agent.

Discovery compares the push's `before` and `after` commits, not just the last
commit. On an initial branch push it inventories eligible files at `after`.
Missing comparison commits, a wrong checkout, symlinks, missing files, and
receipt mismatches fail explicitly. The exact event commit is checked out even
if another push has since advanced `main`. Each push runs independently; newer
pushes do not cancel older submissions. Ordinary GitHub push path-filter limits
apply; this is a small-submission POC, not a guaranteed bulk-ingestion service.

The agent's task-specific command is the metadata acknowledgment helper;
gh-aw also enables its standard shell utilities. Editing, native file-reading
tools, and GitHub API tools are disabled for the sample agent. The helper uses
structured JSON and filesystem metadata, never capture contents or filenames
as executable commands. This is not a filesystem data-loss-prevention boundary:
use synthetic files only. It records repository, commit, run, attempt, paths,
and sizes. Existing validation-agent instructions are intentionally not included;
the later integration point is
`.github/agents/submission-receipt.agent.md` and the workflow's `engine.agent`.
Real validation will require a separate tool/data-access review.

## Development

Run focused, dependency-free tests and compile validation from the repository:

```text
python -m unittest discover -s scripts -p "test_*.py" -v
gh aw compile charles-submission --validate
```

Local tests exercise discovery and receipt checking, not hosted inference.
Only a successful push-triggered Copilot run establishes end-to-end operation.

[auth]: https://github.github.com/gh-aw/reference/auth/
[quickstart]: https://github.github.com/gh-aw/setup/quick-start/
