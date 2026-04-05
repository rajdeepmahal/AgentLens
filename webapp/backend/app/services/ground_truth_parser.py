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
import json
import logging
import os
import re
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

    # Table of contents / section headings (GT-023)
    sections: List[str] = field(default_factory=list)

    # GT input quality signal (computed at upload time for structured data)
    quality_score: Optional[float] = None    # 0-100; 100 = fully clean, structured data
    quality_issues: List[str] = field(default_factory=list)  # human-readable issue descriptions


class GroundTruthParser:
    """Parses ground truth data from various file formats."""

    SUPPORTED_EXTENSIONS = {
        ".csv", ".xlsx", ".pdf", ".docx", ".txt",
        ".json", ".jsonl", ".html", ".htm", ".md",
        ".parquet", ".pptx", ".rtf", ".xml",
    }

    def parse(self, file_path: str, filename: str) -> ParseResult:
        """Parse a ground truth file, auto-detecting content type.

        Returns a ParseResult even for edge cases (empty files, corrupt files,
        unsupported formats) — never crashes on valid user input.
        """
        ext = Path(filename).suffix.lower()

        # Check for zero-byte files
        try:
            if os.path.getsize(file_path) == 0:
                logger.warning("Empty file (0 bytes): %s", filename)
                return ParseResult(content_mode="unstructured", raw_text="")
        except OSError:
            return ParseResult(content_mode="unstructured", raw_text="")

        parsers = {
            ".csv": self._parse_csv,
            ".xlsx": self._parse_xlsx,
            ".pdf": self._parse_pdf,
            ".docx": self._parse_docx,
            ".txt": self._parse_txt,
            ".json": lambda fp: self._parse_json(fp, ".json"),
            ".jsonl": lambda fp: self._parse_json(fp, ".jsonl"),
            ".html": self._parse_html,
            ".htm": self._parse_html,
            ".md": self._parse_markdown,
            ".parquet": self._parse_parquet,
            ".pptx": self._parse_pptx,
            ".rtf": self._parse_rtf,
            ".xml": self._parse_xml,
        }

        parser_fn = parsers.get(ext)
        if parser_fn is None:
            logger.warning("Unsupported file type '%s' for %s — treating as plain text", ext, filename)
            return self._parse_txt(file_path)

        try:
            return parser_fn(file_path)
        except Exception as e:
            # If the format-specific parser crashes (corrupt file, wrong extension, etc.),
            # fall back to plain text extraction rather than crashing the upload.
            logger.warning(
                "Parser for %s failed on %s (%s: %s) — falling back to plain text",
                ext, filename, type(e).__name__, str(e)[:200],
            )
            try:
                return self._parse_txt(file_path)
            except Exception:
                # Even plain text failed — return empty result
                return ParseResult(content_mode="unstructured", raw_text="")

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

    # ── Encoding detection helper (GT-020) ────────────────────

    @staticmethod
    def _detect_encoding(file_path: str) -> str:
        """Detect file encoding using charset-normalizer, fall back to utf-8."""
        try:
            import charset_normalizer
            raw = Path(file_path).read_bytes()
            result = charset_normalizer.from_bytes(raw).best()
            if result is not None:
                encoding = str(result.encoding)
                logger.debug("Detected encoding %s for %s", encoding, file_path)
                return encoding
        except ImportError:
            logger.debug("charset-normalizer not installed, falling back to utf-8")
        except Exception as exc:
            logger.warning("Encoding detection failed for %s: %s", file_path, exc)
        return "utf-8"

    # ── Format-specific parsers ──────────────────────────────

    def _parse_csv(self, file_path: str) -> ParseResult:
        """CSV is always structured. Uses encoding detection (GT-020).

        Uses keep_default_na=False to prevent pandas from silently converting
        financial placeholders like 'N/A', 'NA', '#N/A' to NaN.
        Uses csv.Sniffer for delimiter detection so semicolon/pipe CSVs parse correctly.
        """
        import pandas as pd

        encoding = self._detect_encoding(file_path)

        # Detect delimiter from first 8KB (handles semicolon, pipe, tab CSVs)
        sep = ","
        try:
            with open(file_path, "r", encoding=encoding, errors="replace") as f:
                sample = f.read(8192)
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t|;")
            sep = dialect.delimiter
        except (csv.Error, Exception):
            pass

        try:
            df = pd.read_csv(file_path, encoding=encoding, sep=sep, keep_default_na=False)
        except (UnicodeDecodeError, LookupError):
            df = pd.read_csv(file_path, encoding="utf-8", errors="replace", sep=sep, keep_default_na=False)

        result = self._df_to_result(df)
        result.content_mode = "structured"
        return result

    def _parse_xlsx(self, file_path: str) -> ParseResult:
        """
        XLSX: multi-sheet support (GT-017), merged cell handling (GT-021),
        formula evaluation (GT-022).
        """
        import pandas as pd

        try:
            import openpyxl
        except ImportError:
            openpyxl = None

        # GT-022: Try data_only=True first for formula evaluation
        df_formula_fallback = False
        if openpyxl is not None:
            try:
                wb = openpyxl.load_workbook(file_path, data_only=True)
                # Check if data_only returned None for formula cells
                has_none_formulas = False
                for ws in wb.worksheets:
                    for row in ws.iter_rows(max_row=min(5, ws.max_row or 1)):
                        for cell in row:
                            if cell.value is None and cell.data_type == "f":
                                has_none_formulas = True
                                break
                        if has_none_formulas:
                            break
                    if has_none_formulas:
                        break
                if has_none_formulas:
                    df_formula_fallback = True
                    wb.close()
                else:
                    wb.close()
            except Exception:
                df_formula_fallback = True

        # GT-017: Read all sheets
        engine_kwargs: Dict[str, Any] = {"engine": "openpyxl"}
        if not df_formula_fallback and openpyxl is not None:
            # Use data_only via openpyxl engine for formula values
            pass

        all_sheets: Dict[str, Any] = pd.read_excel(
            file_path, sheet_name=None, keep_default_na=False, **engine_kwargs
        )

        # GT-021: Merged cell handling — forward-fill columns that had merges
        if openpyxl is not None:
            try:
                wb = openpyxl.load_workbook(file_path)
                for sheet_name, df in all_sheets.items():
                    ws = wb[sheet_name] if sheet_name in wb.sheetnames else None
                    if ws and ws.merged_cells.ranges:
                        # Identify columns that have merged cells
                        merged_cols: set = set()
                        for merge_range in ws.merged_cells.ranges:
                            for col_idx in range(merge_range.min_col, merge_range.max_col + 1):
                                # pandas uses 0-based index, openpyxl uses 1-based
                                merged_cols.add(col_idx - 1)
                        # Forward-fill those columns
                        for col_idx in merged_cols:
                            if col_idx < len(df.columns):
                                col_name = df.columns[col_idx]
                                df[col_name] = df[col_name].ffill()
                        all_sheets[sheet_name] = df
                wb.close()
            except Exception as exc:
                logger.warning("Merged cell detection failed: %s", exc)

        # GT-026: Some files have title/metadata rows before the real column headers.
        # Scan the first 5 rows and use whichever produces the fewest unnamed columns.
        # Only switch if a later row is strictly better than the default (header=0).
        for sheet_name, df in list(all_sheets.items()):
            if df.empty:
                continue
            best_df = df
            best_unnamed = sum(1 for c in df.columns if str(c).startswith("Unnamed:"))
            if best_unnamed == 0:
                continue  # Already clean — no scan needed
            for candidate_header in range(1, 6):
                try:
                    candidate = pd.read_excel(
                        file_path, sheet_name=sheet_name,
                        header=candidate_header, engine="openpyxl",
                        keep_default_na=False,
                    )
                    if candidate.empty:
                        break
                    candidate_unnamed = sum(1 for c in candidate.columns if str(c).startswith("Unnamed:"))
                    if candidate_unnamed < best_unnamed:
                        best_df = candidate
                        best_unnamed = candidate_unnamed
                    if best_unnamed == 0:
                        break  # Perfect — stop scanning
                except Exception:
                    break
            if best_df is not df:
                all_sheets[sheet_name] = best_df

        # Filter out empty sheets
        non_empty_sheets = {
            name: df for name, df in all_sheets.items()
            if not df.empty
        }

        if not non_empty_sheets:
            # All sheets empty — return empty structured result
            return ParseResult(content_mode="structured")

        if len(non_empty_sheets) == 1:
            # Single sheet with data — use as-is
            df = next(iter(non_empty_sheets.values()))
        else:
            # Multiple sheets — check for column conflicts
            all_col_sets = [set(df.columns.astype(str)) for df in non_empty_sheets.values()]
            # Detect conflicts: same column name in different sheets
            has_conflict = False
            seen_cols: set = set()
            for col_set in all_col_sets:
                if seen_cols & col_set:
                    has_conflict = True
                    break
                seen_cols |= col_set

            frames: List[Any] = []
            for sheet_name, sheet_df in non_empty_sheets.items():
                if has_conflict:
                    # Prefix column names with sheet name
                    sheet_df = sheet_df.copy()
                    sheet_df.columns = [
                        f"{sheet_name}.{col}" for col in sheet_df.columns
                    ]
                frames.append(sheet_df)

            df = pd.concat(frames, ignore_index=True)

        result = self._df_to_result(df)
        result.content_mode = "structured"
        return result

    def _parse_pdf(self, file_path: str) -> ParseResult:
        """
        PDF: extract tables (structured) AND body text (unstructured).
        Auto-detect which mode dominates.
        Multi-page table merge (GT-018), TOC extraction (GT-023),
        and OCR fallback for image-heavy/vector-graphic PDFs.
        """
        import pdfplumber

        # GT-018: Track tables for multi-page merge
        merged_tables: List[Dict[str, Any]] = []  # list of {headers, rows}
        current_table_headers: Optional[List[str]] = None
        current_table_rows: List[List[str]] = []
        all_text_parts: List[str] = []
        sections: List[str] = []
        page_count = 0

        with pdfplumber.open(file_path) as pdf:
            page_count = len(pdf.pages)
            for page in pdf.pages:
                # Extract tables
                tables = page.extract_tables()
                for table in tables:
                    if not table:
                        continue

                    first_row = [str(c or "").strip() for c in table[0]]

                    if current_table_headers is None:
                        # First table encountered — start new table
                        current_table_headers = first_row
                        for row in table[1:]:
                            current_table_rows.append(
                                [str(c or "").strip() for c in row]
                            )
                    else:
                        # GT-018: Check if this is a continuation of the previous table
                        is_continuation = False
                        if len(first_row) == len(current_table_headers):
                            # Same column count — check if first row looks like a header
                            all_strings = all(
                                isinstance(c, str) and not c.replace(".", "").replace(",", "").replace("-", "").isdigit()
                                for c in first_row if c
                            )
                            matches_header = first_row == current_table_headers
                            if matches_header:
                                # Exact header repeat — skip the header row, continuation
                                is_continuation = True
                                for row in table[1:]:
                                    current_table_rows.append(
                                        [str(c or "").strip() for c in row]
                                    )
                            elif not all_strings:
                                # Row has numeric data — likely continuation
                                is_continuation = True
                                for row in table:
                                    current_table_rows.append(
                                        [str(c or "").strip() for c in row]
                                    )

                        if not is_continuation:
                            # Save previous table and start new one
                            merged_tables.append({
                                "headers": current_table_headers,
                                "rows": current_table_rows,
                            })
                            current_table_headers = first_row
                            current_table_rows = []
                            for row in table[1:]:
                                current_table_rows.append(
                                    [str(c or "").strip() for c in row]
                                )

                # Extract full page text (includes non-table text)
                page_text = page.extract_text()
                if page_text:
                    all_text_parts.append(page_text.strip())

                    # GT-023: Extract heading-like patterns from text
                    for line in page_text.split("\n"):
                        line_stripped = line.strip()
                        if not line_stripped:
                            continue
                        # Heuristic: lines that look like headings
                        # - ALL CAPS short lines
                        # - Lines starting with numbers like "1.", "1.1", "Chapter"
                        if (
                            (line_stripped.isupper() and 3 < len(line_stripped) < 100)
                            or re.match(r"^\d+(\.\d+)*\s+\S", line_stripped)
                            or re.match(r"^(Chapter|Section|Part)\s+", line_stripped, re.IGNORECASE)
                        ):
                            sections.append(line_stripped)

        # Save the last table being tracked
        if current_table_headers is not None:
            merged_tables.append({
                "headers": current_table_headers,
                "rows": current_table_rows,
            })

        # Filter out garbage tables: empty column names or all-empty data
        valid_tables = []
        for tbl in merged_tables:
            headers = tbl["headers"]
            # Skip tables where all column names are empty/whitespace
            if all(not h.strip() for h in headers):
                continue
            # Skip tables where all rows are entirely empty
            rows = tbl["rows"]
            if rows and all(
                all(not cell.strip() for cell in row) for row in rows
            ):
                continue
            valid_tables.append(tbl)

        # Build combined rows from valid merged tables
        all_rows: List[Dict[str, Any]] = []
        all_columns: List[str] = []
        for tbl in valid_tables:
            headers = tbl["headers"]
            if not all_columns:
                all_columns = headers
            for r in tbl["rows"]:
                all_rows.append(dict(zip(headers, r)))

        raw_text = "\n\n".join(all_text_parts) if all_text_parts else None

        # OCR fallback: if text extraction yielded very little content
        # relative to page count, the PDF likely has image/vector content.
        # Render pages to images and run OCR to recover the text.
        text_len = len(raw_text) if raw_text else 0
        min_expected_chars = page_count * 500  # expect at least ~500 chars/page
        if text_len < min_expected_chars:
            ocr_text = self._ocr_pdf_pages(file_path)
            if ocr_text and len(ocr_text) > text_len:
                logger.info(
                    "PDF OCR fallback recovered %d chars (text extraction had %d)",
                    len(ocr_text), text_len,
                )
                # Merge: use OCR text, but keep any tables already extracted
                raw_text = ocr_text

                # Re-extract sections from OCR text
                for line in ocr_text.split("\n"):
                    line_stripped = line.strip()
                    if not line_stripped:
                        continue
                    if (
                        (line_stripped.isupper() and 3 < len(line_stripped) < 100)
                        or re.match(r"^\d+(\.\d+)*\s+\S", line_stripped)
                        or re.match(r"^(Chapter|Section|Part)\s+", line_stripped, re.IGNORECASE)
                    ):
                        if line_stripped not in sections:
                            sections.append(line_stripped)

        result = self._build_auto_result(all_rows, all_columns, raw_text)
        result.sections = sections
        return result

    @staticmethod
    def _ocr_pdf_pages(file_path: str) -> Optional[str]:
        """
        Render PDF pages to images and run OCR via pytesseract.
        Returns concatenated OCR text, or None if OCR is unavailable.
        """
        try:
            import fitz  # pymupdf
            from PIL import Image
            import pytesseract
        except ImportError as e:
            logger.info("OCR dependencies not available (%s), skipping OCR fallback", e)
            return None

        try:
            doc = fitz.open(file_path)
            ocr_parts: List[str] = []

            for page in doc:
                # Render at 3x zoom for better OCR accuracy
                mat = fitz.Matrix(3, 3)
                pix = page.get_pixmap(matrix=mat)
                img = Image.open(__import__("io").BytesIO(pix.tobytes("png")))
                page_text = pytesseract.image_to_string(img)
                if page_text and page_text.strip():
                    ocr_parts.append(page_text.strip())

            doc.close()
            return "\n\n".join(ocr_parts) if ocr_parts else None
        except Exception as exc:
            logger.warning("PDF OCR fallback failed: %s", exc)
            return None

    def _parse_docx(self, file_path: str) -> ParseResult:
        """
        DOCX: extract tables (structured) AND body paragraphs (unstructured).
        GT-021: Handle cells that span multiple columns/rows.
        GT-023: Extract heading paragraphs.
        """
        from docx import Document

        doc = Document(file_path)
        all_rows: List[Dict[str, Any]] = []
        headers: Optional[List[str]] = None
        paragraphs: List[str] = []
        sections: List[str] = []

        # Extract tables with merged cell handling (GT-021)
        for table in doc.tables:
            for i, row in enumerate(table.rows):
                # GT-021: Access cells properly — Word merges can cause
                # row.cells to have duplicate cell references for spans.
                # Use the grid to get unique column values.
                cells: List[str] = []
                prev_cell = None
                for cell in row.cells:
                    # In python-docx, merged cells return the same Cell object
                    # for each grid column they span. Deduplicate by identity.
                    if cell._tc is prev_cell:
                        continue
                    prev_cell = cell._tc
                    cells.append(cell.text.strip())

                if headers is None:
                    headers = cells
                else:
                    # Pad or truncate to match header length
                    padded = cells + [""] * max(0, len(headers) - len(cells))
                    all_rows.append(dict(zip(headers, padded[:len(headers)])))

        # Extract paragraphs (body text outside tables)
        for para in doc.paragraphs:
            text = para.text.strip()
            if text:
                paragraphs.append(text)
                # GT-023: Extract headings
                if para.style and para.style.name and para.style.name.startswith("Heading"):
                    sections.append(text)

        raw_text = "\n\n".join(paragraphs) if paragraphs else None
        columns = headers or []

        result = self._build_auto_result(all_rows, columns, raw_text)
        result.sections = sections
        return result

    def _parse_txt(self, file_path: str) -> ParseResult:
        """
        TXT: try to parse as delimited data first. If that fails or yields
        only 1 column with many rows, treat as free-form text.
        Uses encoding detection (GT-020).
        """
        encoding = self._detect_encoding(file_path)
        try:
            with open(file_path, "r", encoding=encoding) as f:
                content = f.read()
        except (UnicodeDecodeError, LookupError):
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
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

    # ── GT-009: JSON/JSONL Parser ─────────────────────────────

    def _parse_json(self, file_path: str, ext: str) -> ParseResult:
        """
        JSON/JSONL parser.
        - .json: load full file; flatten nested dicts; detect structured vs unstructured.
        - .jsonl: line-delimited JSON objects → structured.
        """
        encoding = self._detect_encoding(file_path)
        try:
            with open(file_path, "r", encoding=encoding) as f:
                content = f.read()
        except (UnicodeDecodeError, LookupError):
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()

        if ext == ".jsonl":
            return self._parse_jsonl(content)

        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            logger.warning("Invalid JSON in %s: %s", file_path, exc)
            return ParseResult(
                content_mode="unstructured",
                raw_text=content.strip(),
            )

        # List of dicts → structured
        if isinstance(data, list) and data and all(isinstance(item, dict) for item in data):
            flat_rows = [self._flatten_dict(item) for item in data]
            all_keys: List[str] = []
            seen: set = set()
            for row in flat_rows:
                for k in row:
                    if k not in seen:
                        all_keys.append(k)
                        seen.add(k)
            # Check if reasonably tabular (flat dicts)
            if all_keys:
                rows = [{k: row.get(k) for k in all_keys} for row in flat_rows]
                return self._build_structured_result(rows, all_keys)

        # Single dict → one-row structured
        if isinstance(data, dict):
            flat = self._flatten_dict(data)
            if flat and not any(isinstance(v, (dict, list)) for v in flat.values()):
                columns = list(flat.keys())
                return self._build_structured_result([flat], columns)

        # Non-tabular / deeply nested → unstructured
        return ParseResult(
            content_mode="unstructured",
            raw_text=json.dumps(data, indent=2),
        )

    def _parse_jsonl(self, content: str) -> ParseResult:
        """Parse JSONL (line-delimited JSON)."""
        rows: List[Dict[str, Any]] = []
        for line in content.strip().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    rows.append(self._flatten_dict(obj))
            except json.JSONDecodeError:
                continue

        if not rows:
            return ParseResult(content_mode="unstructured", raw_text=content.strip())

        # Collect all keys preserving order
        all_keys: List[str] = []
        seen: set = set()
        for row in rows:
            for k in row:
                if k not in seen:
                    all_keys.append(k)
                    seen.add(k)

        normalized = [{k: row.get(k) for k in all_keys} for row in rows]
        return self._build_structured_result(normalized, all_keys)

    @staticmethod
    def _flatten_dict(d: Dict[str, Any], parent_key: str = "", sep: str = ".") -> Dict[str, Any]:
        """Flatten a nested dict using dot-notation keys."""
        items: List[tuple] = []
        for k, v in d.items():
            new_key = f"{parent_key}{sep}{k}" if parent_key else k
            if isinstance(v, dict):
                items.extend(GroundTruthParser._flatten_dict(v, new_key, sep).items())
            elif isinstance(v, list):
                # If list of simple values, join; if list of dicts, stringify
                if v and all(isinstance(i, dict) for i in v):
                    items.append((new_key, json.dumps(v)))
                else:
                    items.append((new_key, v))
            else:
                items.append((new_key, v))
        return dict(items)

    # ── GT-011: HTML Parser ───────────────────────────────────

    def _parse_html(self, file_path: str) -> ParseResult:
        """
        HTML parser: extract tables with pandas and text with BeautifulSoup.
        """
        try:
            from bs4 import BeautifulSoup
        except ImportError:
            logger.warning("beautifulsoup4 not installed; reading HTML as raw text")
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                return ParseResult(content_mode="unstructured", raw_text=f.read().strip())

        import pandas as pd
        from io import StringIO

        encoding = self._detect_encoding(file_path)
        try:
            with open(file_path, "r", encoding=encoding) as f:
                html_content = f.read()
        except (UnicodeDecodeError, LookupError):
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                html_content = f.read()

        # Extract tables
        rows: List[Dict[str, Any]] = []
        columns: List[str] = []
        try:
            dfs = pd.read_html(StringIO(html_content))
            if dfs:
                # Combine all tables
                combined = pd.concat(dfs, ignore_index=True)
                columns = list(combined.columns.astype(str))
                combined = combined.where(combined.notna(), None)
                rows = combined.to_dict(orient="records")
        except (ValueError, ImportError):
            # No tables found or lxml not installed
            pass

        # Extract text
        soup = BeautifulSoup(html_content, "html.parser")
        raw_text = soup.get_text(separator="\n", strip=True)

        return self._build_auto_result(rows, columns, raw_text if raw_text else None)

    # ── GT-012: Markdown Parser ───────────────────────────────

    def _parse_markdown(self, file_path: str) -> ParseResult:
        """
        Markdown parser: extract GFM pipe tables and body text.
        """
        encoding = self._detect_encoding(file_path)
        try:
            with open(file_path, "r", encoding=encoding) as f:
                content = f.read()
        except (UnicodeDecodeError, LookupError):
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()

        lines = content.split("\n")

        # Extract pipe tables
        rows: List[Dict[str, Any]] = []
        columns: List[str] = []
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            # Detect table header: line with pipes
            if "|" in line and i + 1 < len(lines):
                separator = lines[i + 1].strip()
                # Check if next line is a separator (e.g., |---|---|)
                if re.match(r"^\|?[\s\-:|]+\|[\s\-:|]+\|?$", separator):
                    # Parse header
                    header_cells = [
                        c.strip() for c in line.strip("|").split("|")
                    ]
                    if not columns:
                        columns = header_cells
                    i += 2  # skip header + separator
                    # Parse data rows
                    while i < len(lines):
                        row_line = lines[i].strip()
                        if "|" not in row_line or not row_line:
                            break
                        cells = [
                            c.strip() for c in row_line.strip("|").split("|")
                        ]
                        padded = cells + [""] * max(0, len(header_cells) - len(cells))
                        rows.append(dict(zip(header_cells, padded[:len(header_cells)])))
                        i += 1
                    continue
            i += 1

        # Strip markdown formatting for body text
        body_text = self._strip_markdown(content)

        return self._build_auto_result(
            rows, columns, body_text if body_text.strip() else None
        )

    @staticmethod
    def _strip_markdown(text: str) -> str:
        """Remove common markdown formatting to produce plain text."""
        # Remove code blocks
        text = re.sub(r"```[\s\S]*?```", "", text)
        text = re.sub(r"`([^`]+)`", r"\1", text)
        # Remove headings markers
        text = re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE)
        # Remove bold/italic
        text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
        text = re.sub(r"\*(.+?)\*", r"\1", text)
        text = re.sub(r"__(.+?)__", r"\1", text)
        text = re.sub(r"_(.+?)_", r"\1", text)
        # Remove links [text](url) → text
        text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
        # Remove images ![alt](url)
        text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", text)
        # Remove table lines (pipes and separators)
        text = re.sub(r"^\|.*\|$", "", text, flags=re.MULTILINE)
        text = re.sub(r"^\s*[-:|]+\s*$", "", text, flags=re.MULTILINE)
        # Clean up extra blank lines
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    # ── GT-015: Parquet Parser ────────────────────────────────

    def _parse_parquet(self, file_path: str) -> ParseResult:
        """Parquet files are always structured."""
        try:
            import pandas as pd
            df = pd.read_parquet(file_path)
        except ImportError:
            raise ValueError(
                "Parquet support requires pyarrow or fastparquet. "
                "Install with: pip install pyarrow"
            )

        result = self._df_to_result(df)
        result.content_mode = "structured"
        return result

    # ── GT-013: PPTX Parser ──────────────────────────────────

    def _parse_pptx(self, file_path: str) -> ParseResult:
        """
        PPTX: extract text from slides and tables.
        """
        try:
            from pptx import Presentation
        except ImportError:
            raise ValueError(
                "PPTX support requires python-pptx. "
                "Install with: pip install python-pptx"
            )

        prs = Presentation(file_path)
        text_parts: List[str] = []
        all_rows: List[Dict[str, Any]] = []
        columns: List[str] = []

        for slide in prs.slides:
            for shape in slide.shapes:
                # Extract tables
                if shape.has_table:
                    table = shape.table
                    headers: Optional[List[str]] = None
                    for row in table.rows:
                        cells = [cell.text.strip() for cell in row.cells]
                        if headers is None:
                            headers = cells
                            if not columns:
                                columns = headers
                        else:
                            padded = cells + [""] * max(0, len(headers) - len(cells))
                            all_rows.append(dict(zip(headers, padded[:len(headers)])))

                # Extract text frames
                if shape.has_text_frame:
                    for paragraph in shape.text_frame.paragraphs:
                        text = paragraph.text.strip()
                        if text:
                            text_parts.append(text)

        raw_text = "\n\n".join(text_parts) if text_parts else None
        return self._build_auto_result(all_rows, columns, raw_text)

    # ── GT-014: RTF Parser ───────────────────────────────────

    def _parse_rtf(self, file_path: str) -> ParseResult:
        """RTF: extract plain text using striprtf."""
        try:
            from striprtf.striprtf import rtf_to_text
        except ImportError:
            raise ValueError(
                "RTF support requires striprtf. "
                "Install with: pip install striprtf"
            )

        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            rtf_content = f.read()

        plain_text = rtf_to_text(rtf_content)
        return ParseResult(
            content_mode="unstructured",
            raw_text=plain_text.strip() if plain_text else "",
        )

    # ── GT-010: XML Parser ───────────────────────────────────

    def _parse_xml(self, file_path: str) -> ParseResult:
        """
        XML: find repeating elements → structured, or extract text → unstructured.
        Uses defusedxml to prevent entity expansion attacks (Billion Laughs, XXE).
        """
        try:
            import defusedxml.ElementTree as ET
        except ImportError:
            import xml.etree.ElementTree as ET
            logger.warning("defusedxml not installed — XML parsing is vulnerable to entity attacks")

        try:
            tree = ET.parse(file_path)
        except Exception as exc:
            logger.warning("XML parse error in %s: %s", file_path, exc)
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                return ParseResult(content_mode="unstructured", raw_text=f.read().strip())

        root = tree.getroot()

        # Strip namespace helper
        def strip_ns(tag: str) -> str:
            if "}" in tag:
                return tag.split("}", 1)[1]
            return tag

        # Find repeating child elements with consistent children
        child_tags: Dict[str, List[Any]] = {}
        for child in root:
            tag = strip_ns(child.tag)
            child_tags.setdefault(tag, []).append(child)

        # Find the tag with the most repeating elements that have children
        best_tag = None
        best_count = 0
        for tag, elements in child_tags.items():
            if len(elements) >= 2:
                # Check if they have consistent children
                first_children = {strip_ns(c.tag) for c in elements[0]}
                if first_children and len(elements) > best_count:
                    best_tag = tag
                    best_count = len(elements)

        rows: List[Dict[str, Any]] = []
        columns: List[str] = []

        if best_tag and best_count >= 2:
            elements = child_tags[best_tag]
            # Collect all possible column names
            col_set: set = set()
            for elem in elements:
                for child in elem:
                    col_set.add(strip_ns(child.tag))
            columns = sorted(col_set)

            for elem in elements:
                row: Dict[str, Any] = {}
                # Also include attributes
                for attr_name, attr_val in elem.attrib.items():
                    clean_name = strip_ns(attr_name)
                    if clean_name not in columns:
                        columns.append(clean_name)
                    row[clean_name] = attr_val
                for child in elem:
                    col_name = strip_ns(child.tag)
                    row[col_name] = (child.text or "").strip()
                rows.append(row)

        # Extract all text content
        text_parts: List[str] = []

        def _extract_text(element: Any) -> None:
            if element.text and element.text.strip():
                text_parts.append(element.text.strip())
            if element.tail and element.tail.strip():
                text_parts.append(element.tail.strip())
            for child in element:
                _extract_text(child)

        _extract_text(root)
        raw_text = "\n".join(text_parts) if text_parts else None

        return self._build_auto_result(rows, columns, raw_text)

    # ── Helpers ──────────────────────────────────────────────

    def _build_structured_result(
        self, rows: List[Dict[str, Any]], columns: List[str]
    ) -> ParseResult:
        """Build a structured ParseResult from rows and columns."""
        preview = rows[:3]
        return ParseResult(
            rows=rows,
            columns=columns,
            row_count=len(rows),
            col_count=len(columns),
            preview_rows=preview,
            content_mode="structured",
        )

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
    def _compute_quality(
        rows: List[Dict[str, Any]], columns: List[str]
    ) -> tuple:
        """
        Compute a quality score (0–100) and a list of human-readable issue
        descriptions for a structured GT dataset.

        Checks:
          - Completeness: % of non-empty cells (empty data → unreliable grounding)
          - Type consistency: columns mixing numeric and text values
          - Unusual characters: cells with encoding artifacts
          - Duplicate or unnamed column headers

        Returns (quality_score: float, issues: List[str]).
        This is purely advisory — it never affects grounding verdicts.
        """
        issues: List[str] = []

        if not rows or not columns:
            return 50.0, ["No structured data found"]

        real_columns = [c for c in columns if not c.startswith("_")]
        total_cells = len(rows) * max(len(real_columns), 1)
        empty_cells = 0
        mixed_type_cols: List[str] = []
        unusual_char_cells = 0

        seen_col_names: set = set()
        dup_cols: List[str] = []

        for col in real_columns:
            # ── Duplicate column names ───────────────────────────
            if col in seen_col_names and not col.startswith("Unnamed:"):
                dup_cols.append(col)
            seen_col_names.add(col)

            # ── Unnamed column header ────────────────────────────
            if col.startswith("Unnamed:"):
                issues.append(f"Column at position has no header (shows as '{col}')")

            col_values = [row.get(col) for row in rows]
            non_empty = [
                v for v in col_values
                if v is not None and str(v).strip() not in ("", "nan", "NaN", "None")
            ]
            empty_cells += len(col_values) - len(non_empty)

            # ── Type consistency ─────────────────────────────────
            if len(non_empty) > 3:
                numeric_count = 0
                for v in non_empty:
                    try:
                        float(str(v).replace(",", "").replace("%", "").strip())
                        numeric_count += 1
                    except (ValueError, AttributeError):
                        pass
                text_count = len(non_empty) - numeric_count
                # Flag only when both sides have multiple values (not ID/label cols)
                if text_count > 1 and numeric_count > 1:
                    mixed_type_cols.append(col)

            # ── Unusual characters (encoding artifacts) ──────────
            for v in non_empty:
                v_str = str(v)
                # Check for control characters or non-standard Unicode ranges
                if re.search(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F\uFFFD\uFFFE\uFFFF]', v_str):
                    unusual_char_cells += 1

        # ── Score computation ────────────────────────────────────
        completeness = (1.0 - empty_cells / max(total_cells, 1)) * 100
        score = completeness

        if mixed_type_cols:
            score -= min(10.0, len(mixed_type_cols) * 2.0)
            sample = ", ".join(f'"{c}"' for c in mixed_type_cols[:3])
            issues.append(
                f"{len(mixed_type_cols)} column(s) mix numeric and text values "
                f"(may indicate dirty data): {sample}"
            )

        unusual_ratio = unusual_char_cells / max(total_cells, 1)
        if unusual_ratio > 0.005:
            score -= 10.0
            issues.append(
                f"{unusual_char_cells} cell(s) contain encoding artifacts "
                "(try re-saving as UTF-8)"
            )

        if completeness < 70.0:
            issues.append(
                f"Low completeness: only {completeness:.0f}% of cells have values "
                "(sparse data may reduce grounding accuracy)"
            )

        if dup_cols:
            score -= 10.0
            sample = ", ".join(f'"{c}"' for c in dup_cols[:3])
            issues.append(f"Duplicate column name(s): {sample}")

        return round(max(0.0, min(100.0, score)), 1), issues

    @staticmethod
    def _df_to_result(df) -> ParseResult:
        """Convert a pandas DataFrame to ParseResult."""
        df = df.where(df.notna(), None)
        # Strip trailing/leading whitespace from column names (common in CSVs)
        df.columns = [str(c).strip() for c in df.columns]
        # Handle duplicate column names (pandas appends .1, .2, etc.)
        # We keep them as-is since they represent distinct data
        columns = list(df.columns.astype(str))
        rows = df.to_dict(orient="records")
        preview = rows[:3]
        quality_score, quality_issues = GroundTruthParser._compute_quality(rows, columns)
        return ParseResult(
            rows=rows,
            columns=columns,
            row_count=len(rows),
            col_count=len(columns),
            preview_rows=preview,
            content_mode="structured",
            quality_score=quality_score,
            quality_issues=quality_issues,
        )


# Singleton
ground_truth_parser = GroundTruthParser()
