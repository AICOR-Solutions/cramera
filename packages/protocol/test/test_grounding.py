"""
The diagnostics of the grounding and check service: a validation's report as machine-
readable findings with stable codes, so whatever generated a plan can iterate.
"""

from __future__ import annotations

from cramera_protocol.browser import BROWSER_ENUMERATIONS
from cramera_protocol.grounding import (
    DiagnosticCode,
    DiagnosticKey,
    DiagnosticSeverity,
    PlanDiagnosticsKey,
)


def test_the_browser_reads_the_names_of_diagnostics():
    assert {
        DiagnosticCode,
        DiagnosticSeverity,
        DiagnosticKey,
        PlanDiagnosticsKey,
    } <= set(BROWSER_ENUMERATIONS)
