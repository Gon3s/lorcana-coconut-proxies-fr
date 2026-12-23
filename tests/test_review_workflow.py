"""Run the review job's shell steps as written in the workflow, with a fake gh."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest


WORKFLOW = Path(__file__).resolve().parents[1] / '.github' / 'workflows' / 'pages.yml'
# Answers the two API calls of the step; the real --jq filters are applied by jq.
FAKE_GH = """#!/bin/bash
for argument; do case "$argument" in repos/*) url=$argument;; esac; filter=$argument; done
case "$url" in
  */commits) jq -r "$filter" "$FAKE/commits.json" ;;
  *) if [ -e "$FAKE/fail" ]; then exit 1; fi; jq -r "$filter" "$FAKE/pulls.json" ;;
esac
"""


def script(marker):
    """Return the run block containing marker, without its YAML indentation."""
    for part in WORKFLOW.read_text(encoding='utf-8').split('run: |\n')[1:]:
        lines = []
        for line in part.splitlines():
            if line.strip() and not line.startswith(' ' * 10):
                break
            lines.append(line)
        block = textwrap.dedent('\n'.join(lines))
        if marker in block:
            return block
    raise AssertionError(f'No run block contains {marker!r}')


def run(block, cwd, **env):
    output = Path(cwd) / 'output'
    output.write_text('')
    result = subprocess.run(['bash', '-e', '-c', block], cwd=cwd, capture_output=True, text=True, check=False,
                            env={**os.environ, 'GITHUB_OUTPUT': str(output), **env})
    return result, output.read_text()


class ReviewBranchTests(unittest.TestCase):
    def guard(self, pulls, committers=(), fail=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'gh').write_text(FAKE_GH)
            (root / 'gh').chmod(0o755)
            (root / 'pulls.json').write_text(json.dumps(pulls))
            (root / 'commits.json').write_text(json.dumps(
                [{'sha': str(index), 'author': {'login': 'Gon3s'}, 'committer': login and {'login': login}}
                 for index, login in enumerate(committers)]))
            if fail:
                (root / 'fail').touch()
            return run(script('untouched='), directory, FAKE=directory, BRANCH='review',
                       GITHUB_REPOSITORY='owner/repo', GITHUB_REPOSITORY_OWNER='owner',
                       PATH=f"{directory}:{os.environ['PATH']}")

    def test_missing_or_bot_only_pull_request_can_be_updated(self):
        for pulls, committers in (([], ()), ([{'number': 7}], ('github-actions[bot]',))):
            with self.subTest(pulls=pulls):
                result, output = self.guard(pulls, committers)
                self.assertEqual((result.returncode, output), (0, 'untouched=false\n'), result.stderr)

    def test_human_commit_protects_the_branch(self):
        for login in ('Gon3s', 'web-flow', None):
            with self.subTest(login=login):
                result, output = self.guard([{'number': 7}], ('github-actions[bot]', login))
                self.assertEqual((result.returncode, output), (0, 'untouched=true\n'), result.stderr)
                self.assertIn('::warning::', result.stdout)

    def test_api_failure_stops_the_job_before_any_reset(self):
        result, output = self.guard([], fail=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(output, '')


class NeedsReviewTests(unittest.TestCase):
    def test_new_or_changed_card_requests_a_review(self):
        line = next(line for line in script('needs_review=').splitlines() if 'needs_review=' in line)
        line = line.replace('python ', 'python3 ', 1)
        for manifest, expected in (({'cards': [], 'changed': []}, 'false'),
                                   ({'cards': [{}], 'changed': []}, 'true'),
                                   ({'cards': [], 'changed': [{}]}, 'true')):
            with self.subTest(manifest=manifest), tempfile.TemporaryDirectory() as directory:
                (Path(directory) / 'pending-coconuts.json').write_text(json.dumps(manifest))
                result, output = run(line, directory)
                self.assertEqual(output, f'needs_review={expected}\n', result.stderr)


if __name__ == '__main__':
    unittest.main()
