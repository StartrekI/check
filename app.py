# app.py
"""
Streamlit app — Log Error Explorer with full category->sub-error mapping.
- Only shows category buttons whose total count > 0.
- Clicking a category expands a sub-error selector (only sub-errors with count > 0 shown).
- Selecting sub-errors filters the table/timelines.
- Uses matplotlib for charts (no Altair). AgGrid optional with allow_unsafe_jscode=True.

Run:
    pip install -r requirements.txt
    # optional for richer table:
    pip install st-aggrid
    streamlit run app.py
"""

import re
import math
import textwrap
from datetime import datetime
from collections import Counter, defaultdict

import pandas as pd
import streamlit as st
from dateutil import parser as dateparser

# Matplotlib for charts
import matplotlib.pyplot as plt

# Optional st-aggrid
USE_AGGRID = False
try:
    from st_aggrid import AgGrid, GridOptionsBuilder, JsCode
    USE_AGGRID = True
except Exception:
    USE_AGGRID = False

# ---------------------------
# Full mapping (from user JSON)
# ---------------------------
CATEGORY_MAPPING = {
  "Type_1_Syntax": {
    "category": "Syntax and Parsing Errors",
    "description": "Errors that occur during the parsing of Python code before execution.",
    "errors": [
      "SyntaxError",
      "IndentationError",
      "TabError"
    ]
  },
  "Type_2_Runtime": {
    "category": "Runtime and Logical Errors",
    "description": "Errors that occur during the execution of valid Python code.",
    "errors": [
      "TypeError",
      "ValueError",
      "NameError",
      "UnboundLocalError",
      "AttributeError",
      "KeyError",
      "IndexError",
      "StopIteration",
      "StopAsyncIteration",
      "AssertionError",
      "MemoryError",
      "BufferError",
      "RecursionError",
      "NotImplementedError",
      "RuntimeError",
      "ReferenceError",
      "SystemError",
      "LookupError",
      "GeneratorExit"
    ]
  },
  "Type_3_Import": {
    "category": "Import and Module Errors",
    "description": "Errors related to module import or package availability.",
    "errors": [
      "ImportError",
      "ModuleNotFoundError",
      "PackageNotFoundError",
      "ZipImportError"
    ]
  },
  "Type_4_IO_OS": {
    "category": "I/O and Operating System Errors",
    "description": "Errors involving file access, OS operations, and device I/O.",
    "errors": [
      "OSError",
      "FileNotFoundError",
      "PermissionError",
      "FileExistsError",
      "IsADirectoryError",
      "NotADirectoryError",
      "BlockingIOError",
      "ChildProcessError",
      "BrokenPipeError",
      "InterruptedError",
      "ProcessLookupError",
      "TimeoutError",
      "UnsupportedOperation",
      "EOFError",
      "IOError"
    ]
  },
  "Type_5_Network": {
    "category": "Network and AsyncIO Errors",
    "description": "Errors related to networking, sockets, and asynchronous programming.",
    "errors": [
      "ConnectionError",
      "ConnectionAbortedError",
      "ConnectionRefusedError",
      "ConnectionResetError",
      "asyncio.TimeoutError",
      "asyncio.CancelledError",
      "ssl.SSLError",
      "socket.gaierror",
      "socket.herror",
      "socket.timeout",
      "BrokenPipeError",
      "asyncio.InvalidStateError",
      "asyncio.IncompleteReadError"
    ]
  },
  "Type_6_Concurrency": {
    "category": "Threading and Multiprocessing Errors",
    "description": "Errors that arise in concurrent or parallel processing.",
    "errors": [
      "threading.ThreadError",
      "concurrent.futures.TimeoutError",
      "BrokenProcessPool",
      "multiprocessing.ProcessError",
      "multiprocessing.AuthenticationError",
      "multiprocessing.BufferTooShort"
    ]
  },
  "Type_7_System": {
    "category": "System Exit and Signal Errors",
    "description": "Errors caused by system signals, process exits, or manual interruption.",
    "errors": [
      "SystemExit",
      "KeyboardInterrupt",
      "GeneratorExit",
      "EOFError"
    ]
  },
  "Type_8_Arithmetic": {
    "category": "Arithmetic and Mathematical Errors",
    "description": "Errors caused by invalid mathematical or numeric operations.",
    "errors": [
      "ArithmeticError",
      "FloatingPointError",
      "OverflowError",
      "ZeroDivisionError",
      "numpy.linalg.LinAlgError",
      "numpy.AxisError"
    ]
  },
  "Type_9_Database": {
    "category": "Database and ORM Errors",
    "description": "Errors triggered during database operations, queries, or ORM handling.",
    "errors": [
      "DatabaseError",
      "InterfaceError",
      "OperationalError",
      "IntegrityError",
      "DataError",
      "ProgrammingError",
      "InternalError",
      "NotSupportedError",
      "django.core.exceptions.ObjectDoesNotExist",
      "django.core.exceptions.ValidationError"
    ]
  },
  "Type_10_Serialization": {
    "category": "Serialization and Data Parsing Errors",
    "description": "Errors in JSON, YAML, XML, or data serialization/deserialization.",
    "errors": [
      "json.JSONDecodeError",
      "pickle.PickleError",
      "pickle.UnpicklingError",
      "pickle.PicklingError",
      "yaml.YAMLError",
      "xml.etree.ElementTree.ParseError",
      "csv.Error",
      "configparser.Error"
    ]
  },
  "Type_11_Warnings": {
    "category": "Warnings (Non-fatal Issues)",
    "description": "Warning classes often found in logs but not considered fatal.",
    "errors": [
      "Warning",
      "UserWarning",
      "DeprecationWarning",
      "PendingDeprecationWarning",
      "SyntaxWarning",
      "RuntimeWarning",
      "FutureWarning",
      "ImportWarning",
      "UnicodeWarning",
      "BytesWarning",
      "ResourceWarning"
    ]
  },
  "Type_12_Unicode": {
    "category": "Unicode and Encoding Errors",
    "description": "Errors involving string encoding, decoding, and translation.",
    "errors": [
      "UnicodeError",
      "UnicodeEncodeError",
      "UnicodeDecodeError",
      "UnicodeTranslateError",
      "UnicodeWarning"
    ]
  },
  "Type_13_Security": {
    "category": "Security and Cryptography Errors",
    "description": "Errors related to encryption, authentication, and SSL/TLS operations.",
    "errors": [
      "ssl.SSLError",
      "cryptography.exceptions.InvalidSignature",
      "cryptography.exceptions.InvalidKey",
      "jwt.exceptions.ExpiredSignatureError",
      "jwt.exceptions.InvalidTokenError",
      "PermissionError"
    ]
  },
  "Type_14_HTTP_API": {
    "category": "HTTP and API Client Errors",
    "description": "Errors raised by HTTP clients, REST APIs, or web frameworks.",
    "errors": [
      "requests.exceptions.Timeout",
      "requests.exceptions.ConnectionError",
      "requests.exceptions.SSLError",
      "requests.exceptions.TooManyRedirects",
      "http.client.HTTPException",
      "starlette.exceptions.HTTPException",
      "fastapi.exceptions.RequestValidationError",
      "werkzeug.exceptions.BadRequest",
      "werkzeug.exceptions.NotFound",
      "werkzeug.exceptions.InternalServerError"
    ]
  },
  "Type_15_Custom": {
    "category": "Custom and Framework-Specific Errors",
    "description": "User-defined or framework-specific error classes.",
    "errors": [
      "MyAppError",
      "CustomError",
      "ValidationError",
      "AuthenticationError",
      "AuthorizationError",
      "RateLimitError",
      "ServiceUnavailableError",
      "ThirdPartyAPIError"
    ]
  }
}

# Flatten mapping: map sub-error -> top category key
SUB_TO_CAT = {}
for cat_key, cat_obj in CATEGORY_MAPPING.items():
    for sub in cat_obj['errors']:
        SUB_TO_CAT[sub] = cat_key

# ---------------------------
# Log parsing regexes & helpers
# ---------------------------
LOG_LINE_RE = re.compile(
    r'^(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3})\s*-\s*(?P<module>[^-]+?)\s*-\s*(?P<level>[A-Z]+)\s*-\s*(?P<message>.*)$'
)
EXC_LINE_RE = re.compile(
    r'^\s*(?P<exc>[A-Za-z_][\w\.\:<>-]*?(?:Error|Exception|Warning|Exit|Interrupt)?)\s*[:]\s*(?P<msg>.*)$'
)
SINGLELINE_EXC_RE = re.compile(
    r'(?P<exc>[A-Za-z_][\w\.\:<>-]*?(?:Error|Exception|Warning|Exit|Interrupt)?)\s*[:\-]\s*(?P<msg>.+)$'
)

def parse_timestamp(ts_str):
    try:
        return dateparser.parse(ts_str.replace(',', '.'))
    except Exception:
        return None

def extract_errors_from_log_text(log_text: str):
    """
    Parse a log and return a DataFrame with columns:
    timestamp (datetime), timestamp_raw, module, level, message, exception, exc_message, category, raw_traceback
    """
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
            # capture full traceback block if present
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

            # map to category key if known
            cat_key = SUB_TO_CAT.get(exc_name)

            entries.append({
                "timestamp": ts,
                "timestamp_raw": ts_str if ts else None,
                "module": module,
                "level": level,
                "message": message,
                "exception": exc_name,
                "exc_message": exc_msg or "",
                "category_key": cat_key,
                "raw_traceback": raw_tb
            })
        else:
            # handle traceback-only blocks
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
                cat_key = SUB_TO_CAT.get(exc_name)
                entries.append({
                    "timestamp": None,
                    "timestamp_raw": None,
                    "module": None,
                    "level": "ERROR",
                    "message": "(traceback-only entry)",
                    "exception": exc_name,
                    "exc_message": exc_msg or "",
                    "category_key": cat_key,
                    "raw_traceback": "\n".join(tb_lines)
                })
                i = j
        i += 1

    df = pd.DataFrame(entries)
    if df.empty:
        return df
    df["category"] = df["category_key"].map(lambda k: CATEGORY_MAPPING[k]['category'] if k in CATEGORY_MAPPING else ("Unknown" if pd.notnull(k) else None))
    df["date"] = df["timestamp"].dt.date
    df["time"] = df["timestamp"].dt.time
    return df

# ---------------------------
# UI
# ---------------------------
st.set_page_config(page_title="Log Error Explorer (Category/Subcategory UI)", layout="wide")
st.title("Log Error Explorer — category/subcategory filtering")

# Sidebar: file upload & options
with st.sidebar:
    st.header("Upload & Options")
    uploaded = st.file_uploader("Upload log file (.log/.txt)", type=['log', 'txt', 'text'])
    st.markdown("---")
    st.write("Display options")
    show_traceback_default = st.checkbox("Show tracebacks in details by default", value=False)
    enable_aggrid = st.checkbox("Enable AgGrid table (optional)", value=USE_AGGRID)
    st.markdown("---")
    st.caption("Categories shown only if their total count > 0. Click a category to inspect sub-errors (only sub-errors with count>0 appear).")

if not uploaded:
    st.info("Upload a log file from the sidebar to start.")
    st.stop()

raw_text = uploaded.getvalue().decode('utf-8', errors='replace')
with st.spinner("Parsing log file..."):
    df = extract_errors_from_log_text(raw_text)

if df.empty:
    st.warning("No exception-like entries detected in the uploaded file.")
    st.code(raw_text[:800] + ("\n..." if len(raw_text) > 800 else ""))
    st.stop()

# compute counts for all known sub-errors (including those not present -> 0)
all_suberrors = sorted({sub for cat in CATEGORY_MAPPING.values() for sub in cat['errors']})
sub_counts = df['exception'].value_counts().to_dict()  # only present in df
# map missing to 0
sub_counts_full = {sub: int(sub_counts.get(sub, 0)) for sub in all_suberrors}

# compute totals per top-category key
cat_totals = {}
for cat_key, cat_obj in CATEGORY_MAPPING.items():
    total = sum(sub_counts_full.get(sub, 0) for sub in cat_obj['errors'])
    cat_totals[cat_key] = total

# Build UI: show only categories with total>0 as clickable buttons
st.subheader("Categories (only show those with count > 0)")
cols = st.columns( min(6, max(1, sum(1 for v in cat_totals.values() if v > 0))) )
visible_cat_keys = [k for k,v in cat_totals.items() if v > 0]

# session-state selections
if 'sel_cat_key' not in st.session_state:
    st.session_state['sel_cat_key'] = None
if 'sel_subs' not in st.session_state:
    st.session_state['sel_subs'] = []  # list of selected sub-errors

# render category buttons
for idx, cat_key in enumerate(visible_cat_keys):
    col = cols[idx % len(cols)]
    label = f"{CATEGORY_MAPPING[cat_key]['category']}\n\n{cat_totals[cat_key]}"
    if col.button(label, key=f"catbtn_{cat_key}"):
        # toggle
        if st.session_state['sel_cat_key'] == cat_key:
            st.session_state['sel_cat_key'] = None
            st.session_state['sel_subs'] = []
        else:
            st.session_state['sel_cat_key'] = cat_key
            st.session_state['sel_subs'] = []

# show currently active category
if st.session_state['sel_cat_key']:
    active_key = st.session_state['sel_cat_key']
    st.markdown(f"**Active category:** {CATEGORY_MAPPING[active_key]['category']} — {cat_totals[active_key]} occurrences")
    # show description
    st.caption(CATEGORY_MAPPING[active_key]['description'])

    # show sub-error dropdown: only sub-errors with count>0
    available_subs = [s for s in CATEGORY_MAPPING[active_key]['errors'] if sub_counts_full.get(s,0) > 0]
    # show multiselect with labels including counts
    if available_subs:
        labeled = [f"{s} ({sub_counts_full[s]})" for s in available_subs]
        # map previously selected names to labeled options
        prev = [f"{s} ({sub_counts_full[s]})" for s in st.session_state['sel_subs'] if s in available_subs]
        chosen_labeled = st.multiselect("Select sub-error(s) to filter (only shown if count>0)", labeled, default=prev)
        # convert chosen_labeled back to sub names
        chosen_subs = [item.split(" (")[0] for item in chosen_labeled]
        st.session_state['sel_subs'] = chosen_subs
        st.markdown(f"Selected sub-errors: {len(chosen_subs)}")
    else:
        st.info("No sub-errors with count > 0 in this category.")
else:
    st.markdown("**No category selected** — click a category button to inspect sub-errors.")

st.markdown("---")

# Search bar & other filters
search_col, _ = st.columns([6,1])
with search_col:
    search_input = st.text_input("Search exceptions, messages or modules (case-insensitive)")

# Build filtered DF according to selection
filtered = df.copy()

# apply category/sub-error filters
if st.session_state['sel_cat_key']:
    if st.session_state['sel_subs']:
        filtered = filtered[filtered['exception'].isin(st.session_state['sel_subs'])]
    else:
        # filter to ANY sub error in this category (include zeros filtered earlier)
        subs_in_cat = CATEGORY_MAPPING[st.session_state['sel_cat_key']]['errors']
        filtered = filtered[filtered['exception'].isin(subs_in_cat)]

# apply search
if search_input:
    q = search_input.strip().lower()
    filtered = filtered[
        filtered['exception'].fillna('').str.lower().str.contains(q) |
        filtered['exc_message'].fillna('').str.lower().str.contains(q) |
        filtered['message'].fillna('').str.lower().str.contains(q) |
        filtered['module'].fillna('').str.lower().str.contains(q)
    ]

# Summary metrics
c1, c2, c3 = st.columns([2,2,2])
c1.metric("Total lines", len(raw_text.splitlines()))
c2.metric("Detected occurrences", len(df))
c3.metric("Filtered occurrences", len(filtered))

# three timelines: module, level, exception (matplotlib)
st.subheader("Timelines (module / level / exception)")
timeline_df = filtered.dropna(subset=['timestamp']).copy()

def plot_pivot(ax_title, agg_df, group_col, max_series=8):
    if agg_df.empty:
        st.info(f"No timestamped data for {ax_title}")
        return
    pivot = agg_df.pivot(index='bucket', columns=group_col, values='count').fillna(0)
    if pivot.empty:
        st.info(f"No timestamped data for {ax_title}")
        return
    if pivot.shape[1] > max_series:
        total_counts = pivot.sum().sort_values(ascending=False)
        top_cols = total_counts.index[:max_series].tolist()
        pivot_plot = pivot[top_cols]
    else:
        pivot_plot = pivot
    fig, ax = plt.subplots(figsize=(10, 3.0 + 0.4 * min(8, pivot_plot.shape[1])))
    for colname in pivot_plot.columns:
        ax.plot(pivot_plot.index, pivot_plot[colname], marker='o', label=str(colname))
    ax.set_xlabel("Time")
    ax.set_ylabel("Count")
    ax.set_title(ax_title)
    ax.legend(loc='upper right', fontsize='small', ncol=1)
    ax.grid(True)
    fig.autofmt_xdate()
    st.pyplot(fig)

if timeline_df.empty:
    st.info("No timestamped entries available to build timelines for current filter.")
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

    agg_module = timeline_df.groupby(['bucket', 'module']).size().reset_index(name='count')
    agg_level = timeline_df.groupby(['bucket', 'level']).size().reset_index(name='count')
    agg_exception = timeline_df.groupby(['bucket', 'exception']).size().reset_index(name='count')

    plot_pivot("By module", agg_module, "module", max_series=6)
    plot_pivot("By level", agg_level, "level", max_series=6)
    plot_pivot("By exception type", agg_exception, "exception", max_series=12)

st.markdown("---")

# Build display_df for table
display_df = filtered[['timestamp_raw', 'timestamp', 'module', 'level', 'exception', 'exc_message', 'raw_traceback']].copy()
display_df = display_df.rename(columns={'timestamp_raw':'timestamp_text','exc_message':'exception_message','raw_traceback':'traceback'})

st.subheader("Occurrences")
if USE_AGGRID and enable_aggrid:
    grid_df = display_df.fillna("")
    gb = GridOptionsBuilder.from_dataframe(grid_df)
    gb.configure_pagination(paginationAutoPageSize=False, paginationPageSize=20)
    gb.configure_default_column(resizable=True, sortable=True, filter=True, wrapText=True)

    # JsCode renderer for traceback: sanitize & show preformatted
    js_renderer = JsCode(
        """
        function(params) {
          if (!params.value) { return ''; }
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
    grid_response = AgGrid(grid_df, gridOptions=grid_options, enable_enterprise_modules=False, fit_columns_on_grid_load=True, allow_unsafe_jscode=True)
    selected = grid_response.get('selected_rows', [])
    if selected:
        sel = selected[0]
        st.markdown("### Selected occurrence details")
        st.write(f"Timestamp: {sel.get('timestamp_text')}")
        st.write(f"Module: {sel.get('module')}")
        st.write(f"Level: {sel.get('level')}")
        st.write(f"Exception: {sel.get('exception')}")
        st.write(f"Message: {sel.get('exception_message')}")
        tb = sel.get('traceback') or ""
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
        if show_traceback_default and sel_row['traceback']:
            st.code(sel_row['traceback'])

# bottom downloads
download_df = filtered.copy()
download_df['timestamp'] = download_df['timestamp'].apply(lambda x: x.isoformat() if pd.notnull(x) else "")
export_df = download_df[['timestamp','module','level','exception','exc_message','category','raw_traceback']].rename(columns={'exc_message':'exception_message','raw_traceback':'traceback'})
st.download_button("Download filtered results (CSV)", data=export_df.to_csv(index=False).encode('utf-8'), file_name="parsed_errors_filtered.csv", mime="text/csv")
st.download_button("Download filtered results (JSON)", data=export_df.to_json(orient='records', date_format='iso').encode('utf-8'), file_name="parsed_errors_filtered.json", mime="application/json")

st.markdown("---")
st.caption("Category -> sub-error UI: click a category with count>0 to inspect and select sub-errors (only sub-errors with count>0 shown).")
