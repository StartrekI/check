# app.py
"""
Streamlit app — Python Log Error Explorer using matplotlib for charts (no Altair).
Includes AgGrid interactive table with allow_unsafe_jscode=True for JsCode traceback rendering.

Run:
    pip install -r requirements.txt
    pip install st-aggrid   # optional, for richer table
    streamlit run app.py
"""

import re
import math
import textwrap
from datetime import datetime
from collections import Counter

import pandas as pd
import streamlit as st
from dateutil import parser as dateparser

# Matplotlib for charts
import matplotlib.pyplot as plt

# Try to import st_aggrid (optional). Set flag accordingly.
USE_AGGRID = False
try:
    from st_aggrid import AgGrid, GridOptionsBuilder, JsCode
    USE_AGGRID = True
except Exception:
    USE_AGGRID = False

# ---------------------------
# Regexes & helpers
# ---------------------------
LOG_LINE_RE = re.compile(
    r'^(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3})\s*-\s*(?P<module>[^-]+?)\s*-\s*(?P<level>[A-Z]+)\s*-\s*(?P<message>.*)$'
)
EXC_LINE_RE = re.compile(
    r'^\s*(?P<exc>[A-Za-z_][\w\.]*?(?:Error|Exception|Warning|Exit|Interrupt)?)\s*:\s*(?P<msg>.*)$'
)
SINGLELINE_EXC_RE = re.compile(
    r'(?P<exc>[A-Za-z_][\w\.]*?(?:Error|Exception|Warning|Exit|Interrupt)?)\s*[:\-]\s*(?P<msg>.+)$'
)

CATEGORY_MAP = {
    'SyntaxError': 'Type 1 Syntax',
    'IndentationError': 'Type 1 Syntax',
    'TabError': 'Type 1 Syntax',
    'TypeError': 'Type 2 Runtime',
    'ValueError': 'Type 2 Runtime',
    'NameError': 'Type 2 Runtime',
    'ImportError': 'Type 3 Import',
    'ModuleNotFoundError': 'Type 3 Import',
    'FileNotFoundError': 'Type 4 IO/OS',
    'PermissionError': 'Type 4 IO/OS',
    'OSError': 'Type 4 IO/OS',
    'ConnectionError': 'Type 5 Network',
    'TimeoutError': 'Type 5 Network',
    'DatabaseError': 'Type 9 Database',
    'IntegrityError': 'Type 9 Database',
    'json.JSONDecodeError': 'Type 10 Serialization',
    'UnicodeDecodeError': 'Type 12 Unicode',
}

def categorize(exc_name: str) -> str:
    if not exc_name:
        return "Unknown"
    if exc_name in CATEGORY_MAP:
        return CATEGORY_MAP[exc_name]
    if exc_name.endswith('Error'):
        return 'Type 2 Runtime/Error (Other)'
    if exc_name.endswith('Exception'):
        return 'Type 2 Runtime/Exception (Other)'
    return 'Custom/Other'

def parse_timestamp(ts_str):
    try:
        return dateparser.parse(ts_str.replace(',', '.'))
    except Exception:
        return None

def tb_block(file, line, func, exc_type, exc_msg):
    return textwrap.dedent(f"""\
        Traceback (most recent call last):
          File "{file}", line {line}, in {func}
            # simulated code line
        {exc_type}: {exc_msg}
    """)

def extract_errors_from_log_text(log_text: str):
    lines = log_text.splitlines()
    entries = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i].rstrip('\n')
        m = LOG_LINE_RE.match(line)
        if m:
            ts_str = m.group('ts')
            ts = parse_timestamp(ts_str)
            module = m.group('module').strip()
            level = m.group('level').strip()
            message = m.group('message').strip()

            exc_name = None
            exc_msg = None
            single_m = SINGLELINE_EXC_RE.search(message)
            if single_m:
                exc_name = single_m.group('exc')
                exc_msg = single_m.group('msg').strip()

            raw_tb = ""
            if (i + 1) < n and lines[i+1].lstrip().startswith('Traceback (most recent call last):'):
                tb_lines = []
                j = i + 1
                while j < n:
                    tb_lines.append(lines[j])
                    ex_m = EXC_LINE_RE.match(lines[j].strip())
                    if ex_m:
                        exc_name = ex_m.group('exc')
                        exc_msg = ex_m.group('msg').strip()
                        j += 1
                        break
                    j += 1
                raw_tb = "\n".join(tb_lines)
                i = j - 1

            if not exc_name:
                ex_m2 = EXC_LINE_RE.search(message)
                if ex_m2:
                    exc_name = ex_m2.group('exc')
                    exc_msg = ex_m2.group('msg').strip()

            entries.append({
                "timestamp": ts,
                "timestamp_raw": ts_str if ts else None,
                "module": module,
                "level": level,
                "message": message,
                "exception": exc_name,
                "exc_message": exc_msg or "",
                "category": categorize(exc_name),
                "raw_traceback": raw_tb
            })
        else:
            # tracebacks or stray lines
            if line.lstrip().startswith("Traceback (most recent call last):"):
                tb_lines = [line]
                j = i + 1
                exc_name = None
                exc_msg = None
                while j < n:
                    tb_lines.append(lines[j])
                    ex_m = EXC_LINE_RE.match(lines[j].strip())
                    if ex_m:
                        exc_name = ex_m.group('exc')
                        exc_msg = ex_m.group('msg').strip()
                        break
                    j += 1
                entries.append({
                    "timestamp": None,
                    "timestamp_raw": None,
                    "module": None,
                    "level": "ERROR",
                    "message": "(traceback-only entry)",
                    "exception": exc_name,
                    "exc_message": exc_msg or "",
                    "category": categorize(exc_name),
                    "raw_traceback": "\n".join(tb_lines)
                })
                i = j
        i += 1

    df = pd.DataFrame(entries)
    if df.empty:
        return df
    df["date"] = df["timestamp"].dt.date
    df["time"] = df["timestamp"].dt.time
    return df

# ---------------------------
# UI & styling
# ---------------------------
st.set_page_config(page_title="Log Error Explorer", layout="wide", initial_sidebar_state="expanded")

st.markdown(
    """
    <style>
    /* card-like buttons */
    .card-btn {
      background: linear-gradient(180deg, #ffffff 0%, #f7fbff 100%);
      border: 1px solid #d7e6ff;
      padding: 12px;
      border-radius: 8px;
      text-align: center;
      font-weight: 600;
      min-height: 72px;
      white-space: pre-wrap;
    }
    .card-btn:hover {
      box-shadow: 0 4px 12px rgba(8,83,155,0.08);
      transform: translateY(-2px);
    }
    .card-small {
      font-size: 13px;
      color: #1f2937;
    }
    .selected {
      background: linear-gradient(180deg, #e6f2ff 0%, #d9eefc 100%) !important;
      border: 2px solid #2b6cb0 !important;
    }
    .searchbox { margin-bottom: 12px; }
    </style>
    """, unsafe_allow_html=True)

st.title("Log Error Explorer")
st.write("Upload a Python `.log` or `.txt` file — the app auto-detects exception types, lets you search, filter, and inspect tracebacks.")

# Sidebar: upload + controls
with st.sidebar:
    st.header("Upload & Controls")
    uploaded = st.file_uploader("Upload log file (.log/.txt)", type=['log', 'txt', 'text'])
    st.markdown("---")
    st.markdown("**Display options**")
    show_traceback_default = st.checkbox("Show tracebacks by default (table)", value=False)
    use_aggrid = st.checkbox("Use ag-grid table (if available)", value=True if USE_AGGRID else False)
    st.markdown("---")
    st.caption("Tip: For large logs, prefer selecting a small time range or using search to narrow results.")

if not uploaded:
    st.info("Upload a log file from the sidebar to start.")
    st.stop()

raw_text = uploaded.getvalue().decode('utf-8', errors='replace')

with st.spinner("Parsing log file..."):
    df = extract_errors_from_log_text(raw_text)

if df.empty:
    st.warning("No exceptions detected. The app expects log lines like `YYYY-MM-DD HH:MM:SS,mmm - module - LEVEL - message` and Python tracebacks.")
    st.code(raw_text[:800] + ("\n..." if len(raw_text) > 800 else ""))
    st.stop()

# Precompute counts & categories
exception_counts = df['exception'].fillna("NoException").value_counts()
category_counts = df['category'].fillna("Unknown").value_counts()

# Top header with quick stats
c1, c2, c3, c4 = st.columns([2,2,2,2])
c1.metric("Total lines", len(raw_text.splitlines()))
c2.metric("Exception occurrences", len(df))
c3.metric("Distinct exceptions", len(exception_counts))
c4.metric("Distinct categories", len(category_counts))

st.markdown("---")

# Search bar + clear filters
search_col, clear_col = st.columns([7,1])
with search_col:
    search_input = st.text_input("Search exceptions or messages (type part of name/message)", placeholder="e.g. ValueError, ModuleNotFoundError, 'No module named' ...")
with clear_col:
    if st.button("Clear filters"):
        if 'sel_exc' in st.session_state: st.session_state.pop('sel_exc')
        if 'sel_cat' in st.session_state: st.session_state.pop('sel_cat')
        st.experimental_rerun()

# category cards
st.subheader("Categories")
cat_cols = st.columns(min(6, max(1, len(category_counts))))
for idx, (cat, cnt) in enumerate(category_counts.items()):
    col = cat_cols[idx % len(cat_cols)]
    key = f"cat_card_{idx}"
    label = f"{cat}\n\n{cnt}"
    if col.button(label, key=key):
        if st.session_state.get('sel_cat') == cat:
            st.session_state['sel_cat'] = None
        else:
            st.session_state['sel_cat'] = cat
        st.session_state.pop('sel_exc', None)

# exception cards (grid)
st.subheader("Exceptions (click a card to filter)")
top_n = st.number_input("Top N exceptions to show as cards", min_value=12, max_value=200, value=40, step=4)
exceptions_list = list(exception_counts.index)
top_excs = exceptions_list[:top_n]
more_excs = exceptions_list[top_n:]

def render_cards(items, counts, cols_per_row=4, prefix="exc"):
    rows = math.ceil(len(items)/cols_per_row)
    idx = 0
    for r in range(rows):
        cols = st.columns(cols_per_row)
        for ci in range(cols_per_row):
            if idx >= len(items):
                break
            name = items[idx]
            cnt = int(counts[name])
            col = cols[ci]
            key = f"{prefix}_{idx}"
            btn_label = f"{name}\n\n{cnt}"
            if col.button(btn_label, key=key):
                if st.session_state.get('sel_exc') == name:
                    st.session_state['sel_exc'] = None
                else:
                    st.session_state['sel_exc'] = name
                st.session_state.pop('sel_cat', None)
            idx += 1

render_cards(top_excs, exception_counts, cols_per_row=4, prefix="topcards")
if more_excs:
    with st.expander("Show more exceptions"):
        render_cards(more_excs, exception_counts, cols_per_row=4, prefix="morecards")

# show current filters
sel_exc = st.session_state.get('sel_exc', None)
sel_cat = st.session_state.get('sel_cat', None)
filters = []
if sel_cat:
    filters.append(f"Category: {sel_cat}")
if sel_exc:
    filters.append(f"Exception: {sel_exc}")
if search_input:
    filters.append(f"Search: \"{search_input}\"")
if filters:
    st.markdown("**Active filters:** " + "  •  ".join(filters))
else:
    st.markdown("**No filters active — showing all occurrences**")

# Build filtered DataFrame
filtered = df.copy()
if sel_cat:
    filtered = filtered[filtered['category'] == sel_cat]
if sel_exc:
    filtered = filtered[filtered['exception'] == sel_exc]
if search_input:
    q = search_input.strip().lower()
    filtered = filtered[
        filtered['exception'].fillna("").str.lower().str.contains(q) |
        filtered['exc_message'].fillna("").str.lower().str.contains(q) |
        filtered['message'].fillna("").str.lower().str.contains(q)
    ]

# Sorting controls
sort_col, display_col = st.columns([2,6])
with sort_col:
    sort_by = st.selectbox("Sort by", ["Timestamp (newest)", "Timestamp (oldest)", "Frequency"], index=0)
    show_tb = st.checkbox("Show traceback panel for row", value=show_traceback_default)

# apply sorting
if sort_by.startswith("Timestamp"):
    asc = sort_by.endswith("oldest")
    filtered = filtered.sort_values("timestamp", ascending=asc, na_position='last')
else:
    counts = filtered['exception'].fillna("NoException").value_counts()
    filtered = filtered.assign(_cnt = filtered['exception'].map(counts))
    filtered = filtered.sort_values('_cnt', ascending=False).drop(columns=['_cnt'])

# --- timeline (matplotlib only) ---
st.subheader("Exception timeline")
timeline_df = filtered.dropna(subset=['timestamp']).copy()

if timeline_df.empty:
    st.info("No timestamped entries available to build a timeline.")
else:
    min_ts = timeline_df['timestamp'].min()
    max_ts = timeline_df['timestamp'].max()
    span_seconds = (max_ts - min_ts).total_seconds() if max_ts and min_ts else 0
    if span_seconds <= 3600*6:
        timeline_df['bucket'] = timeline_df['timestamp'].dt.floor('T')  # minute
    elif span_seconds <= 3600*24*10:
        timeline_df['bucket'] = timeline_df['timestamp'].dt.floor('H')  # hour
    else:
        timeline_df['bucket'] = timeline_df['timestamp'].dt.floor('D')  # day

    agg = timeline_df.groupby(['bucket', 'exception']).size().reset_index(name='count')
    pivot = agg.pivot(index='bucket', columns='exception', values='count').fillna(0)

    # matplotlib plotting
    MAX_SERIES = 8
    if pivot.shape[1] > MAX_SERIES:
        total_counts = pivot.sum().sort_values(ascending=False)
        top_cols = total_counts.index[:MAX_SERIES].tolist()
        pivot_plot = pivot[top_cols]
    else:
        pivot_plot = pivot

    fig, ax = plt.subplots(figsize=(10, 4))
    for colname in pivot_plot.columns:
        ax.plot(pivot_plot.index, pivot_plot[colname], marker='o', label=str(colname))
    ax.set_xlabel("Time")
    ax.set_ylabel("Count")
    ax.set_title("Exception timeline")
    ax.legend(loc='upper right', fontsize='small')
    ax.grid(True)
    fig.autofmt_xdate()
    st.pyplot(fig)

# Show table of occurrences (AgGrid if available)
st.subheader("Occurrences")
display_df = filtered[['timestamp_raw', 'timestamp', 'module', 'level', 'exception', 'exc_message', 'raw_traceback']].copy()
display_df = display_df.rename(columns={
    'timestamp_raw': 'timestamp_text',
    'exc_message': 'exception_message',
    'raw_traceback': 'traceback'
})

if USE_AGGRID and use_aggrid:
    # ----------------------
    # AgGrid interactive table (with allow_unsafe_jscode=True)
    # ----------------------
    grid_df = display_df.fillna("")

    gb = GridOptionsBuilder.from_dataframe(grid_df)
    gb.configure_pagination(paginationAutoPageSize=False, paginationPageSize=20)
    gb.configure_default_column(resizable=True, sortable=True, filter=True, wrapText=True)

    js_renderer = JsCode(
        """
        function(params) {
          if (!params.value) { return ''; }
          // sanitize value to avoid injection: replace &, < and >
          var safe = (params.value + '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
          return `<pre style="white-space: pre-wrap; font-family: monospace; font-size:12px;">${safe}</pre>`;
        }
        """
    )

    if 'traceback' in grid_df.columns:
        try:
            gb.configure_column("traceback", cellRenderer=js_renderer)
        except Exception:
            pass

    grid_options = gb.build()

    grid_response = AgGrid(
        grid_df,
        gridOptions=grid_options,
        enable_enterprise_modules=False,
        fit_columns_on_grid_load=True,
        allow_unsafe_jscode=True
    )

    selected = grid_response.get('selected_rows', [])
    if selected:
        sel = selected[0]
        st.markdown("### Selected occurrence details")
        st.write(f"Timestamp: {sel.get('timestamp_text')}")
        st.write(f"Module: {sel.get('module')}")
        st.write(f"Level: {sel.get('level')}")
        st.write(f"Exception: {sel.get('exception')}")
        st.write(f"Message: {sel.get('exception_message')}")
        tb = sel.get('raw_traceback') or sel.get('traceback') or ""
        if tb:
            st.code(tb)
else:
    st.dataframe(display_df.drop(columns=['traceback']), height=420)
    if len(display_df) > 0:
        idx = st.number_input("Show detail for row index (0..N-1)", min_value=0, max_value=max(0, len(display_df)-1), value=0, step=1)
        sel_row = display_df.reset_index(drop=True).iloc[idx]
        st.markdown("### Selected occurrence details")
        st.write(f"Timestamp: {sel_row['timestamp_text']}")
        st.write(f"Module: {sel_row['module']}")
        st.write(f"Level: {sel_row['level']}")
        st.write(f"Exception: {sel_row['exception']}")
        st.write(f"Message: {sel_row['exception_message']}")
        if show_tb and sel_row['traceback']:
            st.code(sel_row['traceback'])

# Download filtered results
download_df = filtered.copy()
download_df['timestamp'] = download_df['timestamp'].apply(lambda x: x.isoformat() if pd.notnull(x) else "")
export_df = download_df[['timestamp', 'module', 'level', 'exception', 'exc_message', 'category', 'raw_traceback']].rename(columns={'exc_message':'exception_message', 'raw_traceback':'traceback'})
st.download_button("Download filtered results (CSV)", data=export_df.to_csv(index=False).encode('utf-8'), file_name="parsed_errors_filtered.csv", mime="text/csv")
st.download_button("Download filtered results (JSON)", data=export_df.to_json(orient='records', date_format='iso').encode('utf-8'), file_name="parsed_errors_filtered.json", mime="application/json")

st.markdown("---")
st.caption("Built for interactive log exploration — search, click cards, inspect tracebacks.")
