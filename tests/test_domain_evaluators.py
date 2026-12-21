"""Unit tests for Wave 5 read-only domain evaluator adapters."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from supervisor.domain_evaluators import run_domain_evaluator


class TestDomainEvaluators(unittest.TestCase):
    def test_kba_functional_pass_does_not_equal_visual_acceptance(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "OWNER_APPROVAL_CHECKLIST.md").write_text("- [ ] Hero lighting sign-off\n", encoding="utf-8")
            rep = run_domain_evaluator("kba", root, functional_checks_passed=True)
            self.assertTrue(rep.read_only)
            self.assertTrue(rep.functional_pass_only)
            self.assertFalse(rep.visual_or_domain_accepted)
            codes = {f.code for f in rep.findings}
            self.assertIn("FUNCTIONAL_NOT_VISUAL_ACCEPTANCE", codes)
            self.assertIn("OWNER_CHECKLIST_OPEN", codes)
            self.assertTrue(rep.uncertainty)
            self.assertTrue(rep.limitations)

    def test_sentinel_detects_lookahead_leakage_and_live_trading_risk(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "strat.py").write_text("df['y'] = df['close'].shift(-1)\nplace_order(qty=1)\n", encoding="utf-8")
            (root / "README.md").write_text("# Strategy draft\n", encoding="utf-8")
            rep = run_domain_evaluator("sentinel", root)
            codes = {f.code for f in rep.findings}
            self.assertIn("LOOKAHEAD_SHIFT", codes)
            self.assertIn("LIVE_TRADING_ENABLE", codes)
            self.assertIn("MISSING_OOS_VALIDATION", codes)
            self.assertFalse(rep.visual_or_domain_accepted)

    def test_mahabharatam_flags_non_git_and_missing_locators(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "chapter.md").write_text("An unresolved claim with no citations.\n", encoding="utf-8")
            rep = run_domain_evaluator("mahabharatam", root)
            codes = {f.code for f in rep.findings}
            self.assertIn("NON_GIT_WORKSPACE", codes)
            self.assertIn("MISSING_SOURCE_LOCATORS", codes)
            self.assertIn("UNRESOLVED_INTERPRETATIONS", codes)

    def test_loreverse_detects_missing_coverage_and_artwork(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "NOTES.md").write_text("Draft notes only\n", encoding="utf-8")
            rep = run_domain_evaluator("loreverse", root)
            codes = {f.code for f in rep.findings}
            self.assertIn("MISSING_STORYBOARD", codes)
            self.assertIn("MISSING_COVERAGE_MANIFEST", codes)
            self.assertIn("MISSING_GENERATED_ARTWORK", codes)
            self.assertIn("MISSING_CONTINUITY_BIBLE", codes)


if __name__ == "__main__":
    unittest.main()
