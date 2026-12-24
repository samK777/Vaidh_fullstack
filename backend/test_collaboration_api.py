import os
import subprocess
import sys


def run_check(script):
    env = os.environ.copy()
    env.pop("DATABASE_URL", None)
    result = subprocess.run(
        [sys.executable, script], cwd=os.path.dirname(__file__), env=env,
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_collaboration_api_checks():
    run_check("collaboration_api_checks.py")


def test_merge_engine_checks():
    run_check("merge_engine_checks.py")


def test_evidence_review_checks():
    run_check("evidence_review_checks.py")


def test_ai_rewrite_checks():
    run_check("ai_rewrite_checks.py")


def test_invites_and_revocation_checks():
    run_check("invite_revocation_checks.py")


def test_immutable_branch_revision_checks():
    run_check("branch_revision_checks.py")


def test_three_way_merge_checks():
    run_check("multi_merge_checks.py")


def test_collaboration_latency_measurement():
    run_check("collaboration_latency_check.py")


def test_document_workflows():
    run_check("document_workflow_checks.py")
