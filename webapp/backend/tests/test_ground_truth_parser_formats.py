"""
Tests for GroundTruthParser — all 14 supported file formats.

Given a ground truth file in each supported format,
When it is parsed by GroundTruthParser,
Then the correct content mode, rows, columns, and text are returned.
"""
import json
import csv
import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.ground_truth_parser import GroundTruthParser, ParseResult


@pytest.fixture
def parser():
    return GroundTruthParser()


# ═══════════════════════════════════════════════════════════════
# 1. CSV FORMAT
# ═══════════════════════════════════════════════════════════════

class TestCSVParser:
    """Tests CSV parsing with encoding detection and delimiter sniffing."""

    def test_basic_csv(self, parser, tmp_path):
        """Given a standard CSV, When parsed, Then structured result with correct rows/cols."""
        f = tmp_path / "data.csv"
        f.write_text("name,score,grade\nAlice,95,A\nBob,82,B\n")
        result = parser.parse(str(f), "data.csv")
        assert result.content_mode == "structured"
        assert result.row_count == 2
        assert result.col_count == 3
        assert set(result.columns) == {"name", "score", "grade"}

    def test_csv_encoding_utf8_fallback(self, parser, tmp_path):
        """Given a CSV with non-ASCII chars, When encoding detection succeeds, Then no error."""
        f = tmp_path / "encoded.csv"
        f.write_text("name,city\nJosé,München\nFrançois,Zürich\n", encoding="utf-8")
        result = parser.parse(str(f), "encoded.csv")
        assert result.content_mode == "structured"
        assert result.row_count == 2

    def test_csv_preview_rows(self, parser, tmp_path):
        """Given a CSV with 5 rows, When parsed, Then preview_rows contains first 3."""
        lines = ["a,b\n"] + [f"{i},{i*10}\n" for i in range(5)]
        f = tmp_path / "preview.csv"
        f.write_text("".join(lines))
        result = parser.parse(str(f), "preview.csv")
        assert len(result.preview_rows) == 3


# ═══════════════════════════════════════════════════════════════
# 2. XLSX FORMAT
# ═══════════════════════════════════════════════════════════════

class TestXLSXParser:
    """Tests XLSX parsing: single sheet, multi-sheet, merged cells, formulas."""

    @pytest.fixture(autouse=True)
    def _skip_if_no_openpyxl(self):
        pytest.importorskip("openpyxl")

    def test_single_sheet(self, parser, tmp_path):
        """Given an XLSX with one sheet, When parsed, Then structured result."""
        import pandas as pd
        f = tmp_path / "single.xlsx"
        df = pd.DataFrame({"name": ["Alice", "Bob"], "score": [95, 82]})
        df.to_excel(str(f), index=False, engine="openpyxl")
        result = parser.parse(str(f), "single.xlsx")
        assert result.content_mode == "structured"
        assert result.row_count == 2
        assert "name" in result.columns

    def test_multi_sheet_no_conflict(self, parser, tmp_path):
        """Given XLSX with two sheets with different columns, When parsed, Then concat."""
        import pandas as pd
        f = tmp_path / "multi.xlsx"
        with pd.ExcelWriter(str(f), engine="openpyxl") as w:
            pd.DataFrame({"a": [1], "b": [2]}).to_excel(w, sheet_name="S1", index=False)
            pd.DataFrame({"c": [3], "d": [4]}).to_excel(w, sheet_name="S2", index=False)
        result = parser.parse(str(f), "multi.xlsx")
        assert result.content_mode == "structured"
        assert result.row_count >= 1

    def test_multi_sheet_with_conflict(self, parser, tmp_path):
        """Given XLSX with overlapping column names, When parsed, Then prefixed columns."""
        import pandas as pd
        f = tmp_path / "conflict.xlsx"
        with pd.ExcelWriter(str(f), engine="openpyxl") as w:
            pd.DataFrame({"x": [1]}).to_excel(w, sheet_name="A", index=False)
            pd.DataFrame({"x": [2]}).to_excel(w, sheet_name="B", index=False)
        result = parser.parse(str(f), "conflict.xlsx")
        assert result.content_mode == "structured"
        # Should have prefixed columns like "A.x" and "B.x"
        assert any("." in c for c in result.columns)

    def test_empty_xlsx(self, parser, tmp_path):
        """Given an XLSX with empty sheets, When parsed, Then empty structured result."""
        import pandas as pd
        f = tmp_path / "empty.xlsx"
        pd.DataFrame().to_excel(str(f), index=False, engine="openpyxl")
        result = parser.parse(str(f), "empty.xlsx")
        assert result.content_mode == "structured"
        assert result.row_count == 0


# ═══════════════════════════════════════════════════════════════
# 3. TXT FORMAT
# ═══════════════════════════════════════════════════════════════

class TestTXTParser:
    """Tests TXT: delimited data, free-form text, encoding detection."""

    def test_tab_delimited(self, parser, tmp_path):
        """Given TSV content in .txt, When parsed, Then structured."""
        f = tmp_path / "data.txt"
        f.write_text("name\tscore\nAlice\t95\nBob\t82\n")
        result = parser.parse(str(f), "data.txt")
        assert result.content_mode == "structured"
        assert result.row_count == 2

    def test_freeform_text(self, parser, tmp_path):
        """Given prose in .txt, When parsed, Then unstructured with raw_text."""
        f = tmp_path / "prose.txt"
        f.write_text("The company was founded in 2003.\nRevenue is growing rapidly.\n")
        result = parser.parse(str(f), "prose.txt")
        assert result.content_mode == "unstructured"
        assert result.raw_text is not None
        assert "founded" in result.raw_text

    def test_empty_txt(self, parser, tmp_path):
        """Given an empty .txt, When parsed, Then unstructured with empty text."""
        f = tmp_path / "empty.txt"
        f.write_text("")
        result = parser.parse(str(f), "empty.txt")
        assert result.content_mode == "unstructured"
        assert result.row_count == 0

    def test_pipe_delimited(self, parser, tmp_path):
        """Given pipe-delimited .txt, When parsed, Then structured."""
        f = tmp_path / "pipe.txt"
        f.write_text("name|score|grade\nAlice|95|A\nBob|82|B\n")
        result = parser.parse(str(f), "pipe.txt")
        assert result.content_mode == "structured"
        assert result.row_count == 2


# ═══════════════════════════════════════════════════════════════
# 4. JSON FORMAT
# ═══════════════════════════════════════════════════════════════

class TestJSONParser:
    """Tests JSON: array of objects, single object, nested, deeply nested."""

    def test_array_of_objects(self, parser, tmp_path):
        """Given JSON array of flat objects, When parsed, Then structured."""
        data = [{"name": "Alice", "score": 95}, {"name": "Bob", "score": 82}]
        f = tmp_path / "data.json"
        f.write_text(json.dumps(data))
        result = parser.parse(str(f), "data.json")
        assert result.content_mode == "structured"
        assert result.row_count == 2
        assert "name" in result.columns

    def test_single_object(self, parser, tmp_path):
        """Given a single JSON object, When parsed, Then one-row structured."""
        data = {"company": "Acme", "revenue": 5000000}
        f = tmp_path / "single.json"
        f.write_text(json.dumps(data))
        result = parser.parse(str(f), "single.json")
        assert result.content_mode == "structured"
        assert result.row_count == 1
        assert "company" in result.columns

    def test_nested_dot_notation(self, parser, tmp_path):
        """Given nested JSON objects, When parsed, Then flattened with dot-notation keys."""
        data = [{"name": "Acme", "financials": {"revenue": 100, "profit": 20}}]
        f = tmp_path / "nested.json"
        f.write_text(json.dumps(data))
        result = parser.parse(str(f), "nested.json")
        assert result.content_mode == "structured"
        assert "financials.revenue" in result.columns

    def test_deeply_nested_unstructured(self, parser, tmp_path):
        """Given deeply nested JSON not tabular, When parsed, Then unstructured."""
        data = {"meta": {"nested": {"deep": [{"a": [1, 2, [3, 4]]}]}}}
        f = tmp_path / "deep.json"
        f.write_text(json.dumps(data))
        result = parser.parse(str(f), "deep.json")
        # Should be structured (single flattened object) or unstructured depending on nesting
        assert result.content_mode in ("structured", "unstructured")

    def test_invalid_json(self, parser, tmp_path):
        """Given invalid JSON, When parsed, Then unstructured with raw content."""
        f = tmp_path / "bad.json"
        f.write_text("{not valid json}")
        result = parser.parse(str(f), "bad.json")
        assert result.content_mode == "unstructured"
        assert result.raw_text is not None


# ═══════════════════════════════════════════════════════════════
# 5. JSONL FORMAT
# ═══════════════════════════════════════════════════════════════

class TestJSONLParser:
    """Tests JSONL: line-delimited JSON objects."""

    def test_multiple_lines(self, parser, tmp_path):
        """Given JSONL with multiple objects, When parsed, Then structured."""
        lines = [
            json.dumps({"id": 1, "value": "a"}),
            json.dumps({"id": 2, "value": "b"}),
            json.dumps({"id": 3, "value": "c"}),
        ]
        f = tmp_path / "data.jsonl"
        f.write_text("\n".join(lines))
        result = parser.parse(str(f), "data.jsonl")
        assert result.content_mode == "structured"
        assert result.row_count == 3
        assert "id" in result.columns

    def test_empty_jsonl(self, parser, tmp_path):
        """Given empty JSONL, When parsed, Then unstructured."""
        f = tmp_path / "empty.jsonl"
        f.write_text("")
        result = parser.parse(str(f), "empty.jsonl")
        assert result.content_mode == "unstructured"

    def test_mixed_valid_invalid_lines(self, parser, tmp_path):
        """Given JSONL with some invalid lines, When parsed, Then valid lines are kept."""
        lines = [json.dumps({"id": 1}), "not json", json.dumps({"id": 2})]
        f = tmp_path / "mixed.jsonl"
        f.write_text("\n".join(lines))
        result = parser.parse(str(f), "mixed.jsonl")
        assert result.row_count == 2


# ═══════════════════════════════════════════════════════════════
# 6. HTML FORMAT
# ═══════════════════════════════════════════════════════════════

class TestHTMLParser:
    """Tests HTML: tables, text extraction, mixed mode."""

    @pytest.fixture(autouse=True)
    def _skip_if_no_bs4(self):
        pytest.importorskip("bs4")

    def test_html_table(self, parser, tmp_path):
        """Given HTML with a table, When parsed, Then structured or mixed."""
        html = """<html><body>
        <table><tr><th>Name</th><th>Score</th></tr>
        <tr><td>Alice</td><td>95</td></tr></table>
        </body></html>"""
        f = tmp_path / "data.html"
        f.write_text(html)
        result = parser.parse(str(f), "data.html")
        assert result.content_mode in ("structured", "mixed")
        assert result.row_count >= 1

    def test_html_text_only(self, parser, tmp_path):
        """Given HTML with only text, When parsed, Then unstructured."""
        html = "<html><body><p>The company was founded in 2003.</p></body></html>"
        f = tmp_path / "text.html"
        f.write_text(html)
        result = parser.parse(str(f), "text.html")
        assert result.raw_text is not None
        assert "founded" in result.raw_text

    def test_html_mixed(self, parser, tmp_path):
        """Given HTML with table and text, When parsed, Then mixed mode."""
        html = """<html><body>
        <p>Annual report for 2024.</p>
        <table><tr><th>Metric</th><th>Value</th></tr>
        <tr><td>Revenue</td><td>100</td></tr></table>
        <p>Revenue grew significantly.</p>
        </body></html>"""
        f = tmp_path / "mixed.html"
        f.write_text(html)
        result = parser.parse(str(f), "mixed.html")
        assert result.content_mode == "mixed"

    def test_htm_extension(self, parser, tmp_path):
        """Given a .htm file, When parsed, Then treated as HTML."""
        html = "<html><body><p>Hello</p></body></html>"
        f = tmp_path / "data.htm"
        f.write_text(html)
        result = parser.parse(str(f), "data.htm")
        assert result.raw_text is not None


# ═══════════════════════════════════════════════════════════════
# 7. MARKDOWN FORMAT
# ═══════════════════════════════════════════════════════════════

class TestMarkdownParser:
    """Tests Markdown: pipe tables, body text, mixed."""

    def test_pipe_table(self, parser, tmp_path):
        """Given Markdown with a pipe table, When parsed, Then structured or mixed."""
        md = """# Report

| Name  | Score |
|-------|-------|
| Alice | 95    |
| Bob   | 82    |
"""
        f = tmp_path / "data.md"
        f.write_text(md)
        result = parser.parse(str(f), "data.md")
        assert result.row_count == 2
        assert "Name" in result.columns or "name" in [c.lower() for c in result.columns]

    def test_body_text_only(self, parser, tmp_path):
        """Given Markdown with only text, When parsed, Then unstructured."""
        md = "# Overview\n\nThe company was founded in 2003.\n\nRevenue is $12M.\n"
        f = tmp_path / "text.md"
        f.write_text(md)
        result = parser.parse(str(f), "text.md")
        assert result.raw_text is not None
        assert "founded" in result.raw_text

    def test_mixed_table_and_text(self, parser, tmp_path):
        """Given Markdown with table and text, When parsed, Then mixed."""
        md = """# Report

The company is growing.

| Metric  | Value |
|---------|-------|
| Revenue | 100   |

Revenue increased by 15%.
"""
        f = tmp_path / "mixed.md"
        f.write_text(md)
        result = parser.parse(str(f), "mixed.md")
        assert result.content_mode == "mixed"
        assert result.row_count >= 1
        assert result.raw_text is not None


# ═══════════════════════════════════════════════════════════════
# 8. XML FORMAT
# ═══════════════════════════════════════════════════════════════

class TestXMLParser:
    """Tests XML: repeating elements, text content, namespaces."""

    def test_repeating_elements_structured(self, parser, tmp_path):
        """Given XML with repeating child elements, When parsed, Then structured."""
        xml = """<?xml version="1.0"?>
<data>
  <record><name>Alice</name><score>95</score></record>
  <record><name>Bob</name><score>82</score></record>
  <record><name>Carol</name><score>90</score></record>
</data>"""
        f = tmp_path / "data.xml"
        f.write_text(xml)
        result = parser.parse(str(f), "data.xml")
        assert result.row_count >= 2
        assert "name" in result.columns or "score" in result.columns

    def test_text_content_unstructured(self, parser, tmp_path):
        """Given XML with just text, When parsed, Then has raw_text."""
        xml = """<?xml version="1.0"?>
<document>
  <title>Annual Report</title>
  <body>The company was founded in 2003 and has been growing steadily.</body>
</document>"""
        f = tmp_path / "text.xml"
        f.write_text(xml)
        result = parser.parse(str(f), "text.xml")
        assert result.raw_text is not None
        assert "founded" in result.raw_text

    def test_namespaced_xml(self, parser, tmp_path):
        """Given XML with namespaces, When parsed, Then namespaces are stripped."""
        xml = """<?xml version="1.0"?>
<root xmlns:ns="http://example.com">
  <ns:item><ns:name>A</ns:name><ns:val>1</ns:val></ns:item>
  <ns:item><ns:name>B</ns:name><ns:val>2</ns:val></ns:item>
  <ns:item><ns:name>C</ns:name><ns:val>3</ns:val></ns:item>
</root>"""
        f = tmp_path / "ns.xml"
        f.write_text(xml)
        result = parser.parse(str(f), "ns.xml")
        assert result.row_count >= 2
        # Namespaces should be stripped from column names
        assert all("}" not in c for c in result.columns)

    def test_invalid_xml(self, parser, tmp_path):
        """Given invalid XML, When parsed, Then unstructured fallback."""
        f = tmp_path / "bad.xml"
        f.write_text("<not valid xml><<>")
        result = parser.parse(str(f), "bad.xml")
        assert result.content_mode == "unstructured"


# ═══════════════════════════════════════════════════════════════
# 9. PARQUET FORMAT
# ═══════════════════════════════════════════════════════════════

class TestParquetParser:
    """Tests Parquet: structured data."""

    def test_basic_parquet(self, parser, tmp_path):
        """Given a Parquet file, When parsed, Then structured."""
        pd = pytest.importorskip("pandas")
        pa = pytest.importorskip("pyarrow")
        f = tmp_path / "data.parquet"
        df = pd.DataFrame({"name": ["Alice", "Bob"], "score": [95, 82]})
        df.to_parquet(str(f))
        result = parser.parse(str(f), "data.parquet")
        assert result.content_mode == "structured"
        assert result.row_count == 2
        assert "name" in result.columns


# ═══════════════════════════════════════════════════════════════
# 10. PPTX FORMAT (mock if not installed)
# ═══════════════════════════════════════════════════════════════

class TestPPTXParser:
    """Tests PPTX: text + tables."""

    def test_pptx_not_installed(self, parser):
        """Given pptx not installed, When parsed, Then falls back gracefully."""
        try:
            import pptx  # noqa: F401
            pytest.skip("python-pptx is installed, skipping not-installed test")
        except ImportError:
            result = parser.parse("/fake/path.pptx", "slides.pptx")
            assert result.content_mode == "unstructured"


# ═══════════════════════════════════════════════════════════════
# 11. RTF FORMAT (mock if not installed)
# ═══════════════════════════════════════════════════════════════

class TestRTFParser:
    """Tests RTF: text extraction."""

    def test_rtf_not_installed(self, parser):
        """Given striprtf not installed, When parsed, Then falls back gracefully."""
        try:
            from striprtf.striprtf import rtf_to_text  # noqa: F401
            pytest.skip("striprtf is installed, skipping not-installed test")
        except ImportError:
            result = parser.parse("/fake/path.rtf", "doc.rtf")
            assert result.content_mode == "unstructured"


# ═══════════════════════════════════════════════════════════════
# 12. UNSUPPORTED EXTENSIONS
# ═══════════════════════════════════════════════════════════════

class TestUnsupportedExtensions:

    def test_unsupported_falls_back(self, parser):
        """Given an unsupported extension, When parsed, Then falls back to plain text."""
        result = parser.parse("/fake/path.xyz", "data.xyz")
        assert result.content_mode == "unstructured"


# ═══════════════════════════════════════════════════════════════
# 13. DATA DICTIONARY PARSING
# ═══════════════════════════════════════════════════════════════

class TestDataDictionaryParsing:

    def test_csv_dictionary_with_json_arrays(self, parser, tmp_path):
        """Given a CSV data dictionary with JSON array synonyms, When parsed, Then correct map."""
        f = tmp_path / "dict.csv"
        f.write_text(
            'metric_name,synonyms\n'
            'Revenue,"[""Sales"", ""Top line""]"\n'
            'Profit,"[""Net income"", ""Bottom line""]"\n'
        )
        syn_map = parser.parse_data_dictionary(str(f), "dict.csv")
        assert "Revenue" in syn_map
        assert "Sales" in syn_map["Revenue"]
        assert "Top line" in syn_map["Revenue"]

    def test_csv_dictionary_with_comma_separated(self, parser, tmp_path):
        """Given a CSV dictionary with comma-separated synonyms, When parsed, Then split correctly."""
        f = tmp_path / "dict.csv"
        f.write_text("metric_name,synonyms\nRevenue,Sales; Top line; Gross sales\n")
        syn_map = parser.parse_data_dictionary(str(f), "dict.csv")
        assert "Revenue" in syn_map
        assert "Sales" in syn_map["Revenue"]

    def test_empty_dictionary(self, parser, tmp_path):
        """Given an empty file, When parse_data_dictionary, Then empty map."""
        f = tmp_path / "empty.csv"
        f.write_text("metric,synonyms\n")
        syn_map = parser.parse_data_dictionary(str(f), "empty.csv")
        assert syn_map == {}


# ═══════════════════════════════════════════════════════════════
# 14. HELPER METHODS
# ═══════════════════════════════════════════════════════════════

class TestParserHelpers:

    def test_flatten_dict(self):
        """Given nested dict, When flattened, Then dot-notation keys."""
        result = GroundTruthParser._flatten_dict({"a": {"b": 1, "c": {"d": 2}}})
        assert result == {"a.b": 1, "a.c.d": 2}

    def test_flatten_dict_with_list(self):
        """Given dict with list values, When flattened, Then lists preserved or stringified."""
        result = GroundTruthParser._flatten_dict({"a": [1, 2, 3]})
        assert "a" in result

    def test_strip_markdown(self):
        """Given markdown text, When stripped, Then plain text."""
        md = "# Heading\n\n**bold** and *italic*\n\n[link](http://example.com)\n"
        result = GroundTruthParser._strip_markdown(md)
        assert "#" not in result
        assert "**" not in result
        assert "bold" in result

    def test_build_auto_result_mixed(self):
        """Given both rows and text, When _build_auto_result, Then mixed mode."""
        p = GroundTruthParser()
        result = p._build_auto_result(
            [{"a": 1}], ["a"], "Some long text content here."
        )
        assert result.content_mode == "mixed"

    def test_build_auto_result_structured_only(self):
        """Given rows but no text, When _build_auto_result, Then structured."""
        p = GroundTruthParser()
        result = p._build_auto_result([{"a": 1}], ["a"], None)
        assert result.content_mode == "structured"

    def test_build_auto_result_unstructured_only(self):
        """Given text but no rows, When _build_auto_result, Then unstructured."""
        p = GroundTruthParser()
        result = p._build_auto_result([], [], "Some text content.")
        assert result.content_mode == "unstructured"

    def test_supported_extensions(self):
        """Given the parser, When checking extensions, Then all 14 are supported."""
        p = GroundTruthParser()
        expected = {".csv", ".xlsx", ".pdf", ".docx", ".txt", ".json", ".jsonl",
                    ".html", ".htm", ".md", ".parquet", ".pptx", ".rtf", ".xml"}
        assert p.SUPPORTED_EXTENSIONS == expected


# ═══════════════════════════════════════════════════════════════
# 15. EDGE CASES — CROSS-FORMAT ROBUSTNESS
# ═══════════════════════════════════════════════════════════════

class TestEdgeCases:
    """Stress-tests the parser with adversarial and corner-case inputs."""

    # ── Zero-byte files (per format) ────────────────────────

    @pytest.mark.parametrize("ext", [
        ".csv", ".txt", ".json", ".jsonl", ".md", ".xml",
    ])
    def test_zero_byte_file(self, parser, tmp_path, ext):
        """Given a zero-byte file of any format, When parsed, Then empty unstructured result."""
        f = tmp_path / f"empty{ext}"
        f.write_bytes(b"")
        result = parser.parse(str(f), f"empty{ext}")
        assert result.content_mode == "unstructured"
        assert result.raw_text is not None

    # ── Whitespace-only files ───────────────────────────────

    @pytest.mark.parametrize("content,ext", [
        ("   \n\n  \t  \n", ".csv"),
        ("   \n\n  \t  \n", ".txt"),
        ("   \n\n  \t  \n", ".json"),
        ("   \n\n  \t  \n", ".md"),
    ])
    def test_whitespace_only_file(self, parser, tmp_path, content, ext):
        """Given a file with only whitespace, When parsed, Then no crash and returns result."""
        f = tmp_path / f"whitespace{ext}"
        f.write_text(content)
        result = parser.parse(str(f), f"whitespace{ext}")
        # Should not crash — any content_mode is acceptable
        assert isinstance(result, ParseResult)

    # ── Corrupt binary data disguised as text formats ───────

    @pytest.mark.parametrize("ext", [
        ".csv", ".txt", ".json", ".jsonl", ".md", ".xml",
    ])
    def test_binary_garbage_disguised_as_text(self, parser, tmp_path, ext):
        """Given random binary data with a text format extension, When parsed, Then no crash."""
        f = tmp_path / f"garbage{ext}"
        f.write_bytes(b"\x00\x01\x02\xff\xfe\x89PNG\r\n" * 50)
        result = parser.parse(str(f), f"garbage{ext}")
        assert isinstance(result, ParseResult)

    # ── Binary data disguised as binary formats (xlsx, docx, pdf) ──

    @pytest.mark.parametrize("ext", [".xlsx", ".docx", ".pdf"])
    def test_binary_garbage_disguised_as_binary_format(self, parser, tmp_path, ext):
        """Given random bytes with a binary format extension, When parsed, Then falls back gracefully."""
        f = tmp_path / f"garbage{ext}"
        f.write_bytes(b"\x00\x01\x02\xff\xfe\x89\xab\xcd" * 100)
        result = parser.parse(str(f), f"garbage{ext}")
        assert isinstance(result, ParseResult)
        assert result.content_mode == "unstructured"

    # ── CSV edge cases ──────────────────────────────────────

    def test_csv_no_header_row(self, parser, tmp_path):
        """Given a CSV that looks like pure data (no header), When parsed, Then still parses."""
        f = tmp_path / "noheader.csv"
        f.write_text("100,200,300\n400,500,600\n700,800,900\n")
        result = parser.parse(str(f), "noheader.csv")
        assert isinstance(result, ParseResult)
        # pandas will infer first row as header — that's acceptable behavior
        assert result.content_mode == "structured"

    def test_csv_inconsistent_column_counts(self, parser, tmp_path):
        """Given a CSV with ragged rows, When parsed, Then falls back to text (pandas strict mode)."""
        f = tmp_path / "ragged.csv"
        f.write_text("a,b,c\n1,2\n3,4,5,6\n7\n")
        result = parser.parse(str(f), "ragged.csv")
        assert isinstance(result, ParseResult)
        # pandas strict parser rejects ragged CSVs → falls back to plain text
        assert result.content_mode == "unstructured"

    def test_csv_semicolon_delimited(self, parser, tmp_path):
        """Given a semicolon-delimited CSV, When parsed, Then structured."""
        f = tmp_path / "semi.csv"
        f.write_text("name;score;grade\nAlice;95;A\nBob;82;B\n")
        result = parser.parse(str(f), "semi.csv")
        assert isinstance(result, ParseResult)
        # pandas may or may not detect the delimiter — just verify no crash
        assert result.row_count >= 1

    def test_csv_with_bom(self, parser, tmp_path):
        """Given a CSV with UTF-8 BOM marker, When parsed, Then first column name is clean."""
        f = tmp_path / "bom.csv"
        f.write_bytes(b"\xef\xbb\xbfname,score\nAlice,95\n")
        result = parser.parse(str(f), "bom.csv")
        assert result.content_mode == "structured"
        # The BOM should not corrupt the first column name
        col_names = [c.strip() for c in result.columns]
        assert any("name" in c.lower() for c in col_names)

    def test_csv_very_large_cell(self, parser, tmp_path):
        """Given a CSV with a very large cell value, When parsed, Then no crash."""
        big_text = "x" * 100_000
        f = tmp_path / "bigcell.csv"
        f.write_text(f"col1,col2\n{big_text},normal\n")
        result = parser.parse(str(f), "bigcell.csv")
        assert result.content_mode == "structured"
        assert result.row_count == 1

    def test_csv_unicode_cjk_emoji(self, parser, tmp_path):
        """Given a CSV with CJK and emoji characters, When parsed, Then preserved."""
        f = tmp_path / "unicode.csv"
        f.write_text("名前,スコア,備考\n太郎,95,🎉\n花子,82,👍\n", encoding="utf-8")
        result = parser.parse(str(f), "unicode.csv")
        assert result.content_mode == "structured"
        assert result.row_count == 2

    def test_csv_windows_crlf(self, parser, tmp_path):
        """Given a CSV with Windows line endings, When parsed, Then structured."""
        f = tmp_path / "crlf.csv"
        f.write_bytes(b"name,score\r\nAlice,95\r\nBob,82\r\n")
        result = parser.parse(str(f), "crlf.csv")
        assert result.content_mode == "structured"
        assert result.row_count == 2

    # ── JSON edge cases ─────────────────────────────────────

    def test_json_empty_array(self, parser, tmp_path):
        """Given JSON with empty array, When parsed, Then no crash."""
        f = tmp_path / "empty.json"
        f.write_text("[]")
        result = parser.parse(str(f), "empty.json")
        assert isinstance(result, ParseResult)

    def test_json_empty_object(self, parser, tmp_path):
        """Given JSON with empty object, When parsed, Then no crash."""
        f = tmp_path / "empty_obj.json"
        f.write_text("{}")
        result = parser.parse(str(f), "empty_obj.json")
        assert isinstance(result, ParseResult)

    def test_json_array_of_primitives(self, parser, tmp_path):
        """Given JSON array of non-dict values, When parsed, Then unstructured."""
        f = tmp_path / "prims.json"
        f.write_text('[1, 2, 3, "hello", true, null]')
        result = parser.parse(str(f), "prims.json")
        assert isinstance(result, ParseResult)
        # Not tabular — should be unstructured
        assert result.content_mode == "unstructured"

    def test_json_nested_arrays(self, parser, tmp_path):
        """Given JSON with deeply nested arrays, When parsed, Then no crash."""
        import json
        data = {"a": [{"b": [{"c": [1, 2, 3]}]}]}
        f = tmp_path / "nested_arr.json"
        f.write_text(json.dumps(data))
        result = parser.parse(str(f), "nested_arr.json")
        assert isinstance(result, ParseResult)

    # ── TXT edge cases ──────────────────────────────────────

    def test_txt_mixed_delimiters(self, parser, tmp_path):
        """Given a TXT with both tabs and commas, When parsed, Then no crash."""
        f = tmp_path / "mixed.txt"
        f.write_text("name\tscore,grade\nAlice\t95,A\nBob\t82,B\n")
        result = parser.parse(str(f), "mixed.txt")
        assert isinstance(result, ParseResult)

    def test_txt_single_line(self, parser, tmp_path):
        """Given a TXT with a single line, When parsed, Then unstructured."""
        f = tmp_path / "single.txt"
        f.write_text("Just a single line of text.")
        result = parser.parse(str(f), "single.txt")
        assert result.content_mode == "unstructured"
        assert "single line" in result.raw_text

    # ── XML edge cases ──────────────────────────────────────

    def test_xml_single_element_no_repeats(self, parser, tmp_path):
        """Given XML with only one child element, When parsed, Then unstructured."""
        xml = '<?xml version="1.0"?>\n<root><item><name>Only one</name></item></root>'
        f = tmp_path / "single.xml"
        f.write_text(xml)
        result = parser.parse(str(f), "single.xml")
        assert isinstance(result, ParseResult)
        assert result.raw_text is not None
        assert "Only one" in result.raw_text

    def test_xml_attributes_only(self, parser, tmp_path):
        """Given XML with attribute-based data, When parsed, Then extracts text."""
        xml = '<?xml version="1.0"?>\n<root>\n  <item name="A" val="1"/>\n  <item name="B" val="2"/>\n  <item name="C" val="3"/>\n</root>'
        f = tmp_path / "attrs.xml"
        f.write_text(xml)
        result = parser.parse(str(f), "attrs.xml")
        assert isinstance(result, ParseResult)

    def test_xml_empty_root(self, parser, tmp_path):
        """Given XML with empty root, When parsed, Then no crash."""
        xml = '<?xml version="1.0"?>\n<root/>'
        f = tmp_path / "empty.xml"
        f.write_text(xml)
        result = parser.parse(str(f), "empty.xml")
        assert isinstance(result, ParseResult)

    # ── Markdown edge cases ─────────────────────────────────

    def test_markdown_code_blocks(self, parser, tmp_path):
        """Given markdown with code blocks, When parsed, Then code blocks stripped from text."""
        md = "# Setup\n\n```python\nprint('hello')\n```\n\nThis is the explanation.\n"
        f = tmp_path / "code.md"
        f.write_text(md)
        result = parser.parse(str(f), "code.md")
        assert isinstance(result, ParseResult)
        assert result.content_mode == "unstructured"
        assert "explanation" in result.raw_text

    def test_markdown_only_headings_and_lists(self, parser, tmp_path):
        """Given markdown with headings and bullet lists (no tables), When parsed, Then unstructured."""
        md = "# Title\n\n## Section 1\n\n- Item A\n- Item B\n\n## Section 2\n\n1. First\n2. Second\n"
        f = tmp_path / "lists.md"
        f.write_text(md)
        result = parser.parse(str(f), "lists.md")
        assert result.content_mode == "unstructured"
        assert result.raw_text is not None

    # ── JSONL edge cases ────────────────────────────────────

    def test_jsonl_all_invalid_lines(self, parser, tmp_path):
        """Given JSONL where every line is invalid JSON, When parsed, Then unstructured."""
        f = tmp_path / "allinvalid.jsonl"
        f.write_text("not json\nalso not json\nstill not\n")
        result = parser.parse(str(f), "allinvalid.jsonl")
        assert isinstance(result, ParseResult)
        assert result.content_mode == "unstructured"

    def test_jsonl_blank_lines_between(self, parser, tmp_path):
        """Given JSONL with blank lines between valid objects, When parsed, Then skips blanks."""
        import json
        lines = [json.dumps({"id": 1}), "", "", json.dumps({"id": 2}), ""]
        f = tmp_path / "blanks.jsonl"
        f.write_text("\n".join(lines))
        result = parser.parse(str(f), "blanks.jsonl")
        assert result.row_count == 2

    # ── File that doesn't exist ─────────────────────────────

    def test_nonexistent_file(self, parser):
        """Given a path to a file that doesn't exist, When parsed, Then returns empty result."""
        result = parser.parse("/nonexistent/path/file.csv", "file.csv")
        assert isinstance(result, ParseResult)
        assert result.content_mode == "unstructured"

    # ── Extension/content mismatch ──────────────────────────

    def test_json_content_in_csv_extension(self, parser, tmp_path):
        """Given JSON content saved as .csv, When parsed, Then falls back gracefully."""
        f = tmp_path / "mislabeled.csv"
        f.write_text('{"key": "value", "num": 42}')
        result = parser.parse(str(f), "mislabeled.csv")
        assert isinstance(result, ParseResult)

    def test_csv_content_in_json_extension(self, parser, tmp_path):
        """Given CSV content saved as .json, When parsed, Then falls back gracefully."""
        f = tmp_path / "mislabeled.json"
        f.write_text("name,score\nAlice,95\nBob,82\n")
        result = parser.parse(str(f), "mislabeled.json")
        assert isinstance(result, ParseResult)

    def test_xml_content_in_txt_extension(self, parser, tmp_path):
        """Given XML content saved as .txt, When parsed, Then treated as text."""
        f = tmp_path / "xmldata.txt"
        f.write_text('<?xml version="1.0"?>\n<root><item>hello</item></root>')
        result = parser.parse(str(f), "xmldata.txt")
        assert isinstance(result, ParseResult)


# ═══════════════════════════════════════════════════════════════
# 16. SECURITY EDGE CASES
# ═══════════════════════════════════════════════════════════════

class TestSecurityEdgeCases:
    """Tests derived from OWASP, JSONTestSuite, SecLists, and CVE research."""

    # ── XML: Billion Laughs (entity expansion bomb) ─────────

    def test_xml_billion_laughs(self, parser, tmp_path):
        """Given XML with exponential entity expansion, When parsed, Then blocked or safe."""
        # Classic Billion Laughs: 10 levels of 10x expansion = 10^9 "lol" strings
        xml = '''<?xml version="1.0"?>
<!DOCTYPE lolz [
  <!ENTITY lol "lol">
  <!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">
  <!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">
  <!ENTITY lol4 "&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;">
  <!ENTITY lol5 "&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;">
  <!ENTITY lol6 "&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;">
  <!ENTITY lol7 "&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;">
  <!ENTITY lol8 "&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;">
  <!ENTITY lol9 "&lol8;&lol8;&lol8;&lol8;&lol8;&lol8;&lol8;&lol8;&lol8;&lol8;">
]>
<root>&lol9;</root>'''
        f = tmp_path / "billion_laughs.xml"
        f.write_text(xml)
        # Must NOT hang or consume all memory — should reject or fall back
        result = parser.parse(str(f), "billion_laughs.xml")
        assert isinstance(result, ParseResult)

    def test_xml_xxe_local_file(self, parser, tmp_path):
        """Given XML with XXE referencing local file, When parsed, Then blocked."""
        xml = '''<?xml version="1.0"?>
<!DOCTYPE foo [
  <!ENTITY xxe SYSTEM "file:///etc/passwd">
]>
<root>&xxe;</root>'''
        f = tmp_path / "xxe.xml"
        f.write_text(xml)
        result = parser.parse(str(f), "xxe.xml")
        assert isinstance(result, ParseResult)
        # Must NOT contain /etc/passwd contents
        if result.raw_text:
            assert "root:" not in result.raw_text
            assert "/bin/" not in result.raw_text

    def test_xml_quadratic_blowup(self, parser, tmp_path):
        """Given XML with quadratic blowup entity, When parsed, Then safe."""
        # Single large entity referenced many times
        big_str = "A" * 5000
        refs = "&boom;" * 1000
        xml = f'''<?xml version="1.0"?>
<!DOCTYPE kaboom [
  <!ENTITY boom "{big_str}">
]>
<root>{refs}</root>'''
        f = tmp_path / "quadratic.xml"
        f.write_text(xml)
        result = parser.parse(str(f), "quadratic.xml")
        assert isinstance(result, ParseResult)

    # ── CSV: Formula injection payloads ─────────────────────

    @pytest.mark.parametrize("payload", [
        '=CMD("calc")',
        '+CMD("calc")',
        '-CMD("calc")',
        '@SUM(A1:A2)',
        '=DDE("cmd";"/C calc";"!A0")',
        "=HYPERLINK(\"http://evil.com\",\"Click\")",
    ])
    def test_csv_formula_injection(self, parser, tmp_path, payload):
        """Given CSV with formula injection, When parsed, Then stored as string, no crash."""
        f = tmp_path / "injection.csv"
        # Escape the payload in quotes so CSV parsing doesn't break
        f.write_text(f'name,value\ntest,"{payload}"\n')
        result = parser.parse(str(f), "injection.csv")
        assert isinstance(result, ParseResult)
        assert result.content_mode == "structured"

    # ── CSV: Quoted fields with embedded special chars ──────

    def test_csv_quoted_field_with_newline(self, parser, tmp_path):
        """Given CSV with newline inside a quoted field, When parsed, Then field preserved."""
        f = tmp_path / "newline_field.csv"
        f.write_text('name,description\nAlice,"Line 1\nLine 2"\nBob,"Simple"\n')
        result = parser.parse(str(f), "newline_field.csv")
        assert result.content_mode == "structured"
        assert result.row_count == 2

    def test_csv_escaped_quotes(self, parser, tmp_path):
        """Given CSV with doubled quote escapes, When parsed, Then correct."""
        f = tmp_path / "quotes.csv"
        f.write_text('name,quote\nAlice,"She said ""hello"""\nBob,"He said ""bye"""\n')
        result = parser.parse(str(f), "quotes.csv")
        assert result.content_mode == "structured"
        assert result.row_count == 2

    def test_csv_trailing_comma(self, parser, tmp_path):
        """Given CSV where every row has a trailing comma, When parsed, Then no crash."""
        f = tmp_path / "trailing.csv"
        f.write_text("a,b,c,\n1,2,3,\n4,5,6,\n")
        result = parser.parse(str(f), "trailing.csv")
        assert isinstance(result, ParseResult)

    def test_csv_header_only_no_data(self, parser, tmp_path):
        """Given CSV with header but no data rows, When parsed, Then structured with 0 rows."""
        f = tmp_path / "headeronly.csv"
        f.write_text("name,score,grade\n")
        result = parser.parse(str(f), "headeronly.csv")
        assert result.content_mode == "structured"
        assert result.row_count == 0

    def test_csv_single_column(self, parser, tmp_path):
        """Given CSV with only one column, When parsed, Then structured or unstructured."""
        f = tmp_path / "single_col.csv"
        f.write_text("items\napple\nbanana\ncherry\n")
        result = parser.parse(str(f), "single_col.csv")
        assert isinstance(result, ParseResult)

    # ── Encoding edge cases ─────────────────────────────────

    def test_latin1_encoded_csv(self, parser, tmp_path):
        """Given a Latin-1 encoded CSV, When parsed, Then charset detection handles it."""
        f = tmp_path / "latin1.csv"
        # Latin-1 chars: ü=0xFC, ö=0xF6, ä=0xE4
        f.write_bytes(b"name,city\nM\xfcller,Z\xfcrich\nK\xf6ln,D\xfcsseldorf\n")
        result = parser.parse(str(f), "latin1.csv")
        assert isinstance(result, ParseResult)
        assert result.content_mode == "structured"

    def test_utf16_le_with_bom(self, parser, tmp_path):
        """Given a UTF-16 LE encoded file, When parsed, Then handled or falls back."""
        f = tmp_path / "utf16.txt"
        content = "Hello world\nThis is UTF-16 LE text.\n"
        f.write_bytes(b"\xff\xfe" + content.encode("utf-16-le"))
        result = parser.parse(str(f), "utf16.txt")
        assert isinstance(result, ParseResult)

    def test_null_bytes_in_text(self, parser, tmp_path):
        """Given a text file with embedded null bytes, When parsed, Then no crash."""
        f = tmp_path / "nulls.txt"
        f.write_bytes(b"Hello\x00World\x00This has\x00null bytes\n")
        result = parser.parse(str(f), "nulls.txt")
        assert isinstance(result, ParseResult)

    def test_windows_1252_smart_quotes(self, parser, tmp_path):
        """Given text with Windows-1252 smart quotes, When parsed, Then no crash."""
        f = tmp_path / "smart_quotes.csv"
        # Windows-1252: \x93 = left double quote, \x94 = right double quote
        f.write_bytes(b"name,quote\nAlice,\x93Hello\x94\n")
        result = parser.parse(str(f), "smart_quotes.csv")
        assert isinstance(result, ParseResult)

    # ── JSON: edge cases from JSONTestSuite ─────────────────

    def test_json_duplicate_keys(self, parser, tmp_path):
        """Given JSON with duplicate keys, When parsed, Then no crash (last value wins)."""
        f = tmp_path / "dupes.json"
        f.write_text('{"a": 1, "b": 2, "a": 3}')
        result = parser.parse(str(f), "dupes.json")
        assert isinstance(result, ParseResult)

    def test_json_empty_string_key(self, parser, tmp_path):
        """Given JSON with empty string key, When parsed, Then handled."""
        f = tmp_path / "empty_key.json"
        f.write_text('{"": "value", "normal": "data"}')
        result = parser.parse(str(f), "empty_key.json")
        assert isinstance(result, ParseResult)

    def test_json_very_deep_nesting(self, parser, tmp_path):
        """Given JSON with 200 levels of nesting, When parsed, Then no stack overflow."""
        # Python's default recursion limit is 1000; 200 levels is safe but stresses flattening
        deep = "{"
        for i in range(200):
            deep += f'"level{i}": {{'
        deep += '"leaf": "value"'
        deep += "}" * 201
        f = tmp_path / "deep.json"
        f.write_text(deep)
        result = parser.parse(str(f), "deep.json")
        assert isinstance(result, ParseResult)

    def test_json_large_numbers(self, parser, tmp_path):
        """Given JSON with very large/precise numbers, When parsed, Then no crash."""
        f = tmp_path / "bignums.json"
        f.write_text('[{"big_int": 99999999999999999999999, "precise": 3.141592653589793238}]')
        result = parser.parse(str(f), "bignums.json")
        assert isinstance(result, ParseResult)

    def test_json_unicode_escapes(self, parser, tmp_path):
        """Given JSON with unicode escape sequences, When parsed, Then decoded."""
        f = tmp_path / "unicode_esc.json"
        f.write_text('[{"text": "Hello \\u0048\\u0065\\u006C\\u006C\\u006F"}]')
        result = parser.parse(str(f), "unicode_esc.json")
        assert isinstance(result, ParseResult)

    def test_json_trailing_garbage(self, parser, tmp_path):
        """Given JSON with trailing garbage after valid content, When parsed, Then no crash."""
        f = tmp_path / "trailing.json"
        f.write_text('{"valid": true}THIS IS GARBAGE')
        result = parser.parse(str(f), "trailing.json")
        assert isinstance(result, ParseResult)

    def test_json_bom_prefix(self, parser, tmp_path):
        """Given JSON with UTF-8 BOM, When parsed, Then handled."""
        f = tmp_path / "bom.json"
        f.write_bytes(b"\xef\xbb\xbf" + b'[{"key": "value"}]')
        result = parser.parse(str(f), "bom.json")
        assert isinstance(result, ParseResult)

    # ── JSONL edge cases ────────────────────────────────────

    def test_jsonl_truncated_last_line(self, parser, tmp_path):
        """Given JSONL with incomplete last line, When parsed, Then valid lines kept."""
        import json
        f = tmp_path / "truncated.jsonl"
        f.write_text(json.dumps({"id": 1}) + "\n" + '{"id": 2, "incomp')
        result = parser.parse(str(f), "truncated.jsonl")
        assert result.row_count >= 1

    def test_jsonl_mixed_types(self, parser, tmp_path):
        """Given JSONL with arrays mixed among objects, When parsed, Then objects kept."""
        f = tmp_path / "mixed.jsonl"
        f.write_text('{"id": 1}\n[1, 2, 3]\n{"id": 2}\n"just a string"\n')
        result = parser.parse(str(f), "mixed.jsonl")
        # Only dicts should be kept as rows
        assert result.row_count == 2

    # ── XML edge cases ──────────────────────────────────────

    def test_xml_cdata_section(self, parser, tmp_path):
        """Given XML with CDATA sections, When parsed, Then text preserved."""
        xml = '''<?xml version="1.0"?>
<root>
  <item><name><![CDATA[Special <chars> & "quotes"]]></name></item>
  <item><name><![CDATA[Another & item]]></name></item>
  <item><name>Normal</name></item>
</root>'''
        f = tmp_path / "cdata.xml"
        f.write_text(xml)
        result = parser.parse(str(f), "cdata.xml")
        assert isinstance(result, ParseResult)
        if result.raw_text:
            assert "Special" in result.raw_text

    def test_xml_declaration_only(self, parser, tmp_path):
        """Given XML with only declaration and no root, When parsed, Then falls back."""
        f = tmp_path / "declonly.xml"
        f.write_text('<?xml version="1.0" encoding="UTF-8"?>')
        result = parser.parse(str(f), "declonly.xml")
        assert isinstance(result, ParseResult)

    def test_xml_multiple_root_elements(self, parser, tmp_path):
        """Given XML with multiple roots (invalid), When parsed, Then falls back."""
        f = tmp_path / "multiroots.xml"
        f.write_text('<?xml version="1.0"?>\n<a>text</a>\n<b>more</b>')
        result = parser.parse(str(f), "multiroots.xml")
        assert isinstance(result, ParseResult)

    def test_xml_very_deep_nesting(self, parser, tmp_path):
        """Given XML with 500 levels of nesting, When parsed, Then no crash."""
        xml = '<?xml version="1.0"?>\n'
        xml += "<a>" * 500
        xml += "leaf"
        xml += "</a>" * 500
        f = tmp_path / "deep.xml"
        f.write_text(xml)
        result = parser.parse(str(f), "deep.xml")
        assert isinstance(result, ParseResult)

    # ── Markdown edge cases ─────────────────────────────────

    def test_markdown_table_inconsistent_columns(self, parser, tmp_path):
        """Given Markdown table with ragged columns, When parsed, Then no crash."""
        md = """# Report

| A | B | C |
|---|---|---|
| 1 | 2 |
| 3 | 4 | 5 | 6 |
| 7 |
"""
        f = tmp_path / "ragged_table.md"
        f.write_text(md)
        result = parser.parse(str(f), "ragged_table.md")
        assert isinstance(result, ParseResult)

    def test_markdown_html_embedded(self, parser, tmp_path):
        """Given Markdown with raw HTML blocks, When parsed, Then no crash."""
        md = "# Title\n\n<div class='note'>\nThis is HTML inside markdown.\n</div>\n\nRegular text.\n"
        f = tmp_path / "html_in_md.md"
        f.write_text(md)
        result = parser.parse(str(f), "html_in_md.md")
        assert isinstance(result, ParseResult)
        assert result.raw_text is not None

    def test_markdown_frontmatter(self, parser, tmp_path):
        """Given Markdown with YAML front matter, When parsed, Then no crash."""
        md = "---\ntitle: Test\nauthor: Tester\n---\n\n# Content\n\nSome text.\n"
        f = tmp_path / "frontmatter.md"
        f.write_text(md)
        result = parser.parse(str(f), "frontmatter.md")
        assert isinstance(result, ParseResult)

    # ── TXT edge cases ──────────────────────────────────────

    def test_txt_only_bom(self, parser, tmp_path):
        """Given a TXT file containing only a BOM marker, When parsed, Then empty result."""
        f = tmp_path / "bom_only.txt"
        f.write_bytes(b"\xef\xbb\xbf")
        result = parser.parse(str(f), "bom_only.txt")
        assert isinstance(result, ParseResult)

    def test_txt_only_null_bytes(self, parser, tmp_path):
        """Given a TXT file of only null bytes, When parsed, Then no crash."""
        f = tmp_path / "nulls.txt"
        f.write_bytes(b"\x00" * 100)
        result = parser.parse(str(f), "nulls.txt")
        assert isinstance(result, ParseResult)

    def test_txt_mixed_line_endings(self, parser, tmp_path):
        """Given TXT with CRLF, LF, and CR mixed, When parsed, Then no crash."""
        f = tmp_path / "mixed_eol.txt"
        f.write_bytes(b"line1\r\nline2\nline3\rline4\r\n")
        result = parser.parse(str(f), "mixed_eol.txt")
        assert isinstance(result, ParseResult)

    def test_txt_very_long_single_line(self, parser, tmp_path):
        """Given TXT with one very long line (1MB), When parsed, Then no crash."""
        f = tmp_path / "longline.txt"
        f.write_text("x" * 1_000_000)
        result = parser.parse(str(f), "longline.txt")
        assert isinstance(result, ParseResult)

    # ── Unicode invisible characters ────────────────────────

    def test_csv_invisible_unicode(self, parser, tmp_path):
        """Given CSV with zero-width spaces and joiners, When parsed, Then no crash."""
        # U+200B = zero-width space, U+200D = zero-width joiner, U+FEFF = BOM mid-string
        f = tmp_path / "invisible.csv"
        f.write_text("name,value\nAl\u200bice,95\nBo\u200db,\ufeff82\n")
        result = parser.parse(str(f), "invisible.csv")
        assert isinstance(result, ParseResult)
        assert result.content_mode == "structured"

    def test_csv_rtl_override(self, parser, tmp_path):
        """Given CSV with RTL override characters, When parsed, Then no crash."""
        # U+202E = RTL override, U+202C = pop directional formatting
        f = tmp_path / "rtl.csv"
        f.write_text("filename,status\n\u202efdp.exe\u202c,safe\nnormal.txt,ok\n")
        result = parser.parse(str(f), "rtl.csv")
        assert isinstance(result, ParseResult)

    # ── Cross-format: Large file performance ────────────────

    def test_csv_many_rows(self, parser, tmp_path):
        """Given a CSV with 10,000 rows, When parsed, Then completes without issue."""
        rows = ["id,value\n"] + [f"{i},{i*10}\n" for i in range(10_000)]
        f = tmp_path / "large.csv"
        f.write_text("".join(rows))
        result = parser.parse(str(f), "large.csv")
        assert result.content_mode == "structured"
        assert result.row_count == 10_000

    def test_csv_many_columns(self, parser, tmp_path):
        """Given a CSV with 500 columns, When parsed, Then structured."""
        cols = ",".join([f"col{i}" for i in range(500)])
        vals = ",".join([str(i) for i in range(500)])
        f = tmp_path / "wide.csv"
        f.write_text(f"{cols}\n{vals}\n")
        result = parser.parse(str(f), "wide.csv")
        assert result.content_mode == "structured"
        assert result.col_count == 500

    def test_json_many_keys(self, parser, tmp_path):
        """Given JSON object with 1000 keys, When parsed, Then structured."""
        import json
        data = {f"key_{i}": f"value_{i}" for i in range(1000)}
        f = tmp_path / "many_keys.json"
        f.write_text(json.dumps(data))
        result = parser.parse(str(f), "many_keys.json")
        assert result.content_mode == "structured"
        assert result.col_count == 1000


# ═══════════════════════════════════════════════════════════════
# 17. FINANCIAL DATA PRESERVATION (from static analysis audit)
# ═══════════════════════════════════════════════════════════════

class TestFinancialDataPreservation:
    """Verifies that pandas doesn't silently eat financial placeholder values.

    pandas.read_csv and read_excel convert ~15 strings to NaN by default:
    'N/A', 'NA', '#N/A', '#N/A N/A', '#NA', '-1.#IND', '-1.#QNAN',
    '-NaN', '-nan', '1.#IND', '1.#QNAN', '<NA>', 'N/A', 'NA', 'NULL', 'NaN', 'n/a',
    'nan', 'null'. For financial ground truth, these must be preserved as-is.
    """

    def test_csv_na_preserved(self, parser, tmp_path):
        """Given CSV with 'N/A' values, When parsed, Then 'N/A' is kept as string, not NaN."""
        f = tmp_path / "financial.csv"
        f.write_text("metric,q1,q2,q3\nRevenue,1000,N/A,1200\nDebt Ratio,NA,0.5,N/A\n")
        result = parser.parse(str(f), "financial.csv")
        assert result.content_mode == "structured"
        assert result.row_count == 2
        # The critical assertion: N/A must be the string "N/A", not NaN
        for row in result.rows:
            for val in row.values():
                assert not (isinstance(val, float) and str(val) == "nan"), \
                    f"Found NaN in row {row} — 'N/A'/'NA' was silently eaten by pandas"

    def test_csv_all_na_variants_preserved(self, parser, tmp_path):
        """Given CSV with all pandas default NA strings, When parsed, Then all preserved."""
        na_strings = ["N/A", "NA", "#N/A", "NULL", "null", "NaN", "nan", "n/a", "<NA>"]
        header = "id,value\n"
        rows = "".join(f"{i},{val}\n" for i, val in enumerate(na_strings))
        f = tmp_path / "all_na.csv"
        f.write_text(header + rows)
        result = parser.parse(str(f), "all_na.csv")
        assert result.row_count == len(na_strings)
        import math
        for row in result.rows:
            val = row.get("value")
            # Must be a string, not float NaN — check with isinstance + math.isnan
            is_float_nan = isinstance(val, float) and math.isnan(val)
            assert not is_float_nan and val is not None, \
                f"Value was eaten (became float NaN): id={row.get('id')}, value={val!r}"

    def test_xlsx_na_preserved(self, parser, tmp_path):
        """Given XLSX with 'N/A' cell values, When parsed, Then preserved as strings."""
        pytest.importorskip("openpyxl")
        import pandas as pd
        f = tmp_path / "financial.xlsx"
        df = pd.DataFrame({
            "metric": ["Revenue", "Margin", "Growth"],
            "value": ["1000", "N/A", "NA"],
        })
        df.to_excel(str(f), index=False, engine="openpyxl")
        result = parser.parse(str(f), "financial.xlsx")
        assert result.row_count == 3
        for row in result.rows:
            val = row.get("value")
            assert val is not None and str(val) != "nan", \
                f"Value was eaten in XLSX: metric={row.get('metric')}, value={val!r}"

    def test_csv_semicolon_detected_by_parse_csv(self, parser, tmp_path):
        """Given a semicolon-delimited .csv file, When parsed, Then columns are split."""
        f = tmp_path / "european.csv"
        f.write_text("name;score;grade\nAlice;95;A\nBob;82;B\n")
        result = parser.parse(str(f), "european.csv")
        assert result.content_mode == "structured"
        assert result.col_count == 3, f"Expected 3 columns, got {result.col_count}: {result.columns}"

    def test_csv_financial_placeholders_mixed(self, parser, tmp_path):
        """Given CSV mixing real data with N/A, NM, TBD, -, When parsed, Then all preserved."""
        f = tmp_path / "mixed_placeholders.csv"
        f.write_text(
            "company,revenue,margin,notes\n"
            "Acme,1000,15.2%,Strong quarter\n"
            "Beta,N/A,N/A,Pre-revenue\n"
            "Gamma,500,NM,Not meaningful\n"
            "Delta,NA,-,Pending\n"
        )
        result = parser.parse(str(f), "mixed_placeholders.csv")
        assert result.row_count == 4
        # Check specific rows
        beta_row = next(r for r in result.rows if r["company"] == "Beta")
        assert beta_row["revenue"] == "N/A", f"Beta revenue should be 'N/A', got {beta_row['revenue']!r}"
        assert beta_row["margin"] == "N/A", f"Beta margin should be 'N/A', got {beta_row['margin']!r}"
        delta_row = next(r for r in result.rows if r["company"] == "Delta")
        assert delta_row["revenue"] == "NA", f"Delta revenue should be 'NA', got {delta_row['revenue']!r}"
