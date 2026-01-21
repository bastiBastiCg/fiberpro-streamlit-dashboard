import io
import re
from datetime import datetime

import pandas as pd
import streamlit as st

try:
    import plotly.express as px
    import plotly.graph_objects as go
except Exception as e:
    px = None
    go = None

st.set_page_config(page_title="Dashboard Ventas - ISP", layout="wide")

# -----------------------------
# Helpers
# -----------------------------

def _norm_col(c: str) -> str:
    c = str(c)
    c = c.strip().lower()
    c = re.sub(r"\s+", "_", c)
    c = re.sub(r"[^a-z0-9_ñáéíóúü]", "", c)
    return c


def _guess_col(cols, patterns):
    """Return best matching column name (original) based on regex patterns over normalized columns."""
    nmap = {c: _norm_col(c) for c in cols}
    for pat in patterns:
        rx = re.compile(pat)
        for orig, norm in nmap.items():
            if rx.search(norm):
                return orig
    return None


def _read_excel_any(xls_bytes: bytes, filename: str) -> pd.DataFrame:
    """Read first sheet (or all sheets) from an Excel file bytes and return a concatenated dataframe."""
    bio = io.BytesIO(xls_bytes)
    xls = pd.ExcelFile(bio)
    frames = []
    for sh in xls.sheet_names:
        df = xls.parse(sh)
        if df is None or df.empty:
            continue
        df["_sheet"] = sh
        frames.append(df)
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True)
    out["_source_file"] = filename
    return out


def _coerce_datetime(s: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(s):
        return s
    # Try date parsing; handles excel serials too
    try:
        return pd.to_datetime(s, errors="coerce")
    except Exception:
        return pd.to_datetime(s.astype(str), errors="coerce")


def _as_str(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip()


@st.cache_data(show_spinner=False)
def load_data(upload_3ag, upload_2025, fallback_paths=None):
    frames = []

    def _from_upload(up):
        if up is None:
            return None
        data = up.getvalue()
        return _read_excel_any(data, up.name)

    df1 = _from_upload(upload_3ag)
    df2 = _from_upload(upload_2025)

    if df1 is not None and not df1.empty:
        frames.append(df1)
    if df2 is not None and not df2.empty:
        frames.append(df2)

    if not frames and fallback_paths:
        for p in fallback_paths:
            try:
                xls = pd.ExcelFile(p)
                fs = []
                for sh in xls.sheet_names:
                    d = xls.parse(sh)
                    if d is None or d.empty:
                        continue
                    d["_sheet"] = sh
                    fs.append(d)
                if fs:
                    dfo = pd.concat(fs, ignore_index=True)
                    dfo["_source_file"] = p
                    frames.append(dfo)
            except Exception:
                continue

    if not frames:
        return pd.DataFrame()

    df = pd.concat(frames, ignore_index=True)

    # Normalize column names (keep original mapping)
    orig_cols = list(df.columns)
    norm_cols = [_norm_col(c) for c in orig_cols]
    # Avoid duplicates
    seen = {}
    final_cols = []
    for c in norm_cols:
        if c not in seen:
            seen[c] = 1
            final_cols.append(c)
        else:
            seen[c] += 1
            final_cols.append(f"{c}_{seen[c]}")
    df.columns = final_cols

    return df


def enrich(df: pd.DataFrame) -> dict:
    meta = {}
    if df.empty:
        return meta

    cols = df.columns.tolist()

    # Guess key columns (based on Spanish names commonly used)
    date_col = _guess_col(cols, [r"(^|_)fecha($|_)", r"date", r"fec_venta", r"fecha_venta", r"created_at", r"registro"])
    seller_col = _guess_col(cols, [r"vendedor", r"asesor", r"seller", r"agente", r"ejecutivo"])
    district_col = _guess_col(cols, [r"distrito", r"district"])
    zone_col = _guess_col(cols, [r"zona", r"zone"])
    plan_col = _guess_col(cols, [r"plan", r"producto", r"service", r"paquete"])
    group_comm_col = _guess_col(cols, [r"grupo.*comi", r"grupo_de_comi", r"commission", r"tipo_vendedor", r"canal"])

    meta.update(
        {
            "date_col": date_col,
            "seller_col": seller_col,
            "district_col": district_col,
            "zone_col": zone_col,
            "plan_col": plan_col,
            "group_comm_col": group_comm_col,
        }
    )

    if date_col:
        df["_date"] = _coerce_datetime(df[date_col])
    else:
        df["_date"] = pd.NaT

    df["_year"] = df["_date"].dt.year
    df["_month"] = df["_date"].dt.to_period("M").astype(str)

    if seller_col:
        df["_seller"] = _as_str(df[seller_col])
    if district_col:
        df["_district"] = _as_str(df[district_col])
    if zone_col:
        df["_zone"] = _as_str(df[zone_col])
    if plan_col:
        df["_plan"] = _as_str(df[plan_col])
    if group_comm_col:
        df["_group_comm"] = _as_str(df[group_comm_col])

    return meta


def kpi_block(label, value, help_text=None):
    st.metric(label, value)
    if help_text:
        st.caption(help_text)


# -----------------------------
# UI
# -----------------------------

st.title("Dashboard interactivo de ventas (ISP)")

with st.sidebar:
    st.header("Datos")
    st.write("Carga los Excel usados en el reporte.")
    up_3ag = st.file_uploader("Sube 3aG.xlsx (3 años)", type=["xlsx"], key="up3")
    up_2025 = st.file_uploader("Sube 2025A.xlsx (2025)", type=["xlsx"], key="up2025")

    st.divider()
    st.header("Filtros")

fallback_paths = ["3aG.xlsx", "2025A.xlsx", "/mnt/data/3aG.xlsx", "/mnt/data/2025A.xlsx"]

df = load_data(up_3ag, up_2025, fallback_paths=fallback_paths)

if df.empty:
    st.info("No hay datos cargados. Sube 3aG.xlsx y/o 2025A.xlsx desde la barra lateral.")
    st.stop()

meta = enrich(df)

if meta.get("date_col") is None or df["_date"].isna().all():
    st.warning(
        "No se detectó una columna de fecha. El dashboard requiere una columna de fecha (por ejemplo: 'Fecha', 'FechaVenta')."
    )

with st.sidebar:
    years = sorted([y for y in df["_year"].dropna().unique().tolist() if y is not None])
    year_sel = st.multiselect("Año", options=years, default=years)

    min_d = df["_date"].min()
    max_d = df["_date"].max()
    if pd.notna(min_d) and pd.notna(max_d):
        dr = st.date_input(
            "Rango de fechas",
            value=(min_d.date(), max_d.date()),
            min_value=min_d.date(),
            max_value=max_d.date(),
        )
    else:
        dr = None

    exclude_tecnico = st.checkbox("Excluir técnicos", value=True)

    zones = sorted(df.get("_zone", pd.Series([], dtype=str)).dropna().unique().tolist())
    districts = sorted(df.get("_district", pd.Series([], dtype=str)).dropna().unique().tolist())
    groups = sorted(df.get("_group_comm", pd.Series([], dtype=str)).dropna().unique().tolist())

    zone_sel = st.multiselect("Zona", options=zones, default=zones[:]) if zones else []
    dist_sel = st.multiselect("Distrito", options=districts, default=districts[:]) if districts else []
    group_sel = st.multiselect("Grupo de comisión", options=groups, default=groups[:]) if groups else []

# -----------------------------
# Filtering
# -----------------------------

f = df.copy()

if year_sel:
    f = f[f["_year"].isin(year_sel)]

if dr and len(dr) == 2:
    start, end = dr
    f = f[(f["_date"].dt.date >= start) & (f["_date"].dt.date <= end)]

if zones and zone_sel:
    f = f[f["_zone"].isin(zone_sel)]

if districts and dist_sel:
    f = f[f["_district"].isin(dist_sel)]

if groups and group_sel:
    f = f[f["_group_comm"].isin(group_sel)]

if exclude_tecnico and "_group_comm" in f.columns:
    f = f[~f["_group_comm"].str.lower().str.contains("tecnico", na=False)]

# -----------------------------
# KPIs
# -----------------------------

c1, c2, c3, c4 = st.columns(4)

total_sales = len(f)

# Monthly aggregation
monthly = (
    f.dropna(subset=["_date"])
    .groupby(pd.Grouper(key="_date", freq="MS"))
    .size()
    .rename("ventas")
    .reset_index()
    .sort_values("_date")
)

last_month = None
mom = None
if not monthly.empty:
    last_month = int(monthly.iloc[-1]["ventas"])
    if len(monthly) >= 2:
        prev = int(monthly.iloc[-2]["ventas"])
        mom = (last_month - prev) / prev * 100 if prev else None

with c1:
    kpi_block("Ventas (registros)", f"{total_sales:,}")

with c2:
    kpi_block("Último mes (ventas)", f"{last_month:,}" if last_month is not None else "-")

with c3:
    kpi_block("Crecimiento MoM", f"{mom:,.1f}%" if mom is not None else "-")

with c4:
    kpi_block("Cobertura (años)", f"{int(f['_year'].min())}–{int(f['_year'].max())}" if f["_year"].notna().any() else "-")

st.divider()

# -----------------------------
# Charts
# -----------------------------

if px is None:
    st.error("Falta plotly. Instala dependencias: pip install plotly")
    st.stop()

left, right = st.columns([2, 1])

with left:
    st.subheader("Evolución mensual")
    if monthly.empty:
        st.write("Sin datos suficientes para serie temporal.")
    else:
        fig = px.line(monthly, x="_date", y="ventas", markers=True)
        fig.update_layout(height=420, margin=dict(l=10, r=10, t=30, b=10))
        st.plotly_chart(fig, use_container_width=True)

with right:
    st.subheader("Distribución por año")
    by_year = f.groupby("_year").size().reset_index(name="ventas").sort_values("_year")
    fig2 = px.bar(by_year, x="_year", y="ventas")
    fig2.update_layout(height=420, margin=dict(l=10, r=10, t=30, b=10))
    st.plotly_chart(fig2, use_container_width=True)

c5, c6 = st.columns(2)

with c5:
    st.subheader("Zonas (tabla completa)")
    if "_zone" in f.columns:
        by_zone = f.groupby("_zone").size().reset_index(name="ventas").sort_values("_zone")
        st.dataframe(by_zone, use_container_width=True, hide_index=True)
    else:
        st.write("No se detectó columna de zona.")

with c6:
    st.subheader("Distritos (tabla completa)")
    if "_district" in f.columns:
        by_dist = f.groupby("_district").size().reset_index(name="ventas").sort_values("_district")
        st.dataframe(by_dist, use_container_width=True, hide_index=True)
    else:
        st.write("No se detectó columna de distrito.")

st.subheader("Zonas y distritos (barras)")
cz1, cz2 = st.columns(2)

with cz1:
    if "_zone" in f.columns:
        top_zone = f.groupby("_zone").size().reset_index(name="ventas").sort_values("ventas", ascending=False)
        figz = px.bar(top_zone.head(30), x="ventas", y="_zone", orientation="h")
        figz.update_layout(height=520, margin=dict(l=10, r=10, t=30, b=10))
        st.plotly_chart(figz, use_container_width=True)

with cz2:
    if "_district" in f.columns:
        top_dist = f.groupby("_district").size().reset_index(name="ventas").sort_values("ventas", ascending=False)
        figd = px.bar(top_dist.head(30), x="ventas", y="_district", orientation="h")
        figd.update_layout(height=520, margin=dict(l=10, r=10, t=30, b=10))
        st.plotly_chart(figd, use_container_width=True)

# Vendedores
st.subheader("Vendedores")

if "_seller" in f.columns:
    colA, colB = st.columns([1, 2])

    with colA:
        st.caption("Agrupación")
        group_view = st.selectbox(
            "Vista",
            options=[
                "Vendedores (top 30 por volumen)",
                "Lista completa (alfabética)",
            ],
            index=0,
        )

    by_seller = f.groupby("_seller").size().reset_index(name="ventas")

    with colB:
        if group_view.startswith("Vendedores"):
            top_s = by_seller.sort_values("ventas", ascending=False).head(30)
            figs = px.bar(top_s, x="ventas", y="_seller", orientation="h")
            figs.update_layout(height=700, margin=dict(l=10, r=10, t=30, b=10))
            st.plotly_chart(figs, use_container_width=True)
        else:
            st.dataframe(by_seller.sort_values("_seller"), use_container_width=True, hide_index=True)

    # Grupo comisión
    if "_group_comm" in f.columns:
        st.subheader("Vendedores por grupo de comisión (sin técnicos si el filtro está activo)")
        gtab = (
            f.groupby(["_group_comm", "_seller"]).size().reset_index(name="ventas")
            .sort_values(["_group_comm", "_seller"])
        )
        st.dataframe(gtab, use_container_width=True, hide_index=True)
else:
    st.write("No se detectó columna de vendedor/asesor.")

# Plan/producto
st.subheader("Planes / Productos")
if "_plan" in f.columns:
    by_plan = f.groupby("_plan").size().reset_index(name="ventas").sort_values("ventas", ascending=False)
    figp = px.bar(by_plan.head(30), x="ventas", y="_plan", orientation="h")
    figp.update_layout(height=520, margin=dict(l=10, r=10, t=30, b=10))
    st.plotly_chart(figp, use_container_width=True)
    st.caption("Se muestran los 30 con más volumen en el gráfico; la tabla completa está disponible abajo.")
    st.dataframe(by_plan.sort_values("_plan"), use_container_width=True, hide_index=True)
else:
    st.write("No se detectó columna de plan/producto.")

# -----------------------------
# Forecast (simple)
# -----------------------------

st.divider()
st.subheader("Proyección (próximos 3 meses)")

if monthly.empty or len(monthly) < 4:
    st.write("Se requieren al menos 4 meses con datos para una proyección simple.")
else:
    model = st.selectbox(
        "Modelo",
        options=["Media móvil (3 meses)", "Suavizado exponencial (si está disponible)"],
        index=0,
    )

    ms = monthly.copy()
    ms["month"] = ms["_date"].dt.to_period("M").dt.to_timestamp()
    ms = ms[["month", "ventas"]].set_index("month")

    def moving_average_forecast(series, periods=3, window=3):
        s = series.copy()
        forecasts = []
        for _ in range(periods):
            val = float(s.tail(window).mean())
            forecasts.append(val)
            s = pd.concat([s, pd.Series([val], index=[s.index[-1] + pd.offsets.MonthBegin(1)])])
        return forecasts

    future_idx = [ms.index[-1] + pd.offsets.MonthBegin(i) for i in range(1, 4)]

    if model.startswith("Media móvil"):
        fc = moving_average_forecast(ms["ventas"], periods=3, window=3)
    else:
        fc = None
        try:
            from statsmodels.tsa.holtwinters import ExponentialSmoothing

            fit = ExponentialSmoothing(ms["ventas"], trend="add", seasonal=None).fit(optimized=True)
            fc = fit.forecast(3).tolist()
        except Exception:
            st.warning("statsmodels no está disponible; usando media móvil.")
            fc = moving_average_forecast(ms["ventas"], periods=3, window=3)

    forecast_df = pd.DataFrame({"month": future_idx, "forecast": [round(x, 0) for x in fc]})

    hist = ms.reset_index().rename(columns={"index": "month"})
    hist["type"] = "histórico"
    forecast_df2 = forecast_df.copy()
    forecast_df2 = forecast_df2.rename(columns={"forecast": "ventas"})
    forecast_df2["type"] = "proyección"

    combo = pd.concat([hist[["month", "ventas", "type"]], forecast_df2[["month", "ventas", "type"]]], ignore_index=True)

    figf = px.line(combo, x="month", y="ventas", color="type", markers=True)
    figf.update_layout(height=420, margin=dict(l=10, r=10, t=30, b=10))
    st.plotly_chart(figf, use_container_width=True)

    st.dataframe(forecast_df, use_container_width=True, hide_index=True)

# -----------------------------
# Export
# -----------------------------

st.divider()
st.subheader("Exportar")

csv = f.to_csv(index=False).encode("utf-8")
st.download_button("Descargar data filtrada (CSV)", data=csv, file_name="ventas_filtradas.csv", mime="text/csv")

st.caption(
    "Nota: la detección de columnas es automática. Si los nombres difieren (ej. 'FECHA_VENTA' vs 'Fecha'), edita los patrones en el script."
)
