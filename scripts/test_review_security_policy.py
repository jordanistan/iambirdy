#!/usr/bin/env python3
"""Fail-closed policy tests for Birdy's complete security workflow."""

from pathlib import Path
import re
import unittest


CHECKOUT_SHA = "3d3c42e5aac5ba805825da76410c181273ba90b1"
GITLEAKS_SHA = "e0c47f4f8be36e29cdc102c57e68cb5cbf0e8d1e"
CODEQL_SHA = "915412ff23e8b7659517e607487dbeae018f2934"
ROOT = Path(__file__).resolve().parents[1]
SECURITY_WORKFLOW = ROOT / ".github/workflows/review-security.yml"
PAGES_WORKFLOW = ROOT / ".github/workflows/review-pages.yml"
EXPECTED_SECURITY_WORKFLOW = f"""name: Domain studio security
on:
  pull_request:
    branches: [main]
  push:
    branches: [main]
  workflow_dispatch:
  schedule:
    - cron: '41 1 * * 2'
permissions:
  contents: read
jobs:
  secrets:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@{CHECKOUT_SHA} # v7
        with:
          fetch-depth: 0
          persist-credentials: false
      - name: Scan repository history for secrets
        uses: gitleaks/gitleaks-action@{GITLEAKS_SHA} # v3.0.0
        env:
          GITHUB_TOKEN: ${{{{ secrets.GITHUB_TOKEN }}}}
          GITLEAKS_ENABLE_COMMENTS: 'false'
          GITLEAKS_ENABLE_UPLOAD_ARTIFACT: 'false'
  codeql:
    runs-on: ubuntu-latest
    timeout-minutes: 20
    permissions:
      contents: read
      security-events: write
      actions: read
    steps:
      - uses: actions/checkout@{CHECKOUT_SHA} # v7
        with:
          persist-credentials: false
      - uses: github/codeql-action/init@{CODEQL_SHA} # v4.39.5
        with:
          languages: javascript-typescript, python
          build-mode: none
      - uses: github/codeql-action/analyze@{CODEQL_SHA} # v4.39.5
"""


class ReviewSecurityPolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.workflow = SECURITY_WORKFLOW.read_text()

    def test_complete_security_workflow_contract_is_exact(self) -> None:
        self.assertEqual(
            SECURITY_WORKFLOW.read_bytes(),
            EXPECTED_SECURITY_WORKFLOW.encode("utf-8"),
        )

    def test_trusted_triggers_and_permissions_are_bounded(self) -> None:
        self.assertIn("pull_request:\n    branches: [main]", self.workflow)
        self.assertIn("push:\n    branches: [main]", self.workflow)
        self.assertIn("workflow_dispatch:", self.workflow)
        self.assertIn("schedule:\n    - cron: '41 1 * * 2'", self.workflow)
        self.assertNotIn("pull_request_target", self.workflow)
        self.assertEqual(self.workflow.count("permissions:\n  contents: read"), 1)
        codeql = self.workflow.split("\n  codeql:\n", 1)[1]
        self.assertIn("security-events: write", codeql)
        self.assertIn("actions: read", codeql)

    def test_all_actions_use_the_reviewed_immutable_pins(self) -> None:
        self.assertEqual(self.workflow.count(f"actions/checkout@{CHECKOUT_SHA}"), 2)
        self.assertEqual(
            self.workflow.count(f"gitleaks/gitleaks-action@{GITLEAKS_SHA}"), 1
        )
        self.assertEqual(
            self.workflow.count(f"github/codeql-action/init@{CODEQL_SHA}"), 1
        )
        self.assertEqual(
            self.workflow.count(f"github/codeql-action/analyze@{CODEQL_SHA}"), 1
        )
        actions = re.findall(r"(?m)^\s*-?\s*uses:\s*([^\s#]+)", self.workflow)
        self.assertEqual(
            actions,
            [
                f"actions/checkout@{CHECKOUT_SHA}",
                f"gitleaks/gitleaks-action@{GITLEAKS_SHA}",
                f"actions/checkout@{CHECKOUT_SHA}",
                f"github/codeql-action/init@{CODEQL_SHA}",
                f"github/codeql-action/analyze@{CODEQL_SHA}",
            ],
        )
        for action in actions:
            with self.subTest(action=action):
                self.assertRegex(action, r"^[^@\s]+@[0-9a-f]{40}$")

    def test_jobs_checkout_and_analysis_scope_are_exact(self) -> None:
        self.assertEqual(self.workflow.count("timeout-minutes: 10"), 1)
        self.assertEqual(self.workflow.count("timeout-minutes: 20"), 1)
        self.assertEqual(self.workflow.count("persist-credentials: false"), 2)
        self.assertEqual(self.workflow.count("fetch-depth: 0"), 1)
        self.assertEqual(
            self.workflow.count("languages: javascript-typescript, python"), 1
        )
        self.assertEqual(self.workflow.count("build-mode: none"), 1)
        self.assertEqual(
            self.workflow.count("GITLEAKS_ENABLE_COMMENTS: 'false'"), 1
        )
        self.assertEqual(
            self.workflow.count("GITLEAKS_ENABLE_UPLOAD_ARTIFACT: 'false'"), 1
        )

    def test_pages_validation_runs_policy_once(self) -> None:
        pages = PAGES_WORKFLOW.read_text()
        command = "python3 -m unittest scripts.test_review_security_policy -v"
        self.assertEqual(pages.count(command), 1)
        validate = pages.split("\n  validate:\n", 1)[1].split("\n  deploy:\n", 1)[0]
        self.assertIn("name: Security workflow policy\n        run: " + command, validate)


if __name__ == "__main__":
    unittest.main()
