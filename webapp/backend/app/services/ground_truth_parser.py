"""
Ground Truth Parser Service

Parses uploaded ground truth files into a uniform format.

Supports TWO content modes:
  1. STRUCTURED — tabular data (CSV, XLSX, or tables inside PDF/DOCX/TXT).
     Produces rows + columns for field-level lookup.
  2. UNSTRUCTURED — free-form text (PDF paragraphs, DOCX body text, TXT prose,
     reference answers, policy docs, knowledge base articles).
     Produces raw_text for LLM-based semantic verification.

The parser auto-detects which mode applies. If a file has tables, it's
structured. If it's predominantly prose, it's unstructured. Some files
(like a DOCX with both paragraphs and tables) produce both.
"""
import csv
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class ParseResult:
    """Result of parsing a ground truth file."""
    # Structured data (may be empty for pure text files)
    rows: List[Dict[str, Any]] = field(default_factory=list)
    columns: List[str] = field(default_factory=list)
    row_count: int = 0
    col_count: int = 0
    preview_rows: List[Dict[str, Any]] = field(default_factory=list)  # first 3 rows

    # Unstructured text (may be empty for pure tabular files)
    raw_text: Optional[str] = None

    # Content mode: "structured", "unstructured", or "mixed"
    content_mode: str = "structured"


class GroundTruthParser:
    """Parses ground truth data from various file formats."""

    SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".pdf", ".docx", ".txt"}

    def parse(self, file_path: str, filename: str) -> ParseResult:
        """Parse a ground truth file, auto-detecting content type."""
        ext = Path(filename).suffix.lower()

        if ext == ".csv":
            return self._parse_csv(file_path)
        elif ext == ".xlsx":
            return self._parse_xlsx(file_path)
        elif ext == ".pdf":
            return self._parse_pdf(file_path)
        elif ext == ".docx":
            return self._parse_docx(file_path)
        elif ext == ".txt":
            return self._parse_txt(file_path)
        else:
            raise ValueError(f"Unsupported file type: {ext}")

    def parse_data_dictionary(
        self, file_path: str, filename: str
    ) -> Dict[str, List[str]]:
        """
        Parse a data dictionary file into a synonym map.
        Returns: { canonical_name: [synonym1, synonym2, ...] }
        """
        result = self.parse(file_path, filename)
        synonym_map: Dict[str, List[str]] = {}

        # If no structured data, can't build a synonym map
        if not result.rows:
            return synonym_map

        _METRIC_KEYWORDS = {
            "ratio", "metric", "name", "canonical", "indicator", "kpi",
            "measure", "field", "parameter", "label", "key", "standard",
            "official", "primary",
        }
        _SYNONYM_KEYWORDS = {
            "synonym", "alias", "approximation", "equivalent", "alternate",
            "alternative", "variation", "mapping", "contextual", "related",
            "similar", "other", "display",
        }

        metric_col = None
        synonym_cols: List[str] = []

        for orig in result.columns:
            col_lower = orig.lower().strip().replace("-", "_").replace(" ", "_")
            tokens = set(col_lower.split("_"))
            if any(k in col_lower for k in _SYNONYM_KEYWORDS) or tokens & _SYNONYM_KEYWORDS:
                synonym_cols.append(orig)
            elif not metric_col and (any(k in col_lower for k in _METRIC_KEYWORDS) or tokens & _METRIC_KEYWORDS):
                metric_col = orig

        if not metric_col:
            metric_col = result.columns[0] if result.columns else None
            synonym_cols = result.columns[1:] if len(result.columns) > 1 else []

        if not metric_col:
            return synonym_map

        for row in result.rows:
            canonical = str(row.get(metric_col, "")).strip()
            if not canonical:
                continue

            synonyms: List[str] = []
            for col in synonym_cols:
                val = str(row.get(col, "")).strip()
                if val and val.lower() != "nan":
                    # Try JSON array first (e.g. '["Net margin", "NPM"]')
                    if val.startswith("["):
                        try:
                            import json
                            parsed = json.loads(val)
                            if isinstance(parsed, list):
                                for item in parsed:
                                    s = str(item).strip()
                                    if s:
                                        synonyms.append(s)
                                continue
                        except (json.JSONDecodeError, TypeError):
                            pass
                    # Fallback: split on comma/semicolon
                    for part in val.replace(";", ",").split(","):
                        part = part.strip()
                        if part:
                            synonyms.append(part)

            synonym_map[canonical] = synonyms

        return synonym_map

    # ── Format-specific parsers ──────────────────────────────

    def _parse_csv(self, file_path: str) -> ParseResult:
        """CSV is always structured."""
        import pandas as pd
        df = pd.read_csv(file_path)
        result = self._df_to_result(df)
        result.content_mode = "structured"
        return result

    def _parse_xlsx(self, file_path: str) -> ParseResult:
        """XLSX is always structured."""
        import pandas as pd
        df = pd.read_excel(file_path, engine="openpyxl")
        result = self._df_to_result(df)
        result.content_mode = "structured"
        return result

    def _parse_pdf(self, file_path: str) -> ParseResult:
        """
        PDF: extract tables (structured) AND body text (unstructured).
        Auto-detect which mode dominates.
        """
        import pdfplumber

        all_table_rows: List[List[str]] = []
        headers: Optional[List[str]] = None
        all_text_parts: List[str] = []

        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                # Extract tables
                tables = page.extract_tables()
                for table in tables:
                    if not table:
                        continue
                    for row in table:
                        if headers is None:
                            headers = [str(c or "").strip() for c in row]
                        else:
                            all_table_rows.append([str(c or "").strip() for c in row])

                # Extract full page text (includes non-table text)
                page_text = page.extract_text()
                if page_text:
                    all_text_parts.append(page_text.strip())

        raw_text = "\n\n".join(all_text_parts) if all_text_parts else None
        rows = []
        columns = []
        if headers:
            rows = [dict(zip(headers, r)) for r in all_table_rows]
            columns = headers

        return self._build_auto_result(rows, columns, raw_text)

    def _parse_docx(self, file_path: str) -> ParseResult:
        """
        DOCX: extract tables (structured) AND body paragraphs (unstructured).
        """
        from docx import Document

        doc = Document(file_path)
        all_rows: List[Dict[str, Any]] = []
        headers: Optional[List[str]] = None
        paragraphs: List[str] = []

        # Extract tables
        for table in doc.tables:
            for i, row in enumerate(table.rows):
                cells = [cell.text.strip() for cell in row.cells]
                if headers is None:
                    headers = cells
                else:
                    all_rows.append(dict(zip(headers, cells)))

        # Extract paragraphs (body text outside tables)
        for para in doc.paragraphs:
            text = para.text.strip()
            if text:
                paragraphs.append(text)

        raw_text = "\n\n".join(paragraphs) if paragraphs else None
        columns = headers or []

        return self._build_auto_result(all_rows, columns, raw_text)

    def _parse_txt(self, file_path: str) -> ParseResult:
        """
        TXT: try to parse as delimited data first. If that fails or yields
        only 1 column with many rows, treat as free-form text.
        """
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        if not content.strip():
            return ParseResult(content_mode="unstructured", raw_text="")

        # Try to detect delimiter
        sample = content[:4096]
        delimiter = None
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t|;")
            delimiter = dialect.delimiter
        except csv.Error:
            pass

        # If looks like delimited data, try pandas
        if delimiter:
            try:
                import pandas as pd
                import io
                df = pd.read_csv(io.StringIO(content), sep=delimiter)
                # Heuristic: if we got >1 column and it parsed cleanly, it's structured
                if len(df.columns) > 1:
                    result = self._df_to_result(df)
                    result.content_mode = "structured"
                    return result
            except Exception:
                pass

        # Fall back to free-form text
        return ParseResult(
            content_mode="unstructured",
            raw_text=content.strip(),
            row_count=0,
            col_count=0,
        )

    # ── Helpers ──────────────────────────────────────────────

    def _build_auto_result(
        self,
        rows: List[Dict[str, Any]],
        columns: List[str],
        raw_text: Optional[str],
    ) -> ParseResult:
        """
        Auto-detect content mode based on what was extracted.
        """
        has_table = bool(rows) and bool(columns)
        has_text = bool(raw_text and raw_text.strip())

        # Heuristic: if text is much larger than table content, it's
        # primarily a text document with some embedded tables
        table_char_count = sum(
            len(str(v)) for row in rows for v in row.values() if v
        ) if rows else 0
        text_char_count = len(raw_text) if raw_text else 0

        if has_table and has_text:
            content_mode = "mixed"
        elif has_table:
            content_mode = "structured"
        elif has_text:
            content_mode = "unstructured"
        else:
            content_mode = "unstructured"

        preview = rows[:3] if rows else []
        return ParseResult(
            rows=rows,
            columns=columns,
            row_count=len(rows),
            col_count=len(columns),
            preview_rows=preview,
            raw_text=raw_text,
            content_mode=content_mode,
        )

    @staticmethod
    def _df_to_result(df) -> ParseResult:
        """Convert a pandas DataFrame to ParseResult."""
        df = df.where(df.notna(), None)
        columns = list(df.columns.astype(str))
        rows = df.to_dict(orient="records")
        preview = rows[:3]
        return ParseResult(
            rows=rows,
            columns=columns,
            row_count=len(rows),
            col_count=len(columns),
            preview_rows=preview,
            content_mode="structured",
        )


# Singleton
ground_truth_parser = GroundTruthParser()
