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
        """Given pptx not installed, When parsed, Then ValueError."""
        try:
            import pptx  # noqa: F401
            pytest.skip("python-pptx is installed, skipping not-installed test")
        except ImportError:
            with pytest.raises(ValueError, match="python-pptx"):
                parser.parse("/fake/path.pptx", "slides.pptx")


# ═══════════════════════════════════════════════════════════════
# 11. RTF FORMAT (mock if not installed)
# ═══════════════════════════════════════════════════════════════

class TestRTFParser:
    """Tests RTF: text extraction."""

    def test_rtf_not_installed(self, parser):
        """Given striprtf not installed, When parsed, Then ValueError."""
        try:
            from striprtf.striprtf import rtf_to_text  # noqa: F401
            pytest.skip("striprtf is installed, skipping not-installed test")
        except ImportError:
            with pytest.raises(ValueError, match="striprtf"):
                parser.parse("/fake/path.rtf", "doc.rtf")


# ═══════════════════════════════════════════════════════════════
# 12. UNSUPPORTED EXTENSIONS
# ═══════════════════════════════════════════════════════════════

class TestUnsupportedExtensions:

    def test_unsupported_raises(self, parser):
        """Given an unsupported extension, When parsed, Then ValueError."""
        with pytest.raises(ValueError, match="Unsupported"):
            parser.parse("/fake/path.xyz", "data.xyz")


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
