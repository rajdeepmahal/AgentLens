"""
Widget renderer for presentation tool JSON arguments.

Converts tool call arguments from presentation tools (present_data_table,
PresentChart, PresentKPIs) into styled, standalone HTML fragments using
inline styles that match the Material Design 3 theme of the HTML viewer.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path as _Path
from typing import Any, Dict, List, Optional

_logger = logging.getLogger(__name__)

# Chart.js inline cache — loaded once, reused for all chart renders.
_CHARTJS_CACHE: Optional[str] = None


def _get_chartjs_inline() -> str:
    """Return Chart.js source wrapped in a <script> tag.

    Loads from the bundled ``chart.min.js`` file next to this module.
    Cached after first load.  Raises FileNotFoundError if the file
    is missing — no silent CDN fallback.
    """
    global _CHARTJS_CACHE
    if _CHARTJS_CACHE is not None:
        return _CHARTJS_CACHE

    chartjs_path = _Path(__file__).parent / "chart.min.js"
    if not chartjs_path.exists():
        raise FileNotFoundError(
            f"Bundled Chart.js not found at {chartjs_path}. "
            "Run: curl -sL https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js "
            f"-o {chartjs_path}"
        )
    _CHARTJS_CACHE = f"<script>{chartjs_path.read_text()}</script>"
    _logger.info(f"Chart.js loaded from {chartjs_path} ({len(_CHARTJS_CACHE)} chars)")
    return _CHARTJS_CACHE


# ---------------------------------------------------------------------------
# Tool-name → widget-type mapping
# ---------------------------------------------------------------------------

_TOOL_WIDGET_MAP: Dict[str, str] = {
    "present_data_table": "data_table",
    "PresentDataTable": "data_table",
    "present_chart": "chart",
    "PresentChart": "chart",
    "present_kpis": "kpis",
    "PresentKPIs": "kpis",
    "present_kpi": "kpis",
    "PresentKPI": "kpis",
    "present_commentary": "commentary",
    "PresentCommentary": "commentary",
    "present_calendar": "calendar",
    "PresentCalendar": "calendar",
}


def detect_widget_tool(tool_name: str) -> Optional[str]:
    """Map a tool function name to its widget type.

    Returns one of ``'data_table'``, ``'chart'``, ``'kpis'``, or ``None``
    when the tool is not a recognised presentation tool.
    """
    return _TOOL_WIDGET_MAP.get(tool_name)


# ---------------------------------------------------------------------------
# Shared inline-style constants (Material Design 3 palette)
# ---------------------------------------------------------------------------

_MD3_PRIMARY = "#6750A4"
_MD3_ON_SURFACE = "#1C1B1F"
_MD3_SURFACE_LIGHT = "#FFFBFE"
_MD3_SURFACE_DARK = "#1C1B1F"
_MD3_OUTLINE = "#79747E"
_MD3_OUTLINE_VARIANT = "#CAC4D0"
_MD3_SUCCESS = "#386A20"

_FONT_FAMILY = (
    "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, "
    "'Helvetica Neue', Arial, sans-serif"
)

# CSS variables are already defined in the HTML viewer for light/dark mode.
# We use them where possible; for standalone rendering we fall back to
# concrete hex values via ``var(--..., <fallback>)``.

_WIDGET_WRAPPER_STYLE = (
    "margin:8px 0;border-radius:12px;overflow:hidden;"
    "border:1px solid var(--md-sys-color-outline-variant, {outline_variant});"
    "font-family:{font};"
    "background:var(--md-sys-color-surface, {surface_light});"
    "color:var(--md-sys-color-on-surface, {on_surface});"
).format(
    outline_variant=_MD3_OUTLINE_VARIANT,
    font=_FONT_FAMILY,
    surface_light=_MD3_SURFACE_LIGHT,
    on_surface=_MD3_ON_SURFACE,
)


def _escape(text: str) -> str:
    """Minimal HTML escaping."""
    if not text:
        return ""
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


# ---------------------------------------------------------------------------
# Data-table renderer
# ---------------------------------------------------------------------------

def render_data_table(arguments_json: str) -> str:
    """Render ``present_data_table`` arguments as a styled HTML table.

    Expected JSON schema::

        {
            "title": "...",
            "columns": [{"id": "col1", "label": "Col 1", "align": "left"}, ...],
            "rows": [{"id": "1", "col1": "val", ...}, ...]
        }

    Returns a self-contained HTML ``<div>`` fragment.
    """
    try:
        data = json.loads(arguments_json) if isinstance(arguments_json, str) else arguments_json
    except (json.JSONDecodeError, TypeError):
        return _render_error("data_table", "Invalid JSON for data table")

    if not isinstance(data, dict):
        return _render_error("data_table", "Expected a JSON object for data table")

    title = _escape(str(data.get("title", "Data Table")))
    columns: List[Dict[str, Any]] = data.get("columns", [])
    rows: List[Dict[str, Any]] = data.get("rows", [])

    # Title bar
    html_parts = [
        f'<div style="{_WIDGET_WRAPPER_STYLE}">',
        (
            f'<h3 style="margin:0;padding:12px 16px;font-size:0.95rem;font-weight:600;'
            f'background:var(--md-sys-color-primary, {_MD3_PRIMARY});'
            f'color:#fff;">'
            f'{title}</h3>'
        ),
    ]

    if not columns:
        html_parts.append(
            '<p style="padding:16px;margin:0;opacity:0.7;">No columns defined.</p>'
        )
        html_parts.append("</div>")
        return "".join(html_parts)

    # Table
    html_parts.append(
        '<div style="overflow-x:auto;">'
        '<table style="width:100%;border-collapse:collapse;font-size:0.85rem;">'
    )

    # Header
    html_parts.append("<thead><tr>")
    for col in columns:
        align = col.get("align", "left")
        label = _escape(str(col.get("label", col.get("id", ""))))
        html_parts.append(
            f'<th style="text-align:{align};padding:10px 14px;font-weight:600;'
            f'border-bottom:2px solid var(--md-sys-color-outline-variant, {_MD3_OUTLINE_VARIANT});'
            f'white-space:nowrap;">'
            f'{label}</th>'
        )
    html_parts.append("</tr></thead>")

    # Body
    html_parts.append("<tbody>")
    for row in rows:
        html_parts.append("<tr>")
        for col in columns:
            col_id = col.get("id", "")
            align = col.get("align", "left")
            value = _escape(str(row.get(col_id, "")))
            html_parts.append(
                f'<td style="text-align:{align};padding:8px 14px;'
                f'border-bottom:1px solid var(--md-sys-color-outline-variant, {_MD3_OUTLINE_VARIANT});">'
                f'{value}</td>'
            )
        html_parts.append("</tr>")
    html_parts.append("</tbody></table></div></div>")

    return "".join(html_parts)


# ---------------------------------------------------------------------------
# Chart renderer
# ---------------------------------------------------------------------------

def render_chart(arguments_json: str) -> str:
    """Render ``PresentChart`` arguments as a Chart.js chart.

    The arguments are expected to contain a Chart.js-compatible config
    object (or at minimum ``type``, ``data``, and optional ``options``).

    Returns HTML with a ``<canvas>`` element and an inline ``<script>``
    that initialises Chart.js from CDN.
    """
    try:
        data = json.loads(arguments_json) if isinstance(arguments_json, str) else arguments_json
    except (json.JSONDecodeError, TypeError):
        return _render_error("chart", "Invalid JSON for chart")

    if not isinstance(data, dict):
        return _render_error("chart", "Expected a JSON object for chart")

    title = _escape(str(data.get("title", data.get("options", {}).get("plugins", {}).get("title", {}).get("text", "Chart"))))

    # Build Chart.js config — support both top-level config and nested
    chart_config: Dict[str, Any] = {}
    if "type" in data and "data" in data:
        # Already a Chart.js config
        chart_config = {
            "type": data["type"],
            "data": data["data"],
            "options": data.get("options", {}),
        }
    elif "config" in data and isinstance(data["config"], dict):
        chart_config = data["config"]
    elif "chartConfig" in data and isinstance(data["chartConfig"], dict):
        chart_config = data["chartConfig"]
    else:
        # Wrap best-effort
        chart_config = data

    config_json = json.dumps(chart_config, ensure_ascii=False)
    # Also keep the raw data for Highcharts→Chart.js conversion
    raw_data_json = json.dumps(data, ensure_ascii=False)

    # Unique id per chart to avoid collisions
    import hashlib
    canvas_id = "chart_" + hashlib.md5(arguments_json.encode() if isinstance(arguments_json, str) else json.dumps(arguments_json).encode()).hexdigest()[:10]

    # Highcharts→Chart.js conversion function (same as in html_viewer.py)
    _CONVERT_FN = """
function _convertHCtoChartJS(d){
  var hcType=(d.chart&&d.chart.type)||'line';
  var series=d.series||[];var cats=(d.xAxis&&d.xAxis.categories)||[];
  var yAxes=Array.isArray(d.yAxis)?d.yAxis:d.yAxis?[d.yAxis]:[];
  var colors=['rgba(99,102,241,0.8)','rgba(234,88,12,0.8)','rgba(16,185,129,0.8)',
    'rgba(239,68,68,0.8)','rgba(168,85,247,0.8)','rgba(14,165,233,0.8)'];
  var bColors=colors.map(function(c){return c.replace('0.8)','1)');});
  if(hcType==='pie'){var s=series[0]||{data:[]};var lb=s.data.map(function(x){return x.name;});
    var vl=s.data.map(function(x){return x.y;});
    return{type:'pie',data:{labels:lb,datasets:[{label:s.name||'',data:vl,
      backgroundColor:lb.map(function(_,i){return colors[i%colors.length];}),borderWidth:1}]},
      options:{responsive:true,plugins:{legend:{position:'bottom'}}}};
  }
  var isDual=yAxes.length>1;
  var uTypes={};series.forEach(function(s){var t=s.type||hcType;if(t==='column')t='bar';uTypes[t]=1;});
  var typeKeys=Object.keys(uTypes);var baseType=typeKeys.length===1?typeKeys[0]:'bar';
  if(hcType==='column')baseType='bar';
  var datasets=series.map(function(s,i){var dsType=s.type||hcType;if(dsType==='column')dsType='bar';
    var ds={label:s.name||'Series '+(i+1),
      data:(s.data||[]).map(function(x){return typeof x==='object'&&x!==null?(x.y||x.value||x):x;}),
      backgroundColor:s.color||colors[i%colors.length],borderColor:s.color||bColors[i%bColors.length],
      borderWidth:dsType==='line'?2:1};
    if(typeKeys.length>1)ds.type=dsType;
    if(dsType==='line'){ds.fill=false;ds.tension=0.3;ds.pointRadius=3;}
    if(isDual&&s.yAxis!==undefined)ds.yAxisID=s.yAxis===0?'y':'y1';
    return ds;});
  var scales={};
  if(isDual){scales.y={type:'linear',position:'left',
    title:{display:!!(yAxes[0]&&yAxes[0].title&&yAxes[0].title.text),text:(yAxes[0]&&yAxes[0].title&&yAxes[0].title.text)||''},
    grid:{drawOnChartArea:true}};
    scales.y1={type:'linear',position:'right',
    title:{display:!!(yAxes[1]&&yAxes[1].title&&yAxes[1].title.text),text:(yAxes[1]&&yAxes[1].title&&yAxes[1].title.text)||''},
    grid:{drawOnChartArea:false}};}
  var opts={responsive:true,plugins:{legend:{position:'bottom'}}};
  if(Object.keys(scales).length>0)opts.scales=scales;
  if(hcType==='bar')opts.indexAxis='y';
  return{type:baseType,data:{labels:cats,datasets:datasets},options:opts};
}
"""

    html = (
        f'<div style="{_WIDGET_WRAPPER_STYLE}">'
        f'<h3 style="margin:0;padding:12px 16px;font-size:0.95rem;font-weight:600;'
        f'background:var(--md-sys-color-primary, {_MD3_PRIMARY});color:#fff;">'
        f'{title}</h3>'
        f'<div style="padding:16px;">'
        f'<canvas id="{canvas_id}" style="max-height:400px;width:100%;"></canvas>'
        f'</div></div>'
        f'<script>'
        f'{_CONVERT_FN}'
        f'(function(){{'
        f'function initChart(){{'
        f'  if(typeof Chart==="undefined"){{setTimeout(initChart,200);return;}}'
        f'  var ctx=document.getElementById("{canvas_id}");'
        f'  if(!ctx)return;'
        f'  var rawData={raw_data_json};'
        f'  var cfg={config_json};'
        f'  if(rawData.series&&(rawData.xAxis||rawData.chart)){{cfg=_convertHCtoChartJS(rawData);}}'
        f'  new Chart(ctx,cfg);'
        f'}}'
        f'if(typeof Chart!=="undefined"){{initChart();}}'
        f'else if(!document.querySelector("script[src*=\\"chart.js\\"]")){{'
        f'  var s=document.createElement("script");'
        f'  s.src="https://cdn.jsdelivr.net/npm/chart.js";'
        f'  s.onload=initChart;'
        f'  document.head.appendChild(s);'
        f'}}else{{setTimeout(initChart,200);}}'
        f'}})();'
        f'</script>'
    )
    return html


# ---------------------------------------------------------------------------
# KPI renderer
# ---------------------------------------------------------------------------

def render_kpis(arguments_json: str) -> str:
    """Render ``PresentKPIs`` arguments as styled KPI cards.

    Expected JSON schema::

        {
            "title": "...",
            "kpis": [
                {"label": "Revenue", "value": "$1.2B", "change": "+5%"},
                ...
            ]
        }

    Also accepts a flat list of KPI objects at the top level.
    """
    try:
        data = json.loads(arguments_json) if isinstance(arguments_json, str) else arguments_json
    except (json.JSONDecodeError, TypeError):
        return _render_error("kpis", "Invalid JSON for KPIs")

    # Accept either {"kpis": [...]} or a top-level list
    if isinstance(data, list):
        kpis = data
        title = "KPIs"
    elif isinstance(data, dict):
        kpis = data.get("kpis", data.get("metrics", data.get("items", [])))
        title = str(data.get("title", "KPIs"))
        # If there are no nested kpis, treat top-level keys as a single KPI
        if not kpis and any(k in data for k in ("label", "name", "metric")):
            kpis = [data]
    else:
        return _render_error("kpis", "Expected a JSON object or array for KPIs")

    escaped_title = _escape(title)

    html_parts = [
        f'<div style="{_WIDGET_WRAPPER_STYLE}">',
        (
            f'<h3 style="margin:0;padding:12px 16px;font-size:0.95rem;font-weight:600;'
            f'background:var(--md-sys-color-primary, {_MD3_PRIMARY});color:#fff;">'
            f'{escaped_title}</h3>'
        ),
    ]

    if not kpis:
        html_parts.append(
            '<p style="padding:16px;margin:0;opacity:0.7;">No KPIs defined.</p>'
        )
        html_parts.append("</div>")
        return "".join(html_parts)

    html_parts.append(
        '<div style="display:flex;flex-wrap:wrap;gap:12px;padding:16px;">'
    )

    for kpi in kpis:
        if not isinstance(kpi, dict):
            continue
        label = _escape(str(kpi.get("label", kpi.get("name", kpi.get("metric", "—")))))
        value = _escape(str(kpi.get("value", "—")))
        change = kpi.get("change", kpi.get("delta", ""))
        change_str = _escape(str(change)) if change else ""

        # Determine change colour
        change_color = _MD3_ON_SURFACE
        if change_str:
            if change_str.startswith("+") or change_str.startswith("▲"):
                change_color = _MD3_SUCCESS
            elif change_str.startswith("-") or change_str.startswith("▼"):
                change_color = "#B3261E"  # MD3 error

        card_style = (
            "flex:1;min-width:140px;max-width:240px;"
            "padding:14px 16px;"
            f"border-radius:12px;"
            f"border:1px solid var(--md-sys-color-outline-variant, {_MD3_OUTLINE_VARIANT});"
            f"background:var(--md-sys-color-surface-variant, #E7E0EC);"
        )

        html_parts.append(f'<div style="{card_style}">')
        html_parts.append(
            f'<div style="font-size:0.75rem;font-weight:600;text-transform:uppercase;'
            f'letter-spacing:0.05em;opacity:0.7;margin-bottom:6px;">{label}</div>'
        )
        html_parts.append(
            f'<div style="font-size:1.5rem;font-weight:700;line-height:1.2;">{value}</div>'
        )
        if change_str:
            html_parts.append(
                f'<div style="font-size:0.8rem;margin-top:4px;color:{change_color};'
                f'font-weight:500;">{change_str}</div>'
            )
        html_parts.append("</div>")

    html_parts.append("</div></div>")
    return "".join(html_parts)


# ---------------------------------------------------------------------------
# Commentary renderer
# ---------------------------------------------------------------------------

def render_commentary(arguments_json: str) -> str:
    """Render ``PresentCommentary`` arguments as a styled text block."""
    try:
        args = json.loads(arguments_json) if isinstance(arguments_json, str) else arguments_json
    except Exception:
        args = {}

    title = _escape(args.get("title", args.get("question", "Commentary")))
    text = _escape(args.get("commentary", args.get("text", args.get("content", ""))))

    return (
        f'<div style="{_WIDGET_WRAPPER_STYLE}">'
        f'<h3 style="margin:0;padding:12px 16px;font-size:0.95rem;font-weight:600;'
        f'background:var(--md-sys-color-primary, {_MD3_PRIMARY});color:#fff;">'
        f'{title}</h3>'
        f'<div style="padding:16px;font-size:0.9rem;line-height:1.6;'
        f'white-space:pre-wrap;">{text}</div></div>'
    )


# ---------------------------------------------------------------------------
# Calendar renderer
# ---------------------------------------------------------------------------

def render_calendar(arguments_json: str) -> str:
    """Render ``PresentCalendar`` arguments as a styled event list."""
    try:
        args = json.loads(arguments_json) if isinstance(arguments_json, str) else arguments_json
    except Exception:
        args = {}

    title = _escape(args.get("title", "Calendar"))
    events = args.get("events", [])

    html_parts = [
        f'<div style="{_WIDGET_WRAPPER_STYLE}">',
        f'<h3 style="margin:0;padding:12px 16px;font-size:0.95rem;font-weight:600;'
        f'background:var(--md-sys-color-primary, {_MD3_PRIMARY});color:#fff;">'
        f'{title}</h3>',
        '<div style="padding:16px;">',
    ]
    for event in events:
        if not isinstance(event, dict):
            continue
        ev_title = _escape(event.get("title", event.get("name", "")))
        ev_date = _escape(event.get("date", event.get("start", "")))
        ev_desc = _escape(event.get("description", ""))
        html_parts.append(
            f'<div style="padding:8px 0;border-bottom:1px solid '
            f'var(--md-sys-color-outline-variant, {_MD3_OUTLINE_VARIANT});">'
            f'<div style="font-weight:600;font-size:0.9rem;">{ev_title}</div>'
            f'<div style="font-size:0.8rem;color:{_MD3_OUTLINE};">{ev_date}</div>'
        )
        if ev_desc:
            html_parts.append(
                f'<div style="font-size:0.85rem;margin-top:4px;">{ev_desc}</div>'
            )
        html_parts.append('</div>')

    if not events:
        html_parts.append(
            f'<div style="font-size:0.85rem;color:{_MD3_OUTLINE};">No events</div>'
        )

    html_parts.append("</div></div>")
    return "".join(html_parts)


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------

def render_widget(tool_name: str, arguments_json: str) -> Optional[str]:
    """Detect widget type from *tool_name* and render the appropriate widget.

    Returns the rendered HTML string, or ``None`` if *tool_name* is not a
    recognised presentation tool.
    """
    widget_type = detect_widget_tool(tool_name)
    if widget_type is None:
        return None

    renderers = {
        "data_table": render_data_table,
        "chart": render_chart,
        "kpis": render_kpis,
        "commentary": render_commentary,
        "calendar": render_calendar,
    }
    renderer = renderers.get(widget_type)
    if renderer is None:
        return None

    return renderer(arguments_json)


# ---------------------------------------------------------------------------
# Error placeholder
# ---------------------------------------------------------------------------

def render_standalone_page(tool_name: str, arguments_json: str) -> Optional[str]:
    """Render a presentation tool call as a full standalone HTML page.

    Calls :func:`render_widget` and wraps the resulting fragment in a
    complete HTML document with inline styles suitable for headless
    screenshot capture.

    For chart widgets, Chart.js is bundled inline from a local copy
    (``chart.min.js``) so the headless browser never needs CDN access.
    Returns ``None`` if *tool_name* is not a recognised presentation tool.
    """
    fragment = render_widget(tool_name, arguments_json)
    if fragment is None:
        return None

    # For charts, inject Chart.js inline so headless Playwright
    # never depends on CDN connectivity.  No fallback — if the
    # bundled file is missing, chart rendering fails explicitly.
    chartjs_script = ""
    widget_type = detect_widget_tool(tool_name)
    if widget_type == "chart":
        chartjs_script = _get_chartjs_inline()

    html = (
        "<!DOCTYPE html>"
        "<html lang='en'>"
        "<head>"
        "<meta charset='UTF-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1.0'>"
        f"{chartjs_script}"
        "<style>"
        "* { margin: 0; padding: 0; box-sizing: border-box; }"
        f"body {{ font-family: {_FONT_FAMILY}; background: {_MD3_SURFACE_LIGHT}; "
        f"color: {_MD3_ON_SURFACE}; padding: 24px; }}"
        "</style>"
        "</head>"
        "<body>"
        f"{fragment}"
        "</body>"
        "</html>"
    )
    return html


def _render_error(widget_type: str, message: str) -> str:
    """Return a small error placeholder HTML block."""
    escaped = _escape(message)
    return (
        f'<div style="{_WIDGET_WRAPPER_STYLE}padding:16px;'
        f'color:#B3261E;font-size:0.85rem;">'
        f'<strong>[{_escape(widget_type)} widget]</strong> {escaped}</div>'
    )
