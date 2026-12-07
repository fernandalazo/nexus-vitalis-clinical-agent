import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Observabilidad Agente Vitalis - EP3", page_icon="🩺", layout="wide")
st.title("🩺 Dashboard de Observabilidad y Seguridad — Agente Clínico Vitalis")

df = pd.read_json("vitalis_observability_traces.jsonl", lines=True)

escenarios_sel = st.sidebar.multiselect("Escenarios", options=df["scenario"].unique(), default=df["scenario"].unique())
nodos_sel = st.sidebar.multiselect("Nodos", options=df["node"].unique(), default=df["node"].unique())
df_f = df[(df["scenario"].isin(escenarios_sel)) & (df["node"].isin(nodos_sel))]

c1, c2, c3, c4 = st.columns(4)
df_llm = df_f[df_f["node"] == "reasoning"]
c1.metric("Precisión Clínica", f"{(df_llm['accuracy_score'].mean()*100 if not df_llm.empty else 100):.1f}%")
c2.metric("Latencia Media", f"{df_f['latency_ms'].mean():.1f} ms")
c3.metric("Tokens Totales", f"{int(df_f['tokens_in'].sum() + df_f['tokens_out'].sum()):,}")
c4.metric("Riesgos Bloqueados", f"{int((df_f['status'] != 'OK').sum())}")

st.plotly_chart(px.bar(df_f, x="scenario", y="latency_ms", color="node", barmode="group", title="Latencia por Nodo"), use_container_width=True)
st.plotly_chart(px.pie(df_f, names="status", hole=0.4, title="Distribución de Estados"), use_container_width=True)
st.dataframe(df_f, use_container_width=True)
