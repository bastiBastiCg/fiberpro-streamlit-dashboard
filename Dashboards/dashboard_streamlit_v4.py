# ============================================================
# DASHBOARD COMERCIAL – FIBERPRO
# One Page | Interactivo | Robusto
# ============================================================

import streamlit as st
import pandas as pd
import plotly.express as px

# ============================================================
# CONFIGURACIÓN GENERAL
# ============================================================

st.set_page_config(
    page_title="Dashboard Comercial FiberPro",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ============================================================
# ESTILOS (Branding FiberPro)
# ============================================================

st.markdown("""
<style>
    .main { background-color: #f6f8fb; }
    h1, h2, h3, h4 { color: #0b5ed7; }
</style>
""", unsafe_allow_html=True)

# ============================================================
# TÍTULO
# ============================================================

st.title("📊 Dashboard Comercial – FiberPro")
st.caption("Análisis de ventas, cobertura geográfica y desempeño comercial")

# ============================================================
# CARGA DE ARCHIVOS
# ============================================================

st.sidebar.header("📂 Carga de información")

files = st.sidebar.file_uploader(
    "Sube uno o varios archivos Excel",
    type=["xlsx"],
    accept_multiple_files=True
)

if not files:
    st.info("⬅️ Sube archivos Excel para comenzar")
    st.stop()

# ============================================================
# LECTURA Y UNIFICACIÓN
# ============================================================

dfs = [pd.read_excel(f) for f in files]
data = pd.concat(dfs, ignore_index=True)

# ============================================================
# NORMALIZACIÓN DE COLUMNAS
# ============================================================

data.columns = (
    data.columns
    .str.strip()
    .str.upper()
    .str.replace(" ", "_")
    .str.replace("/", "_")
)

# ============================================================
# DETECCIÓN DE COLUMNA FECHA
# ============================================================

col_fecha = None
for c in data.columns:
    if "FECHA" in c:
        col_fecha = c
        break

if col_fecha:
    data[col_fecha] = pd.to_datetime(data[col_fecha], errors="coerce")

# ============================================================
# LIMPIEZA DE CAMPOS TEXTO
# ============================================================

campos_texto = [
    "DISTRITO",
    "VENDEDOR",
    "GRUPO_DE_COMISION",
    "SERVICIO",
    "SERVICIO_INSTALADO"
]

for campo in campos_texto:
    if campo in data.columns:
        data[campo] = (
            data[campo]
            .astype(str)
            .str.upper()
            .str.strip()
        )

# ============================================================
# SIDEBAR – FILTROS
# ============================================================

st.sidebar.header("🎛️ Filtros")

# Filtro por fecha
if col_fecha:
    min_date = data[col_fecha].min()
    max_date = data[col_fecha].max()

    fecha_sel = st.sidebar.date_input(
        "Rango de fechas",
        [min_date, max_date]
    )

    data = data[
        (data[col_fecha] >= pd.to_datetime(fecha_sel[0])) &
        (data[col_fecha] <= pd.to_datetime(fecha_sel[1]))
    ]

# Filtro grupo comisión
grupo_sel = st.sidebar.multiselect(
    "Grupo de comisión",
    sorted(data["GRUPO_DE_COMISION"].dropna().unique())
)

if grupo_sel:
    data = data[data["GRUPO_DE_COMISION"].isin(grupo_sel)]

# Filtro vendedor
vendedor_sel = st.sidebar.multiselect(
    "Vendedor",
    sorted(data["VENDEDOR"].dropna().unique())
)

if vendedor_sel:
    data = data[data["VENDEDOR"].isin(vendedor_sel)]

# ============================================================
# KPIs PRINCIPALES
# ============================================================

st.markdown("## 🔢 Indicadores Clave")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total de Ventas", len(data))
c2.metric("Vendedores", data["VENDEDOR"].nunique())
c3.metric("Distritos", data["DISTRITO"].nunique())
c4.metric("Grupos Comisión", data["GRUPO_DE_COMISION"].nunique())

# ============================================================
# COBERTURA GEOGRÁFICA – DISTRITOS
# ============================================================

st.markdown("## 📍 Ventas por Distrito")

ventas_distrito = (
    data
    .groupby("DISTRITO")
    .size()
    .reset_index(name="VENTAS")
    .sort_values("VENTAS", ascending=True)
)

fig_distrito = px.bar(
    ventas_distrito,
    x="VENTAS",
    y="DISTRITO",
    orientation="h",
    text="VENTAS",
    title="Ventas por Distrito"
)

st.plotly_chart(fig_distrito, use_container_width=True)

# ============================================================
# DESEMPEÑO COMERCIAL POR GRUPO
# ============================================================

st.markdown("## 📈 Desempeño por Grupo de Comisión")

for grupo in data["GRUPO_DE_COMISION"].unique():

    st.markdown(f"### 🔹 {grupo}")

    df_g = data[data["GRUPO_DE_COMISION"] == grupo]

    ventas_vendedor = (
        df_g
        .groupby("VENDEDOR")
        .size()
        .reset_index(name="VENTAS")
        .sort_values("VENTAS", ascending=True)
    )

    fig_vendedor = px.bar(
        ventas_vendedor,
        x="VENTAS",
        y="VENDEDOR",
        orientation="h",
        text="VENTAS",
        title=f"Ventas por Vendedor – {grupo}"
    )

    st.plotly_chart(fig_vendedor, use_container_width=True)

    c1, c2, c3 = st.columns(3)
    c1.metric("Ventas grupo", len(df_g))
    c2.metric("Vendedores", df_g["VENDEDOR"].nunique())
    c3.metric("% del total", f"{len(df_g)/len(data)*100:.1f}%")

# ============================================================
# RESUMEN GENERAL – PIE
# ============================================================

st.markdown("## 🥧 Participación por Grupo de Comisión")

resumen = (
    data
    .groupby("GRUPO_DE_COMISION")
    .size()
    .reset_index(name="VENTAS")
)

fig_pie = px.pie(
    resumen,
    names="GRUPO_DE_COMISION",
    values="VENTAS",
    title="Distribución de Ventas"
)

st.plotly_chart(fig_pie, use_container_width=True)

# ============================================================
# TOP 10 VENDEDORES
# ============================================================

st.markdown("## 🏆 Top 10 Vendedores")

top_vendedores = (
    data
    .groupby("VENDEDOR")
    .size()
    .reset_index(name="VENTAS")
    .sort_values("VENTAS", ascending=True)
    .tail(10)
)

fig_top = px.bar(
    top_vendedores,
    x="VENTAS",
    y="VENDEDOR",
    orientation="h",
    text="VENTAS",
    title="Top 10 Vendedores"
)

st.plotly_chart(fig_top, use_container_width=True)

# ============================================================
# TABLA DETALLADA
# ============================================================

st.markdown("## 📋 Detalle de Ventas")

if col_fecha:
    data_sorted = data.sort_values(col_fecha, ascending=False)
else:
    data_sorted = data.copy()

with st.expander("Ver detalle completo"):
    st.dataframe(
        data_sorted,
        use_container_width=True,
        height=420
    )

# ============================================================
# FOOTER
# ============================================================

st.markdown("---")
st.caption("FiberPro • Dashboard Comercial • Uso interno")
