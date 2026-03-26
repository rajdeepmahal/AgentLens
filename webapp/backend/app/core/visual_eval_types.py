"""
Visual Evaluation Types

Dataclasses for the visualization evaluation pipeline.
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class DOMExtractedData:
    """Data extracted from the rendered DOM of a visualization widget.

    Uses a generic text extraction approach (page.inner_text) rather than
    brittle CSS selectors, letting the multimodal LLM judge interpret
    what each piece of text represents.
    """
    all_visible_text: str = ""
    has_canvas: bool = False
    has_svg: bool = False
    element_count: int = 0


@dataclass
class VisualEvalResult:
    """Result for a single visualization tool call evaluation.

    Note: screenshots are transient — used only during the multimodal
    judge call and NOT persisted.  The HTML report already renders the
    full interactive widget from tool call parameters.
    """
    tool_name: str
    verdict: str  # pass, fail, partial, skipped, error
    reasoning: str
    visual_issues: List[str] = field(default_factory=list)
    data_accuracy_score: Optional[float] = None
    visual_quality_score: Optional[float] = None


@dataclass
class AggregateVisualEvalResult:
    """Aggregate result for all visualizations in a scenario."""
    verdict: str  # pass, fail, partial, no_visualizations, skipped, error
    results: List[VisualEvalResult] = field(default_factory=list)
    total_visualizations: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
