"""
GT Index Builder Service

Pre-processes ground truth data into an efficient index for claim verification.
Handles:
  - Structured data format detection (pivoted vs flat)
  - Unit detection from column headers
  - Period/time column detection and format classification
  - RAG-style text chunking for large unstructured documents
  - Confidence scoring for verification results

This module is self-contained — it does not import from grounded_evaluator.py.
"""
import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


# ── Dataclasses ───────────────────────────────────────────────


@dataclass
class TextChunk:
    """A chunk of text from a large document."""
    text: str
    start_offset: int
    end_offset: int
    section: Optional[str] = None  # section heading if available
    keywords: List[str] = field(default_factory=list)  # top keywords for retrieval
    source_document: Optional[str] = None  # originating document name (multi-doc GT)


@dataclass
class GTIndex:
    """Pre-processed ground truth index for efficient claim verification."""
    # Structured data
    rows: List[Dict[str, Any]] = field(default_factory=list)
    columns: List[str] = field(default_factory=list)
    is_pivoted: bool = False
    metric_col: Optional[str] = None
    value_col: Optional[str] = None

    # Unit metadata (detected from headers)
    column_units: Dict[str, str] = field(default_factory=dict)

    # Period metadata
    period_columns: List[str] = field(default_factory=list)
    period_format: Optional[str] = None  # "fiscal_quarter", "calendar_year", "date", etc.

    # Unstructured
    raw_text: Optional[str] = None
    chunks: List[TextChunk] = field(default_factory=list)

    # Content mode
    content_mode: str = "structured"

    # Metric names for extraction context
    metric_names: List[str] = field(default_factory=list)


# ── Stop words for keyword extraction ─────────────────────────

_STOP_WORDS = frozenset({
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "was", "are", "were", "be", "been",
    "being", "have", "has", "had", "do", "does", "did", "will", "would",
    "could", "should", "may", "might", "shall", "can", "this", "that",
    "these", "those", "it", "its", "as", "if", "not", "no", "so", "than",
    "too", "very", "just", "also", "about", "into", "over", "after",
    "before", "between", "through", "during", "above", "below", "up",
    "down", "out", "off", "then", "once", "here", "there", "when",
    "where", "why", "how", "all", "each", "every", "both", "few",
    "more", "most", "other", "some", "such", "only", "own", "same",
    "which", "while", "who", "whom", "what", "per", "etc", "vs",
})


# ── GT Index Builder ──────────────────────────────────────────


class GTIndexBuilder:
    """Builds a GTIndex from a ParseResult or raw components."""

    # Keywords indicating a metric/field name column (copied from GroundedEvaluator)
    _METRIC_NAME_KEYWORDS = {
        "metric", "indicator", "ratio", "kpi", "measure", "field",
        "parameter", "variable", "item", "attribute", "factor",
        "data_point", "datapoint", "stat", "statistic", "label",
    }

    # Keywords indicating a value column (copied from GroundedEvaluator)
    _METRIC_VALUE_KEYWORDS = {
        "value", "val", "amount", "result", "score", "figure",
        "number", "data", "actual", "reported", "observed",
        "measurement", "reading", "output", "answer",
    }

    # ── Unit detection patterns ───────────────────────────────

    # Regex patterns for unit annotations in column headers
    _UNIT_PATTERNS = [
        # Parenthesized: "($ in millions)", "(in USD)", "(000s)", "(%)", "(bps)"
        (r'\(\s*\$?\s*in\s+(millions?|billions?|thousands?|trillions?)\s*\)', None),
        (r'\(\s*(millions?|billions?|thousands?|trillions?)\s*\)', None),
        (r'\(\s*in\s+(USD|EUR|GBP|JPY|CAD|AUD|CHF)\s*\)', None),
        (r'\(\s*(000s?|000\'?s)\s*\)', 'thousands'),
        (r'\(\s*(%|percent|pct)\s*\)', '%'),
        (r'\(\s*(bps|basis\s*points?)\s*\)', 'bps'),
        (r'\(\s*\$\s*(millions?|billions?|thousands?|mn|mm|bn|M|B|K)\s*\)', None),
        # Suffix style: "$ millions", "USD bn", "$ mn"
        (r'\$\s*(millions?|billions?|thousands?|mn|mm|bn|M|B|K)\b', None),
        (r'(USD|EUR|GBP)\s*(millions?|billions?|thousands?|mn|mm|bn)\b', None),
        # Simple trailing unit
        (r'\(\s*(USD|EUR|GBP|JPY|CAD|AUD|CHF|¥|€|£)\s*\)', None),
    ]

    # Map raw unit text to normalized unit string
    _UNIT_NORMALIZATION = {
        'millions': 'millions', 'million': 'millions', 'mn': 'millions',
        'mm': 'millions', 'm': 'millions',
        'billions': 'billions', 'billion': 'billions', 'bn': 'billions',
        'b': 'billions',
        'thousands': 'thousands', 'thousand': 'thousands', 'k': 'thousands',
        '000s': 'thousands', '000': 'thousands',
        'trillions': 'trillions', 'trillion': 'trillions',
        '%': '%', 'percent': '%', 'pct': '%',
        'bps': 'bps', 'basis points': 'bps', 'basis point': 'bps',
        'usd': 'USD', 'eur': 'EUR', 'gbp': 'GBP', 'jpy': 'JPY',
        'cad': 'CAD', 'aud': 'AUD', 'chf': 'CHF',
    }

    # ── Period detection patterns ─────────────────────────────

    # Fiscal quarter: "Q1 FY2025", "FY25 Q2", "Q3FY2025"
    _FISCAL_QUARTER_RE = re.compile(
        r'\bQ([1-4])\s*FY\s*(\d{2,4})\b'
        r'|\bFY\s*(\d{2,4})\s*Q([1-4])\b',
        re.IGNORECASE,
    )
    # Fiscal year: "FY2025", "FY25"
    _FISCAL_YEAR_RE = re.compile(r'\bFY\s*(\d{2,4})\b', re.IGNORECASE)
    # Calendar quarter: "Q1 2025", "Q2-2024", "2025 Q3"
    _CALENDAR_QUARTER_RE = re.compile(
        r'\bQ([1-4])\s*[\s\-]?\s*(\d{4})\b'
        r'|\b(\d{4})\s*[\s\-]?\s*Q([1-4])\b',
        re.IGNORECASE,
    )
    # Date pattern: YYYY-MM-DD or MM/DD/YYYY or DD-Mon-YYYY etc.
    _DATE_RE = re.compile(
        r'\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b'
        r'|\b\d{1,2}[-/]\d{1,2}[-/]\d{4}\b'
        r'|\b\d{1,2}\s*(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\s*\d{4}\b',
        re.IGNORECASE,
    )
    # Plain year column: header or values are 4-digit years (2020-2030 range)
    _PLAIN_YEAR_RE = re.compile(r'^(19|20)\d{2}$')
    # Month names
    _MONTH_RE = re.compile(
        r'\b(January|February|March|April|May|June|July|August|September|'
        r'October|November|December|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b',
        re.IGNORECASE,
    )
    # Half-year: "H1 2025", "1H 2025", "2H FY2025", "H2-2024"
    _HALF_YEAR_RE = re.compile(
        r'\b([12])H\s*[\s\-]?\s*(?:FY\s*)?(\d{2,4})\b'
        r'|\bH([12])\s*[\s\-]?\s*(?:FY\s*)?(\d{2,4})\b',
        re.IGNORECASE,
    )

    def build(
        self,
        parse_result: Optional[Any] = None,
        gt_columns: Optional[List[str]] = None,
        gt_rows: Optional[List[Dict[str, Any]]] = None,
        gt_raw_text: Optional[str] = None,
        content_mode: Optional[str] = None,
        chunk_size: int = 4000,
        chunk_overlap: int = 200,
    ) -> GTIndex:
        """
        Build a GTIndex from a ParseResult or raw components.

        Args:
            parse_result: A ParseResult object (if provided, other args are optional).
            gt_columns: Column names (overrides parse_result).
            gt_rows: Row data (overrides parse_result).
            gt_raw_text: Raw text for unstructured content (overrides parse_result).
            content_mode: Content mode (overrides parse_result).
            chunk_size: Target chunk size in characters for text chunking.
            chunk_overlap: Overlap between chunks in characters.

        Returns:
            A GTIndex with all metadata populated.
        """
        # Extract components from parse_result if provided
        columns = gt_columns or []
        rows = gt_rows or []
        raw_text = gt_raw_text
        mode = content_mode or "structured"

        if parse_result is not None:
            if not columns and hasattr(parse_result, 'columns'):
                columns = parse_result.columns or []
            if not rows and hasattr(parse_result, 'rows'):
                rows = parse_result.rows or []
            if raw_text is None and hasattr(parse_result, 'raw_text'):
                raw_text = parse_result.raw_text
            if content_mode is None and hasattr(parse_result, 'content_mode'):
                mode = parse_result.content_mode or "structured"

        # Detect GT format (pivoted vs flat)
        is_pivoted, metric_col, value_col = self._detect_gt_format(columns)

        # Detect column units
        column_units = self._detect_column_units(columns)

        # Detect period columns
        period_columns, period_format = self._detect_period_columns(columns, rows)

        # Build metric names list
        metric_names = self._build_metric_names(columns, rows, is_pivoted, metric_col)

        # Chunk unstructured text if present
        chunks: List[TextChunk] = []
        if raw_text and mode in ("unstructured", "mixed"):
            chunks = self._chunk_text(
                raw_text,
                chunk_size=chunk_size,
                overlap=chunk_overlap,
            )

        return GTIndex(
            rows=rows,
            columns=columns,
            is_pivoted=is_pivoted,
            metric_col=metric_col,
            value_col=value_col,
            column_units=column_units,
            period_columns=period_columns,
            period_format=period_format,
            raw_text=raw_text,
            chunks=chunks,
            content_mode=mode,
            metric_names=metric_names,
        )

    # ── Format detection (copied from GroundedEvaluator) ──────

    def _detect_gt_format(
        self,
        gt_columns: List[str],
    ) -> Tuple[bool, Optional[str], Optional[str]]:
        """
        Detect pivoted (name+value columns) vs flat GT layout.

        Returns:
            (is_pivoted, metric_col, value_col)
        """
        if not gt_columns:
            return False, None, None

        metric_col: Optional[str] = None
        value_col: Optional[str] = None

        for orig in gt_columns:
            normalized = orig.lower().replace(" ", "_").replace("-", "_")
            tokens = set(normalized.split("_"))

            if not metric_col:
                has_name_qual = tokens & {
                    "name", "label", "description", "title", "key", "identifier",
                }
                has_metric_root = tokens & self._METRIC_NAME_KEYWORDS
                if has_metric_root and has_name_qual:
                    metric_col = orig
                    continue
                if normalized in self._METRIC_NAME_KEYWORDS:
                    metric_col = orig
                    continue

            if not value_col:
                has_value_qual = tokens & self._METRIC_VALUE_KEYWORDS
                has_metric_prefix = tokens & self._METRIC_NAME_KEYWORDS
                if has_metric_prefix and has_value_qual:
                    value_col = orig
                    continue
                if normalized in self._METRIC_VALUE_KEYWORDS:
                    value_col = orig
                    continue

        if metric_col and value_col:
            return True, metric_col, value_col
        return False, None, None

    # ── Unit detection ────────────────────────────────────────

    def _detect_column_units(self, columns: List[str]) -> Dict[str, str]:
        """
        Detect units from column header annotations.

        Patterns recognized:
          '($ in millions)', '(000s)', '(in USD)', '(bps)', '(%)',
          '$ millions', 'USD bn', etc.

        Returns:
            Dict mapping column name to normalized unit string.
        """
        units: Dict[str, str] = {}
        if not columns:
            return units

        for col in columns:
            unit = self._extract_unit_from_header(col)
            if unit:
                units[col] = unit

        return units

    def _extract_unit_from_header(self, header: str) -> Optional[str]:
        """Extract and normalize a unit annotation from a single column header."""
        if not header:
            return None

        header_lower = header.lower()

        # Try each pattern
        for pattern, fixed_unit in self._UNIT_PATTERNS:
            match = re.search(pattern, header, re.IGNORECASE)
            if match:
                if fixed_unit:
                    return fixed_unit
                # Extract the captured group and normalize
                for group in match.groups():
                    if group:
                        normalized = self._normalize_unit(group.lower().strip())
                        if normalized:
                            return normalized

        # Check for currency symbol at the start: "$Revenue" or "Revenue ($)"
        if '$' in header_lower and not any(u in header_lower for u in ['million', 'billion', 'thousand', 'mn', 'mm', 'bn']):
            return 'USD'
        if '€' in header:
            return 'EUR'
        if '£' in header:
            return 'GBP'
        if '¥' in header:
            return 'JPY'

        return None

    def _normalize_unit(self, raw_unit: str) -> Optional[str]:
        """Normalize a raw unit string to a canonical form."""
        raw_lower = raw_unit.lower().strip()
        return self._UNIT_NORMALIZATION.get(raw_lower, raw_lower if raw_lower else None)

    # ── Period detection ──────────────────────────────────────

    def _detect_period_columns(
        self,
        columns: List[str],
        rows: List[Dict[str, Any]],
    ) -> Tuple[List[str], Optional[str]]:
        """
        Identify which columns contain time-period data and detect the format.

        Checks for:
          - Date patterns (YYYY-MM-DD)
          - Quarter patterns (Q1, Q2)
          - Fiscal year (FY2025)
          - Year columns (2024, 2025)
          - Month names
          - Half-year (H1, H2)

        Returns:
            (period_columns, period_format)
            period_format is one of: "fiscal_quarter", "fiscal_year",
            "calendar_quarter", "calendar_year", "date", "half_year", None
        """
        if not columns:
            return [], None

        period_cols: List[str] = []
        detected_formats: List[str] = []

        for col in columns:
            fmt = self._classify_period_column(col, rows)
            if fmt:
                period_cols.append(col)
                detected_formats.append(fmt)

        # Determine the dominant period format
        period_format: Optional[str] = None
        if detected_formats:
            # Priority: fiscal_quarter > fiscal_year > calendar_quarter > calendar_year > half_year > date
            priority = [
                "fiscal_quarter", "fiscal_year", "calendar_quarter",
                "calendar_year", "half_year", "date",
            ]
            for p in priority:
                if p in detected_formats:
                    period_format = p
                    break
            if period_format is None:
                # Fall back to most common
                counter = Counter(detected_formats)
                period_format = counter.most_common(1)[0][0]

        return period_cols, period_format

    def _classify_period_column(
        self,
        col_name: str,
        rows: List[Dict[str, Any]],
    ) -> Optional[str]:
        """
        Classify a single column as a period column and determine its format.

        Returns the period format string or None if not a period column.
        """
        # Check column header first
        header_fmt = self._classify_period_string(col_name)
        if header_fmt:
            return header_fmt

        # Check if the column header itself is a year
        col_stripped = col_name.strip()
        if self._PLAIN_YEAR_RE.match(col_stripped):
            # Check for FY prefix in other columns to determine if fiscal
            return "calendar_year"

        # Check common period column names
        col_lower = col_name.lower().strip()
        period_keywords = {
            "date", "period", "quarter", "year", "month", "fiscal",
            "calendar", "time", "as_of", "as of", "reporting_period",
            "reporting period", "fy", "cy",
        }
        is_period_header = any(kw in col_lower for kw in period_keywords)

        if not is_period_header and not rows:
            return None

        # Sample values from the column to detect format
        if rows:
            sample_values = []
            for row in rows[:20]:  # Sample first 20 rows
                val = row.get(col_name)
                if val is not None:
                    val_str = str(val).strip()
                    if val_str and val_str.lower() != 'nan':
                        sample_values.append(val_str)

            if sample_values:
                # Classify based on sampled values
                format_counts: Dict[str, int] = {}
                for val in sample_values:
                    fmt = self._classify_period_string(val)
                    if fmt:
                        format_counts[fmt] = format_counts.get(fmt, 0) + 1

                if format_counts:
                    # Return the most common format if enough values match
                    total = len(sample_values)
                    best_fmt = max(format_counts, key=lambda k: format_counts[k])
                    if format_counts[best_fmt] >= max(1, total * 0.3):
                        return best_fmt

                # Check if values are all plain years
                year_count = sum(
                    1 for v in sample_values if self._PLAIN_YEAR_RE.match(v)
                )
                if year_count >= max(1, len(sample_values) * 0.5):
                    return "calendar_year"

            # If header suggests period but values don't match known patterns
            if is_period_header and sample_values:
                return "date"  # generic date/period

        elif is_period_header:
            return "date"

        return None

    def _classify_period_string(self, text: str) -> Optional[str]:
        """Classify a single string as a period type."""
        if not text or not text.strip():
            return None

        text = text.strip()

        # Fiscal quarter: Q1 FY2025, FY25 Q2
        if self._FISCAL_QUARTER_RE.search(text):
            return "fiscal_quarter"

        # Half-year: H1 2025, 1H 2025, H2 FY2025
        if self._HALF_YEAR_RE.search(text):
            return "half_year"

        # Fiscal year: FY2025, FY25 (but not already matched as fiscal quarter)
        if self._FISCAL_YEAR_RE.search(text):
            return "fiscal_year"

        # Calendar quarter: Q1 2025, 2025 Q3
        if self._CALENDAR_QUARTER_RE.search(text):
            return "calendar_quarter"

        # Date: YYYY-MM-DD, MM/DD/YYYY
        if self._DATE_RE.search(text):
            return "date"

        # Month names
        if self._MONTH_RE.search(text):
            return "date"

        # Plain year
        if self._PLAIN_YEAR_RE.match(text):
            return "calendar_year"

        return None

    # ── Metric name extraction ────────────────────────────────

    def _build_metric_names(
        self,
        columns: List[str],
        rows: List[Dict[str, Any]],
        is_pivoted: bool,
        metric_col: Optional[str],
    ) -> List[str]:
        """
        Extract the list of metric names from the GT data.

        For pivoted layout: unique values from the metric column.
        For flat layout: column names (excluding detected period columns).
        """
        if is_pivoted and metric_col:
            names = sorted({
                str(row.get(metric_col, "")).strip()
                for row in rows
                if row.get(metric_col) and str(row.get(metric_col, "")).strip()
            })
            return names

        if columns:
            return list(columns)

        return []

    # ── RAG-style text chunking (GT-007) ──────────────────────

    def _chunk_text(
        self,
        text: str,
        chunk_size: int = 4000,
        overlap: int = 200,
        sections: Optional[List[str]] = None,
        source_document: Optional[str] = None,
    ) -> List[TextChunk]:
        """
        Split text into overlapping chunks for retrieval.

        Strategy:
          - Split on paragraph boundaries when possible
          - Maintain overlap between chunks
          - Extract top keywords per chunk (for token-overlap retrieval)

        Args:
            text: The full document text.
            chunk_size: Target chunk size in characters (~1 token per 4 chars).
            overlap: Overlap between chunks in characters.
            sections: Optional list of section headings to detect.

        Returns:
            List of TextChunk objects.
        """
        if not text or not text.strip():
            return []

        # If text fits in a single chunk, return as-is
        if len(text) <= chunk_size:
            keywords = self._extract_keywords(text)
            return [TextChunk(
                text=text,
                start_offset=0,
                end_offset=len(text),
                section=None,
                keywords=keywords,
                source_document=source_document,
            )]

        # Split into paragraphs (double newline or single newline with blank line)
        paragraphs = re.split(r'\n\s*\n', text)
        # Filter empty paragraphs
        paragraphs = [p.strip() for p in paragraphs if p.strip()]

        if not paragraphs:
            return []

        chunks: List[TextChunk] = []
        current_text = ""
        current_start = 0
        current_section: Optional[str] = None
        offset = 0

        # Track offsets by scanning through original text
        para_offsets: List[int] = []
        search_start = 0
        for para in paragraphs:
            # Find the paragraph in the original text
            idx = text.find(para[:50], search_start) if len(para) >= 50 else text.find(para, search_start)
            if idx == -1:
                idx = search_start
            para_offsets.append(idx)
            search_start = idx + len(para)

        for i, para in enumerate(paragraphs):
            para_offset = para_offsets[i]

            # Detect section headings (lines that look like headings)
            heading = self._detect_section_heading(para)
            if heading:
                current_section = heading

            # Check if adding this paragraph exceeds chunk_size
            candidate = (current_text + "\n\n" + para).strip() if current_text else para

            if len(candidate) > chunk_size and current_text:
                # Finalize current chunk
                end_offset = para_offset
                keywords = self._extract_keywords(current_text)
                chunks.append(TextChunk(
                    text=current_text,
                    start_offset=current_start,
                    end_offset=end_offset,
                    section=current_section,
                    keywords=keywords,
                    source_document=source_document,
                ))

                # Start new chunk with overlap
                # Include the last portion of the current chunk as overlap
                overlap_text = current_text[-overlap:] if len(current_text) > overlap else current_text
                current_text = (overlap_text + "\n\n" + para).strip()
                current_start = max(0, end_offset - overlap)
            else:
                if not current_text:
                    current_start = para_offset
                current_text = candidate

        # Finalize last chunk
        if current_text.strip():
            keywords = self._extract_keywords(current_text)
            chunks.append(TextChunk(
                text=current_text,
                start_offset=current_start,
                end_offset=len(text),
                section=current_section,
                keywords=keywords,
                source_document=source_document,
            ))

        return chunks

    def retrieve_relevant_chunks(
        self,
        chunks: List[TextChunk],
        claim: Dict[str, Any],
        top_k: int = 3,
    ) -> List[TextChunk]:
        """
        Retrieve the most relevant chunks for a given claim.

        Uses keyword/token overlap scoring (no embeddings needed):
          - Extract tokens from claim (attribute, quote, value)
          - Score each chunk by token overlap with claim tokens
          - Return top-K chunks sorted by relevance

        Args:
            chunks: List of TextChunk objects to search.
            claim: A claim dict with keys like 'attribute', 'quote', 'value',
                   'period_context', 'claim_text'.
            top_k: Number of top chunks to return.

        Returns:
            Top-K most relevant TextChunk objects.
        """
        if not chunks:
            return []
        if not claim:
            return chunks[:top_k]

        # Extract claim tokens
        claim_parts = []
        for key in ('attribute', 'quote', 'claim_text', 'period_context'):
            val = claim.get(key)
            if val and isinstance(val, str):
                claim_parts.append(val)

        # Also include value if it's a string
        value = claim.get('value') or claim.get('extracted_value')
        if value is not None:
            claim_parts.append(str(value))

        claim_text = " ".join(claim_parts)
        claim_tokens = self._tokenize(claim_text)

        if not claim_tokens:
            return chunks[:top_k]

        claim_token_set = set(claim_tokens)

        # Score each chunk
        scored: List[Tuple[float, int, TextChunk]] = []
        for i, chunk in enumerate(chunks):
            # Use pre-computed keywords + full text tokens
            chunk_tokens = set(chunk.keywords) if chunk.keywords else set()
            chunk_tokens.update(self._tokenize(chunk.text[:2000]))  # limit for perf

            if not chunk_tokens:
                scored.append((0.0, i, chunk))
                continue

            # Jaccard-like overlap score
            intersection = claim_token_set & chunk_tokens
            union = claim_token_set | chunk_tokens
            score = len(intersection) / len(union) if union else 0.0

            # Boost for keyword matches (keywords are the most important terms)
            keyword_overlap = claim_token_set & set(chunk.keywords)
            score += 0.3 * (len(keyword_overlap) / max(len(claim_token_set), 1))

            scored.append((score, i, chunk))

        # Sort by score descending, then by original order
        scored.sort(key=lambda x: (-x[0], x[1]))

        return [chunk for _, _, chunk in scored[:top_k]]

    # ── Text processing helpers ───────────────────────────────

    @staticmethod
    def _tokenize(text: str) -> List[str]:
        """Tokenize text into lowercase alphanumeric tokens, removing stop words."""
        if not text:
            return []
        tokens = re.findall(r'[a-z0-9]+(?:\.[0-9]+)?', text.lower())
        return [t for t in tokens if t not in _STOP_WORDS and len(t) > 1]

    @staticmethod
    def _extract_keywords(text: str, top_n: int = 20) -> List[str]:
        """
        Extract top-N keywords from text using term frequency.

        Simple TF-based approach: count tokens, exclude stop words,
        return the most frequent terms.
        """
        if not text:
            return []

        tokens = re.findall(r'[a-z0-9]+(?:\.[0-9]+)?', text.lower())
        filtered = [t for t in tokens if t not in _STOP_WORDS and len(t) > 1]

        if not filtered:
            return []

        counter = Counter(filtered)
        return [word for word, _ in counter.most_common(top_n)]

    @staticmethod
    def _detect_section_heading(paragraph: str) -> Optional[str]:
        """
        Detect if a paragraph looks like a section heading.

        Heuristics:
          - Short line (< 100 chars)
          - All uppercase or title case
          - Ends without a period
          - Starts with a number/letter followed by a dot (e.g., "1. Introduction")
        """
        if not paragraph:
            return None

        text = paragraph.strip()
        # Must be short
        if len(text) > 100:
            return None
        # Must not end with a period (unless it's a numbered heading like "1.")
        if text.endswith('.') and not re.match(r'^\d+\.\s', text):
            return None
        # Should be a single line
        if '\n' in text:
            return None
        # All caps or title case, or starts with a number
        if text.isupper() or text.istitle() or re.match(r'^\d+[\.\)]\s', text):
            return text
        # Markdown-style headings
        if text.startswith('#'):
            return text.lstrip('#').strip()

        return None


# ── Confidence Scorer ─────────────────────────────────────────


class ConfidenceScorer:
    """Computes confidence scores for claim verification results."""

    # Weights for each factor
    MATCH_METHOD_WEIGHT = 0.3
    RESOLUTION_WEIGHT = 0.2
    PERIOD_WEIGHT = 0.2
    EXTRACTION_WEIGHT = 0.2
    PROXIMITY_WEIGHT = 0.1

    # Scores for match methods
    MATCH_METHOD_SCORES: Dict[str, float] = {
        "exact": 1.0,
        "tolerance": 0.9,
        "normalized": 0.85,
        "substring": 0.7,
        "metadata": 0.75,
        "semantic": 0.6,
        "derived": 0.5,
        "absence": 0.7,
        "list_exact": 1.0,
        "list_subset": 0.8,
        "list_overlap": 0.6,
        "boolean": 0.95,
        "date_exact": 1.0,
        "date_month": 0.8,
        "date_year": 0.6,
    }

    # Scores for resolution methods
    RESOLUTION_SCORES: Dict[str, float] = {
        "direct": 1.0,
        "normalized": 0.9,
        "dictionary": 0.8,
        "llm_map": 0.7,
        "fuzzy": 0.5,
    }

    # Scores for period match quality
    PERIOD_SCORES: Dict[str, float] = {
        "exact": 1.0,
        "partial": 0.7,
        "none": 0.4,
        "fallback": 0.2,
    }

    def score(
        self,
        match_method: Optional[str] = None,
        resolution_method: Optional[str] = None,
        period_match_quality: Optional[str] = None,
        extraction_confidence: Optional[float] = None,
        delta_percent: Optional[float] = None,
        tolerance: Optional[float] = None,
    ) -> float:
        """
        Compute weighted confidence score (0.0 - 1.0).

        Args:
            match_method: How the claim value was matched (e.g., "exact", "tolerance").
            resolution_method: How the metric name was resolved (e.g., "direct", "dictionary").
            period_match_quality: Quality of period/time matching ("exact", "partial", "none", "fallback").
            extraction_confidence: LLM's own confidence from claim extraction (0.0 - 1.0).
            delta_percent: For numeric claims, the percentage difference from GT value.
            tolerance: The tolerance threshold used for numeric comparison.

        Returns:
            Weighted confidence score between 0.0 and 1.0.
        """
        total_score = 0.0
        total_weight = 0.0

        # 1. Match method score
        if match_method is not None:
            method_score = self.MATCH_METHOD_SCORES.get(match_method, 0.5)
            total_score += self.MATCH_METHOD_WEIGHT * method_score
            total_weight += self.MATCH_METHOD_WEIGHT

        # 2. Resolution method score
        if resolution_method is not None:
            res_score = self.RESOLUTION_SCORES.get(resolution_method, 0.5)
            total_score += self.RESOLUTION_WEIGHT * res_score
            total_weight += self.RESOLUTION_WEIGHT

        # 3. Period match quality
        if period_match_quality is not None:
            period_score = self.PERIOD_SCORES.get(period_match_quality, 0.4)
            total_score += self.PERIOD_WEIGHT * period_score
            total_weight += self.PERIOD_WEIGHT

        # 4. Extraction confidence (from LLM)
        if extraction_confidence is not None:
            # Clamp to [0, 1]
            ext_score = max(0.0, min(1.0, extraction_confidence))
            total_score += self.EXTRACTION_WEIGHT * ext_score
            total_weight += self.EXTRACTION_WEIGHT

        # 5. Value proximity (for numeric claims)
        if delta_percent is not None and tolerance is not None and tolerance > 0:
            # Proximity = 1.0 - (delta / tolerance), clamped to [0, 1]
            proximity = max(0.0, 1.0 - (abs(delta_percent) / tolerance))
            total_score += self.PROXIMITY_WEIGHT * proximity
            total_weight += self.PROXIMITY_WEIGHT

        # Normalize by total weight (handle case where no factors provided)
        if total_weight > 0:
            return round(total_score / total_weight, 4)

        # Default confidence when no factors are available
        return 0.5


# ── Period Normalization Helpers (GT-046 through GT-049) ──────


def normalize_period(period_str: str) -> Dict[str, Any]:
    """
    Parse a period string into structured period information.

    Handles:
      - Quarters: Q1-Q4, Q1 2025, Q2 FY2025
      - Half-years: H1/H2, 1H/2H
      - LTM/TTM (Last/Trailing Twelve Months)
      - NTM (Next Twelve Months)
      - YTD (Year to Date)
      - Full year: 2025, FY2025
      - Dates: 2025-01-15

    Returns:
        Dict with keys:
          - type: "quarter", "half_year", "ltm", "ntm", "ytd", "year", "date", "unknown"
          - year: int or None
          - quarter: int or None (1-4)
          - half: int or None (1-2)
          - is_fiscal: bool
          - raw: original string
    """
    if not period_str or not period_str.strip():
        return {"type": "unknown", "year": None, "quarter": None,
                "half": None, "is_fiscal": False, "raw": period_str or ""}

    text = period_str.strip()
    result: Dict[str, Any] = {
        "type": "unknown",
        "year": None,
        "quarter": None,
        "half": None,
        "is_fiscal": False,
        "raw": text,
    }

    # LTM / TTM
    if re.search(r'\b(LTM|TTM)\b', text, re.IGNORECASE):
        result["type"] = "ltm"
        # Try to extract year
        year_match = re.search(r'(19|20)\d{2}', text)
        if year_match:
            result["year"] = int(year_match.group())
        return result

    # NTM
    if re.search(r'\bNTM\b', text, re.IGNORECASE):
        result["type"] = "ntm"
        year_match = re.search(r'(19|20)\d{2}', text)
        if year_match:
            result["year"] = int(year_match.group())
        return result

    # YTD
    if re.search(r'\bYTD\b', text, re.IGNORECASE):
        result["type"] = "ytd"
        year_match = re.search(r'(19|20)\d{2}', text)
        if year_match:
            result["year"] = int(year_match.group())
        return result

    # Fiscal quarter: Q1 FY2025, FY25 Q2
    fq_match = re.search(
        r'Q([1-4])\s*FY\s*(\d{2,4})|FY\s*(\d{2,4})\s*Q([1-4])',
        text, re.IGNORECASE,
    )
    if fq_match:
        q = fq_match.group(1) or fq_match.group(4)
        y = fq_match.group(2) or fq_match.group(3)
        result["type"] = "quarter"
        result["quarter"] = int(q)
        result["year"] = _normalize_year(y)
        result["is_fiscal"] = True
        return result

    # Half-year: H1 2025, 1H 2025, H2 FY2025, 2H FY2025
    hy_match = re.search(
        r'([12])H\s*[\s\-]?\s*(?:FY\s*)?(\d{2,4})'
        r'|H([12])\s*[\s\-]?\s*(?:FY\s*)?(\d{2,4})',
        text, re.IGNORECASE,
    )
    if hy_match:
        h = hy_match.group(1) or hy_match.group(3)
        y = hy_match.group(2) or hy_match.group(4)
        result["type"] = "half_year"
        result["half"] = int(h)
        result["year"] = _normalize_year(y)
        result["is_fiscal"] = bool(re.search(r'FY', text, re.IGNORECASE))
        return result

    # Calendar quarter: Q1 2025, 2025 Q3, Q2-2024
    cq_match = re.search(
        r'Q([1-4])\s*[\s\-]?\s*(\d{4})|(\d{4})\s*[\s\-]?\s*Q([1-4])',
        text, re.IGNORECASE,
    )
    if cq_match:
        q = cq_match.group(1) or cq_match.group(4)
        y = cq_match.group(2) or cq_match.group(3)
        result["type"] = "quarter"
        result["quarter"] = int(q)
        result["year"] = int(y)
        result["is_fiscal"] = False
        return result

    # Fiscal year: FY2025, FY25
    fy_match = re.search(r'FY\s*(\d{2,4})', text, re.IGNORECASE)
    if fy_match:
        result["type"] = "year"
        result["year"] = _normalize_year(fy_match.group(1))
        result["is_fiscal"] = True
        return result

    # Date: YYYY-MM-DD or similar
    date_match = re.search(r'\b(\d{4})[-/](\d{1,2})[-/](\d{1,2})\b', text)
    if date_match:
        result["type"] = "date"
        result["year"] = int(date_match.group(1))
        return result

    # Standalone quarter without year: Q1, Q2, Q3, Q4
    sq_match = re.search(r'\bQ([1-4])\b', text, re.IGNORECASE)
    if sq_match:
        result["type"] = "quarter"
        result["quarter"] = int(sq_match.group(1))
        return result

    # Plain year: 2025
    year_match = re.match(r'^(19|20)\d{2}$', text.strip())
    if year_match:
        result["type"] = "year"
        result["year"] = int(text.strip())
        return result

    return result


def _normalize_year(year_str: str) -> int:
    """Normalize 2-digit or 4-digit year string to a 4-digit int."""
    if not year_str:
        return 0
    year_str = year_str.strip()
    y = int(year_str)
    if y < 100:
        # 2-digit year: 00-49 → 2000-2049, 50-99 → 1950-1999
        y = y + 2000 if y < 50 else y + 1900
    return y


# ── Singletons ────────────────────────────────────────────────

gt_index_builder = GTIndexBuilder()
confidence_scorer = ConfidenceScorer()
