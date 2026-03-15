"""
Built-in Financial Synonym Registry

Canonical metric names → true synonyms + contextual approximations,
sourced from the Q4 Fundamentals Data Dictionary of Equivalences.

This registry is always available as a baseline synonym map, independent
of any user-uploaded data dictionary. When a user DOES upload a data
dictionary, their mappings are merged on top of (and take precedence
over) these defaults.

Usage:
    from app.core.financial_synonyms import FINANCIAL_SYNONYMS, get_all_synonyms

    # Get all synonyms (true + contextual) for a metric:
    syns = get_all_synonyms("Gross profit margin")

    # Get the full registry as a flat synonym_map compatible with
    # GroundedEvaluator's synonym resolution:
    flat_map = build_synonym_map()
"""

from typing import Dict, List, Optional


# ── Registry ──────────────────────────────────────────────────
#
# Each entry:
#   canonical_name: {
#       "true_synonyms": [...],           # interchangeable names
#       "contextual_approximations": [...] # related but NOT identical
#   }

FINANCIAL_SYNONYMS: Dict[str, Dict[str, List[str]]] = {
    "Gross profit margin": {
        "true_synonyms": [
            "Gross margin", "Gross profit %", "Gross profit margin %", "GPM",
            "Gross %", "Gross profitability (margin)", "Gross spread (for some sectors)",
            "Gross profit percentage", "Gross profitability ratio", "Gross income margin",
            "Margin on sales", "GM", "Gross Yield", "The spread",
        ],
        "contextual_approximations": [
            "Contribution margin (when COGS definition aligns)",
            "Gross profit rate",
        ],
    },
    "Net Profit Margin": {
        "true_synonyms": [
            "Net margin", "Net income margin", "Net profit %", "Net income / sales",
            "Net margin %", "NPM", "Profit margin (net)", "Net ROS (return on sales)",
            "Profit margin", "Bottom line margin", "Net profitability ratio",
            "After-tax profit margin", "Return on Sales (ROS)", "Bottom-line margin",
        ],
        "contextual_approximations": [
            "After-tax margin", "Net margin excl. unusual items",
            "Net margin (continuing ops)", "Profitability margin",
        ],
    },
    "LTM Return on Assets (ROA)": {
        "true_synonyms": [
            "ROA", "Return on assets", "Return on average assets", "LTM ROA",
            "TTM ROA", "ROA (TTM)", "ROA %", "Trailing twelve months ROA",
            "Last twelve months ROA", "Rolling twelve months ROA",
            "Return on total assets (LTM)", "ROA (trailing)", "Asset return (LTM)",
            "Return on Total Assets (ROTA)", "Trailing ROA", "Asset efficiency",
        ],
        "contextual_approximations": [
            "ROA (EBIT-based)", "ROA (operating)",
            "RONA (return on net assets)", "ROTA (return on total assets)",
        ],
    },
    "LTM Return on Equity (ROE)": {
        "true_synonyms": [
            "ROE", "Return on equity", "Return on average equity", "LTM ROE",
            "TTM ROE", "ROE %", "Trailing twelve months ROE",
            "Last twelve months ROE", "Rolling twelve months ROE",
            "Return on shareholders' equity (LTM)", "ROE (trailing)",
            "Equity return (LTM)", "Return on Net Worth (RONW)",
            "Return on Common Equity (ROCE)", "Return on book",
        ],
        "contextual_approximations": [
            "ROCE (often used loosely; not identical)",
            "ROTE (return on tangible equity)",
            "ROIC (not identical)", "Return on common equity",
        ],
    },
    "Current Ratio": {
        "true_synonyms": [
            "Current ratio", "Working capital ratio",
            "Current assets / current liabilities", "Current ratio (x)",
            "CA/CL", "Liquidity ratio", "Current liquidity ratio",
            "Short-term solvency ratio", "Liquidity coverage",
        ],
        "contextual_approximations": [
            "Liquidity ratio (generic)", "Short-term liquidity ratio",
        ],
    },
    "Quick Ratio": {
        "true_synonyms": [
            "Quick ratio", "Acid-test ratio", "Acid test",
            "Quick assets / current liabilities",
            "(Cash+ST investments+Receivables)/CL", "QR",
            "Quick liquidity ratio", "The Acid Test",
        ],
        "contextual_approximations": [
            "Liquid ratio", "Immediate liquidity ratio",
        ],
    },
    "Debt-to-Equity": {
        "true_synonyms": [
            "D/E", "Debt to equity", "Total debt / total equity",
            "Total debt-to-equity", "Leverage ratio (D/E)", "Debt/equity ratio",
            "D/E ratio", "Debt-equity ratio", "Leverage ratio", "Gearing ratio",
            "Debt to shareholders' equity", "Total Debt/Equity",
            "Leverage", "Financial Leverage",
        ],
        "contextual_approximations": [
            "Net debt-to-equity", "Gross leverage", "Gearing",
            "Financial leverage ratio",
        ],
    },
    "Total Debt-to-Total Assets": {
        "true_synonyms": [
            "Debt/assets", "Total debt to total assets",
            "Total debt / total assets", "Debt-to-assets",
            "Debt ratio (debt/assets)", "Debt ratio", "Debt to assets ratio",
            "Total leverage ratio", "Debt-asset ratio", "Indebtedness ratio",
            "Debt-to-Assets Ratio", "Asset leverage",
        ],
        "contextual_approximations": [
            "Total liabilities/total assets (often mislabeled debt ratio)",
            "Leverage ratio (assets-based)",
        ],
    },
    "Interest Coverage Ratio": {
        "true_synonyms": [
            "Interest coverage", "Interest coverage ratio", "ICR",
            "Times interest earned", "TIE", "EBIT/interest expense",
            "EBIT interest coverage", "Times interest earned (TIE)",
            "Interest cover", "EBIT coverage ratio",
            "Debt service coverage (interest only)",
            "Fixed charge coverage (interest component)", "EBIT / Interest",
        ],
        "contextual_approximations": [
            "EBITDA/interest expense", "Fixed-charge coverage",
            "Debt service coverage ratio (DSCR)",
        ],
    },
    "Asset Turnover Ratio": {
        "true_synonyms": [
            "Asset turnover", "Total asset turnover", "Sales/average assets",
            "Revenue/average assets", "Asset turns", "TAT",
            "Sales to assets ratio", "Revenue to assets ratio",
            "Asset efficiency ratio", "Capital turnover ratio",
            "Sales-to-Assets Ratio",
        ],
        "contextual_approximations": [
            "Net asset turnover", "Fixed-asset turnover", "Capital turnover",
        ],
    },
    "Price-to-Earnings (P/E)": {
        "true_synonyms": [
            "P/E", "PE ratio", "Price earnings ratio", "Price-to-earnings",
            "P/E multiple", "Earnings multiple", "Multiple of earnings",
            "P/E ratio", "Trailing P/E", "Price-earnings ratio", "PE multiple",
            "Price per earnings", "Earnings yield inverse",
        ],
        "contextual_approximations": [
            "Earnings yield (inverse)", "P/E ex-items vs reported P/E",
            "P/E (NTM) if not specified",
        ],
    },
    "Price-to-Book (P/B)": {
        "true_synonyms": [
            "P/B", "P/BV", "Price-to-book", "Price/book",
            "Price to book value", "PB ratio", "Book multiple", "P/B ratio",
            "Price-book ratio", "Market-to-book ratio", "PB multiple",
            "Book value multiple", "Price-to-Book Value (P/BV)",
            "Market-to-Book (M/B)",
        ],
        "contextual_approximations": [
            "P/TBV (price/tangible book)", "Market-to-book", "Equity multiple",
        ],
    },
    "Dividend Yield": {
        "true_synonyms": [
            "Dividend yield", "Dividend yield %", "Trailing dividend yield",
            "TTM dividend yield", "Indicated dividend yield", "Yield (dividend)",
            "Yield", "Dividend return", "Dividend payout yield",
            "Annual dividend yield", "Stock yield", "Trailing Yield",
            "Income Yield", "Div Yield",
        ],
        "contextual_approximations": [
            "Forward dividend yield",
            "Gross dividend yield vs net (withholding)",
            "Shareholder yield (div+buybacks)",
        ],
    },
    "LTM Earnings Growth Rate": {
        "true_synonyms": [
            "LTM EPS growth", "TTM EPS growth", "Trailing EPS growth",
            "Earnings growth (LTM)", "EPS growth rate (LTM)",
            "YoY EPS growth (TTM basis)", "Trailing twelve months EPS growth",
            "Last twelve months earnings growth", "TTM earnings growth",
            "Rolling twelve months profit growth",
            "Year-over-year earnings growth (LTM)", "EPS CAGR (LTM)",
            "Historical Earnings Growth", "YoY Earnings Growth",
            "Earnings momentum",
        ],
        "contextual_approximations": [
            "Net income growth", "Normalized EPS growth",
            "EPS CAGR (multi-year)",
        ],
    },
    "LTM Revenue Growth Rate": {
        "true_synonyms": [
            "LTM sales growth", "TTM revenue growth", "Trailing revenue growth",
            "Sales growth (LTM)", "Revenue growth rate (LTM)",
            "YoY sales growth (TTM basis)", "Trailing twelve months sales growth",
            "Last twelve months revenue growth",
            "Rolling twelve months top-line growth",
            "Year-over-year sales growth (LTM)", "Revenue CAGR (LTM)",
            "Top-line Growth", "Historical Sales Growth", "Sales momentum",
        ],
        "contextual_approximations": [
            "Organic revenue growth", "Constant-currency revenue growth",
            "Like-for-like sales growth",
        ],
    },
    "Cash Ratio": {
        "true_synonyms": [
            "Cash ratio", "Cash & equivalents / current liabilities",
            "Cash-to-current liabilities",
            "Cash coverage (current liabilities)", "Cash/CL",
            "Cash liquidity ratio", "Absolute liquidity ratio",
            "Cash to current liabilities ratio", "Strict liquidity ratio",
            "Cash Asset Ratio", "Liquidity Ratio (absolute)", "Cash coverage",
        ],
        "contextual_approximations": [
            "Cash + marketable securities ratio (if includes ST investments)",
            "Quick ratio (not identical)",
        ],
    },
    "Operating Margin": {
        "true_synonyms": [
            "Operating margin", "Operating profit margin",
            "Operating income margin",
            "EBIT margin (if EBIT=operating income)", "OP margin",
            "Operating margin %", "EBIT margin",
            "Pre-interest profit margin", "Core profit margin", "Core margins",
        ],
        "contextual_approximations": [
            "EBITDA margin (not identical)",
            "Contribution margin (not identical)",
        ],
    },
    "EBITDA Margin": {
        "true_synonyms": [
            "EBITDA margin", "EBITDA %", "EBITDA margin %", "EBITDA/Revenue",
            "EBITDA profitability margin", "EBITDA profit margin",
            "Adjusted operating margin", "Cash operating margin",
            "Gross Cash Flow Margin", "Cash margin",
        ],
        "contextual_approximations": [
            "Cash operating margin (sometimes)",
            "Adj. EBITDA margin (if adjusted)",
        ],
    },
    "Operating Cash Flow Ratio": {
        "true_synonyms": [
            "Operating cash flow ratio", "OCF ratio",
            "Cash flow from operations / current liabilities", "CFO ratio",
            "Operating cash flow coverage", "OCF to current liabilities",
            "Operating cash liquidity ratio",
            "Cash flow from operations ratio", "Cash Flow Coverage",
            "Cash flow to debt",
        ],
        "contextual_approximations": [
            "Cash flow coverage ratio",
            "Cash interest coverage (not identical)",
        ],
    },
    "EV / Revenue": {
        "true_synonyms": [
            "EV/Revenue", "EV/Sales", "Enterprise value to revenue",
            "TEV/Revenue", "EV-to-sales multiple", "EV Rev",
            "Enterprise value to sales", "EV to total revenue",
            "Business value to revenue", "EV multiple on sales",
            "Enterprise Value-to-Revenue", "Sales multiple (EV)",
        ],
        "contextual_approximations": [
            "EV/Net sales (retail)", "EV/GMV (platforms)",
            "EV/Bookings (SaaS)",
        ],
    },
    "LTM Price-to-Sales (P/S)": {
        "true_synonyms": [
            "P/S", "Price-to-sales", "Price/sales ratio",
            "Market cap to sales", "Equity value to sales", "P/S multiple",
            "Market cap / revenue", "Trailing P/S",
            "Price-sales ratio (LTM)", "P/S multiple (trailing)",
            "Market price to revenue per share (LTM)",
            "Sales multiple (trailing)", "Price-to-Revenue",
            "Market Cap-to-Revenue", "Sales multiple (Mkt Cap)",
        ],
        "contextual_approximations": [
            "EV/Sales (not identical)", "P/Revenue",
        ],
    },
    "Forward Price-to-Earnings (P/Est. E)": {
        "true_synonyms": [
            "Forward P/E", "Next twelve months P/E", "NTM P/E", "N+1 P/E",
            "P/E (forward)", "Price / estimated earnings", "P/Est. EPS",
            "Prospective P/E", "Estimated P/E", "Forecast earnings multiple",
            "Fwd P/E",
        ],
        "contextual_approximations": [
            "FY1 P/E", "Fwd P/E (consensus)", "P/E (next FY)",
        ],
    },
    "Forward Price-to-Book (P/Est. BV)": {
        "true_synonyms": [
            "Forward P/B", "P/Est. book", "Price / estimated book value",
            "Forward P/BV", "P/B (forward)", "Prospective P/B",
            "Estimated P/B", "Next twelve months P/B",
            "Forecast book value multiple", "Est. P/B",
            "Forward Market-to-Book", "Forward Book",
        ],
        "contextual_approximations": [
            "P/TBV forward", "Market-to-book forward",
        ],
    },
    "Forward Price-to-Sales (P/Est. S)": {
        "true_synonyms": [
            "Forward P/S", "P/Est. sales", "Price / estimated revenue",
            "Forward P/Sales", "P/S (forward)", "Prospective P/S",
            "Estimated P/S", "Next twelve months P/S",
            "Forecast sales multiple", "Est. P/S", "Forward sales multiple",
        ],
        "contextual_approximations": [
            "Forward EV/Sales (not identical)",
        ],
    },
    "Forward Dividend Yield": {
        "true_synonyms": [
            "Forward dividend yield", "Next 12M dividend yield",
            "Estimated dividend yield",
            "Indicated dividend yield (if based on declared rate)",
            "Prospective dividend yield", "Prospective yield", "Forward yield",
            "Next year's dividend yield", "Forecast dividend return",
            "Indicated Yield", "Expected Yield", "Next year's yield",
        ],
        "contextual_approximations": [
            "Trailing dividend yield", "Gross vs net yield",
        ],
    },
    "Est. Earnings Growth Rate": {
        "true_synonyms": [
            "Estimated earnings growth rate", "Consensus EPS growth",
            "Forecast EPS growth", "Expected earnings growth",
            "Projected EPS growth", "Est. EPS growth",
            "Estimated EPS growth", "Forward earnings growth",
            "Projected earnings growth rate", "Expected profit growth",
            "Anticipated earnings increase", "Forecasted Growth Rate",
            "The growth outlook",
        ],
        "contextual_approximations": [
            "Estimated net income growth",
            "5Y EPS growth (long-term growth)",
        ],
    },
    "Revenue": {
        "true_synonyms": [
            "Revenue", "Total Revenue", "Sales", "Total Sales",
            "Net Sales", "Top Line", "Turnover", "Total Turnover",
            "Net Revenue", "Gross Revenue", "Revenues",
            "Sales Revenue", "Operating Revenue",
        ],
        "contextual_approximations": [
            "Net Sales (after returns)", "Gross Sales",
            "Fee Income", "Premium Income (insurance)",
        ],
    },
    "Earnings Per Share (EPS)": {
        "true_synonyms": [
            "EPS", "Earnings per share", "Basic EPS", "Diluted EPS",
            "Net income per share", "Earnings per common share",
            "Basic earnings per share", "Diluted earnings per share",
            "EPS (basic)", "EPS (diluted)", "Profit per share",
        ],
        "contextual_approximations": [
            "Adjusted EPS", "Non-GAAP EPS", "Core EPS",
            "Normalized EPS", "Operating EPS",
        ],
    },
    "EBITDA": {
        "true_synonyms": [
            "EBITDA", "Earnings Before Interest Taxes Depreciation and Amortization",
            "Operating EBITDA", "Reported EBITDA",
        ],
        "contextual_approximations": [
            "Adjusted EBITDA", "Cash EBITDA", "OIBDA",
        ],
    },
    "Cash Flow from Operations": {
        "true_synonyms": [
            "CFO", "Operating Cash Flow", "Cash from Operations",
            "Cash Flow from Operations", "Net Cash from Operating Activities",
            "Cash provided by operating activities",
            "Operating cash flows", "OCF",
        ],
        "contextual_approximations": [
            "Funds from Operations (FFO)", "Cash earnings",
        ],
    },
    "Free Cash Flow": {
        "true_synonyms": [
            "FCF", "Free Cash Flow", "Unlevered Free Cash Flow", "UFCF",
            "Levered Free Cash Flow", "LFCF", "Free cash",
        ],
        "contextual_approximations": [
            "Discretionary Cash Flow", "Cash Flow after Capex",
        ],
    },
    "Return on Invested Capital": {
        "true_synonyms": [
            "ROIC", "Return on Invested Capital", "Return on Capital",
            "ROC", "Return on Capital Employed", "ROCE",
            "Return on total capital",
        ],
        "contextual_approximations": [
            "After-tax ROIC", "Pre-tax ROIC",
        ],
    },
    "Market Capitalization": {
        "true_synonyms": [
            "Market Cap", "Market Capitalization", "Mkt Cap",
            "Market Value", "Market Value of Equity",
            "Equity Market Cap", "Total Market Cap",
        ],
        "contextual_approximations": [
            "Enterprise Value (not identical)",
        ],
    },
    "Enterprise Value": {
        "true_synonyms": [
            "EV", "Enterprise Value", "TEV", "Total Enterprise Value",
            "Firm Value", "Business Value",
        ],
        "contextual_approximations": [
            "Market Cap + Net Debt", "Aggregate Value",
        ],
    },
    "Book Value Per Share": {
        "true_synonyms": [
            "BVPS", "Book Value Per Share", "Book value / share",
            "Net Asset Value Per Share", "NAVPS",
            "Tangible Book Value Per Share", "TBVPS",
        ],
        "contextual_approximations": [
            "Adjusted book value per share",
        ],
    },
}


# ── Helper functions ──────────────────────────────────────────


def get_true_synonyms(canonical: str) -> List[str]:
    """Get true (interchangeable) synonyms for a canonical metric name."""
    entry = FINANCIAL_SYNONYMS.get(canonical)
    if entry:
        return entry["true_synonyms"]
    return []


def get_contextual_approximations(canonical: str) -> List[str]:
    """Get contextual approximations (related but not identical) for a metric."""
    entry = FINANCIAL_SYNONYMS.get(canonical)
    if entry:
        return entry["contextual_approximations"]
    return []


def get_all_synonyms(canonical: str) -> List[str]:
    """Get all synonyms (true + contextual) for a canonical metric name."""
    entry = FINANCIAL_SYNONYMS.get(canonical)
    if entry:
        return entry["true_synonyms"] + entry["contextual_approximations"]
    return []


def build_synonym_map(include_approximations: bool = True) -> Dict[str, List[str]]:
    """
    Build a flat synonym map compatible with GroundedEvaluator.

    Returns: { canonical_name: [synonym1, synonym2, ...] }

    This is the same format as GroundTruthParser.parse_data_dictionary() output,
    so it can be merged directly with a user-uploaded dictionary.
    """
    result: Dict[str, List[str]] = {}
    for canonical, entry in FINANCIAL_SYNONYMS.items():
        syns = list(entry["true_synonyms"])
        if include_approximations:
            syns.extend(entry["contextual_approximations"])
        result[canonical] = syns
    return result


def find_canonical(term: str) -> Optional[str]:
    """
    Given any term (synonym or canonical), find the canonical metric name.

    Returns the canonical name if found, None otherwise.
    Case-insensitive matching.
    """
    term_lower = term.strip().lower()

    # Check if it IS a canonical name
    for canonical in FINANCIAL_SYNONYMS:
        if canonical.lower() == term_lower:
            return canonical

    # Check all synonyms
    for canonical, entry in FINANCIAL_SYNONYMS.items():
        for syn in entry["true_synonyms"]:
            if syn.lower() == term_lower:
                return canonical
        for approx in entry["contextual_approximations"]:
            if approx.lower() == term_lower:
                return canonical

    return None


def merge_with_user_dictionary(
    user_map: Dict[str, List[str]],
    include_approximations: bool = True,
) -> Dict[str, List[str]]:
    """
    Merge the built-in financial synonyms with a user-uploaded data dictionary.

    User mappings take precedence: if the same canonical name exists in both,
    the user's synonyms are appended (deduplicated) to the built-in list.
    User-only entries are included as-is.

    Returns: merged synonym map.
    """
    builtin = build_synonym_map(include_approximations=include_approximations)

    merged: Dict[str, List[str]] = dict(builtin)

    for canonical, user_syns in user_map.items():
        if canonical in merged:
            # Deduplicate: add user synonyms not already in the built-in list
            existing = {s.lower() for s in merged[canonical]}
            for syn in user_syns:
                if syn.lower() not in existing:
                    merged[canonical].append(syn)
                    existing.add(syn.lower())
        else:
            merged[canonical] = list(user_syns)

    return merged
