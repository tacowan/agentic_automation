---
description: Acknowledge newly pushed Charles session files with a real Copilot agent.
on:
  push:
    branches: [main]
    paths: ["submissions/**"]
permissions:
  contents: read
engine:
  id: copilot
  agent: submission-receipt
runtimes:
  python:
    version: "3.12"
checkout:
  fetch-depth: 1
tools:
  github: false
  edit: false
  cli-proxy: false
  bash: ["python3 scripts/submission_receipt.py acknowledge"]
safe-outputs:
  create-issue: false
  report-failure-as-issue: false
  report-failed-jobs: false
  report-missing-tool: false
  report-missing-data: false
  report-incomplete: false
  noop:
    report-as-issue: false
timeout-minutes: 5
jobs:
  intake:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    permissions:
      contents: read
    outputs:
      has_submissions: ${{ steps.inventory.outputs.has_submissions }}
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          fetch-depth: 0
          persist-credentials: false
      - name: Inventory the full push
        id: inventory
        run: python3 scripts/submission_receipt.py prepare
      - name: Save intake metadata
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        with:
          name: charles-intake-${{ github.run_id }}-${{ github.run_attempt }}
          path: /tmp/gh-aw/agent/charles-receipt/inventory.json
          if-no-files-found: error
          retention-days: 7
  agent:
    needs: [intake]
    if: needs.intake.outputs.has_submissions == 'true'
    timeout-minutes: 15
steps:
  - name: Load intake metadata
    uses: actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333 # v8.0.2
    with:
      name: charles-intake-${{ github.run_id }}-${{ github.run_attempt }}
      path: /tmp/gh-aw/agent/charles-receipt
post-steps:
  - name: Verify the agent acknowledgment
    run: python3 scripts/submission_receipt.py verify
  - name: Upload the acknowledgment
    if: always()
    uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
    with:
      name: charles-receipt-${{ github.run_id }}-${{ github.run_attempt }}
      path: |
        /tmp/gh-aw/agent/charles-receipt/inventory.json
        /tmp/gh-aw/agent/charles-receipt/acknowledgment.json
        /tmp/gh-aw/agent/charles-receipt/summary.md
      if-no-files-found: error
      retention-days: 7
---

# Charles submission

Use the submission-receipt sample agent to confirm invocation and visibility of
the files in this push. Invoke its metadata-only acknowledgment tool and report
the returned paths. The inventory is in
`/tmp/gh-aw/agent/charles-receipt/inventory.json`.

This is a transport/invocation demonstration only. Do not read capture contents,
perform Adobe validation, or run the eventual validation agent's instructions.
