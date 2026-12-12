"""
🌰 Caju Analytics — custo, clima e tarifaço da castanha de caju (Brasil × Mundo)
Streamlit + Supabase (Postgres) · Plotly · HTML/CSS

Rodar localmente:  streamlit run app.py
"""
from __future__ import annotations

import datetime as dt
import warnings
from functools import partial

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st
from streamlit_option_menu import option_menu

import etl

warnings.filterwarnings("ignore")

st.set_page_config(page_title="Caju Analytics", page_icon="🌰", layout="wide",
                   initial_sidebar_state="expanded")

# =============================================================================
# 1. IDENTIDADE VISUAL (HTML + CSS)
# =============================================================================
TINTA, TINTA2, BORDA = "#1E2A26", "#5F6E68", "#E4DACB"
VERDE, VERDE_ESC, LARANJA = "#1F7A4D", "#143F2F", "#E07A2E"
CINZA_OUTROS = "#9AA5A0"
# Paleta categórica validada (CVD/contraste) — ordem fixa, nunca reciclada
CAT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
SEQ_VERDE = ["#EAF4EE", "#B7DCC4", "#73B78F", "#2F8A5C", "#145234"]
DIV_CHUVA = [[0, "#B5462F"], [0.5, "#F1F1F1"], [1, "#257de0"]]  # seco ← neutro → úmido
CORES_CENARIO = {"Base": "#5F6E68", "Clima": "#f47230", "Tarifaço": "#257de0", "Combinado": "#6a4ce2"}

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Fraunces:opsz,wght@9..144,600;9..144,700&display=swap');
:root{--verde:#1F7A4D;--verde-esc:#143F2F;--laranja:#E07A2E;--creme:#FBF7F0;--areia:#F3EADB;
      --tinta:#1E2A26;--tinta2:#5F6E68;--borda:#E4DACB;}
html, body, [class*="css"], .stMarkdown {font-family:'Inter',system-ui,sans-serif;}
.block-container{padding-top:1.1rem;padding-bottom:2.5rem;max-width:1500px;}
[data-testid="stSidebar"]{background:var(--creme);border-right:1px solid var(--borda);}
[data-testid="stSidebar"] .sb-titulo{font-family:'Fraunces',serif;font-size:1.35rem;color:var(--verde-esc);
      display:flex;gap:.4rem;align-items:center;margin:.2rem 0 .6rem;}
.hero{background:linear-gradient(115deg,var(--verde-esc) 0%,var(--verde) 65%,#3F8F63 100%);color:#fff;
      border-radius:18px;padding:20px 26px;margin-bottom:14px;position:relative;overflow:hidden;}
.hero:after{content:"";position:absolute;right:-60px;top:-70px;width:260px;height:260px;border-radius:50%;
      background:radial-gradient(circle,rgba(224,122,46,.55),transparent 68%);}
.hero h1{font-family:'Fraunces',serif;font-size:1.85rem;margin:0;color:#fff;line-height:1.15;}
.hero p{margin:.35rem 0 .2rem;opacity:.88;font-size:.95rem;max-width:900px;}
.hero .tag{display:inline-block;background:rgba(255,255,255,.15);padding:3px 11px;border-radius:999px;
      font-size:.74rem;margin:6px 6px 0 0;}
.kpi{background:#fff;border:1px solid var(--borda);border-radius:14px;padding:13px 16px;height:100%;
      box-shadow:0 1px 2px rgba(20,63,47,.05);transition:transform .15s ease;}
.kpi:hover{transform:translateY(-2px);box-shadow:0 6px 16px rgba(20,63,47,.08);}
.kpi .rot{font-size:.72rem;color:var(--tinta2);text-transform:uppercase;letter-spacing:.05em;font-weight:600;}
.kpi .val{font-size:1.32rem;font-weight:700;color:var(--tinta);margin-top:3px;line-height:1.2;}
.kpi .sub{font-size:.78rem;color:var(--tinta2);margin-top:3px;}
.pos{color:#0F7B3E;font-weight:600}.neg{color:#B42318;font-weight:600}
.secao{font-family:'Fraunces',serif;font-size:1.22rem;color:var(--verde-esc);margin:20px 0 6px;
      border-left:4px solid var(--laranja);padding-left:10px;}
.nota{background:var(--areia);border-radius:10px;padding:10px 14px;font-size:.85rem;color:var(--tinta);margin:6px 0 10px;}
.chips{margin:-4px 0 10px;}
.chip{display:inline-block;background:#fff;border:1px solid var(--borda);border-radius:999px;padding:2px 10px;
      margin:2px 4px 2px 0;font-size:.76rem;color:var(--tinta);}
.chip b{color:var(--verde);}
div[data-testid="stPlotlyChart"]{background:#fff;border:1px solid var(--borda);border-radius:14px;padding:4px 6px;}
div[data-testid="stTabs"] button[aria-selected="true"]{color:var(--verde-esc);}
.rodape{color:var(--tinta2);font-size:.75rem;margin-top:28px;border-top:1px solid var(--borda);padding-top:10px;}
</style>
""", unsafe_allow_html=True)


# =============================================================================
# 2. FORMATAÇÃO
# =============================================================================
def br(x, dec: int = 0) -> str:
    if x is None or (isinstance(x, (float, np.floating)) and not np.isfinite(x)):
        return "—"
    return f"{x:,.{dec}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def compacto(x, prefixo: str = "", dec: int = 1) -> str:
    if x is None or not np.isfinite(x):
        return "—"
    a = abs(x)
    for lim, suf in ((1e9, " bi"), (1e6, " mi"), (1e3, " mil")):
        if a >= lim:
            return f"{prefixo}{br(x / lim, dec)}{suf}"
    return f"{prefixo}{br(x, 0)}"


def var_pct(atual, anterior):
    try:
        return (atual / anterior - 1) if anterior and np.isfinite(anterior) and anterior != 0 else np.nan
    except Exception:
        return np.nan


def kpi(rotulo: str, valor: str, delta: float | None = None, sub: str = "", inverter: bool = False) -> str:
    d = ""
    if delta is not None and np.isfinite(delta):
        bom = (delta >= 0) != inverter
        d = f'<span class="{"pos" if bom else "neg"}">{"▲" if delta >= 0 else "▼"} {br(abs(delta) * 100, 1)}%</span> '
    return f'<div class="kpi"><div class="rot">{rotulo}</div><div class="val">{valor}</div><div class="sub">{d}{sub}</div></div>'


def linha_kpis(cards: list[str]):
    for col, html in zip(st.columns(len(cards)), cards):
        col.markdown(html, unsafe_allow_html=True)


def secao(txt: str):
    st.markdown(f'<div class="secao">{txt}</div>', unsafe_allow_html=True)


def nota(txt: str):
    st.markdown(f'<div class="nota">{txt}</div>', unsafe_allow_html=True)


def hero(titulo: str, sub: str, tags: list[str] = ()):
    t = "".join(f'<span class="tag">{x}</span>' for x in tags)
    st.markdown(f'<div class="hero"><h1>{titulo}</h1><p>{sub}</p>{t}</div>', unsafe_allow_html=True)


def estilo(fig: go.Figure, titulo: str | None = None, h: int = 360, legenda: bool = True) -> go.Figure:
    fig.update_layout(
        height=h, template="plotly_white", separators=",.",
        title=dict(text=titulo, x=0.01, font=dict(size=15, color=TINTA, family="Inter")) if titulo else None,
        margin=dict(l=8, r=8, t=48 if titulo else 18, b=8),
        font=dict(family="Inter, sans-serif", color=TINTA, size=12),
        legend=dict(orientation="h", yanchor="top", y=-0.2, x=0, title=None, font=dict(size=11)),
        showlegend=legenda, hovermode="x unified" if fig.data and fig.data[0].type in ("scatter",) else "closest",
        hoverlabel=dict(bgcolor="white", font_size=12, bordercolor=BORDA),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", barcornerradius=4, bargap=0.25,
    )
    if legenda:
        fig.update_layout(margin_b=64)
    fig.update_xaxes(showgrid=False, linecolor="#D6D6D6", tickfont=dict(color=TINTA2), title_font=dict(color=TINTA2))
    fig.update_yaxes(gridcolor="#EFEFEF", zeroline=False, tickfont=dict(color=TINTA2), title_font=dict(color=TINTA2))
    fig.update_traces(selector=dict(type="scatter", mode="lines"), line=dict(width=2))
    return fig


def mapa_cores(entidades_ordenadas: list[str]) -> dict:
    """Cor segue a ENTIDADE (ordem estável pelo total histórico), não o ranking filtrado."""
    m = {e: CAT[i] for i, e in enumerate(entidades_ordenadas[: len(CAT)])}
    m["Outros"] = CINZA_OUTROS
    return m


def dobrar_outros(df: pd.DataFrame, col: str, manter: list[str]) -> pd.DataFrame:
    df = df.copy()
    df[col] = np.where(df[col].isin(manter), df[col], "Outros")
    return df


# =============================================================================
# 3. DADOS (Supabase) + modo demonstração
# =============================================================================
def _conn():
    return st.connection("supabase", type="sql")


CONSULTAS = {
    "pam": "SELECT ano, cod_uf, uf, uf_nome, regiao, area_colhida_ha, qtd_t, rendimento_kg_ha, valor_mil_reais FROM pam_producao",
    "comex": "SELECT ano, mes, ncm, produto, uf, pais, fob_usd, kg_liquido FROM comex_exportacao",
    "fao": "SELECT dominio, iso3, pais, item_cod, item, elemento, unidade, ano, valor FROM fao_indicadores",
    "clima": "SELECT ano, mes, local, pais_iso3, uf, lat, lon, precip_mm, et0_mm, temp_media_c, temp_max_c FROM clima_mensal",
    "bcb": "SELECT data, serie, descricao, valor FROM indicadores_bcb",
    "tarifa": "SELECT inicio, fim, aliquota_caju_pct, aliquota_geral_brasil_pct, descricao, fonte FROM tarifa_eua ORDER BY inicio",
    "log": "SELECT fonte, executado_em, linhas, status, mensagem, duracao_s FROM etl_log ORDER BY executado_em DESC LIMIT 50",
}


@st.cache_data(ttl=3600, show_spinner="Carregando dados do Supabase…")
def carregar_banco() -> tuple[dict, str | None]:
    try:
        eng = _conn().engine
    except Exception as e:
        return {}, f"Sem conexão com o banco: {e}"
    out, erros = {}, []
    for k, sql in CONSULTAS.items():
        try:
            out[k] = pd.read_sql(sql, eng)
        except Exception as e:
            out[k] = pd.DataFrame()
            erros.append(f"{k}: {type(e).__name__}")
    return out, ("; ".join(erros) or None)


@st.cache_data(show_spinner=False)
def dados_demo() -> dict:
    """Dados sintéticos com formato idêntico ao banco — só para explorar o app antes da 1ª carga."""
    rng = np.random.default_rng(7)
    anos = range(2005, 2025)
    pesos = {"CE": .52, "PI": .17, "RN": .16, "MA": .04, "BA": .03, "PE": .02, "PB": .02, "PA": .015,
             "TO": .01, "MT": .005, "GO": .005, "AL": .005}
    pam = []
    for a in anos:
        seca = 0.45 if 2012 <= a <= 2016 else 1.0
        total = 230_000 * seca * (1 + 0.01 * (a - 2005)) * rng.normal(1, .06)
        for uf, p in pesos.items():
            q = total * p * rng.normal(1, .08)
            area = q / (rng.uniform(0.18, 0.32) * seca + 0.05)
            pam.append({"ano": a, "cod_uf": etl.SIGLA_PARA_COD[uf], "uf": uf, "uf_nome": etl.NOME_UF_POR_SIGLA[uf],
                        "regiao": etl.REGIAO_POR_UF[uf], "area_colhida_ha": area, "qtd_t": q,
                        "rendimento_kg_ha": q / area * 1000, "valor_mil_reais": q * rng.uniform(1.8, 4.5)})
    pam = pd.DataFrame(pam)

    paises = {"Estados Unidos": .38, "Países Baixos (Holanda)": .1, "Canadá": .1, "Argentina": .08,
              "Emirados Árabes Unidos": .06, "Alemanha": .05, "Itália": .05, "Chile": .04, "Líbano": .03}
    ufs_exp = {"CE": .78, "RN": .14, "PI": .08}
    meses = pd.date_range("2015-01-01", "2025-11-01", freq="MS")
    com = []
    for d in meses:
        saz = 1 + 0.25 * np.sin((d.month - 9) / 12 * 2 * np.pi)
        base = 1_300_000 * saz * (0.75 if 2016 <= d.year <= 2017 else 1) * rng.normal(1, .1)
        preco = 7.2 + 0.25 * (d.year - 2015) + rng.normal(0, .35)
        for pais, ps in paises.items():
            f = ps
            if pais == "Estados Unidos" and dt.date(2025, 8, 1) <= d.date() <= dt.date(2025, 11, 1):
                f *= 0.35
            for uf, pu in ufs_exp.items():
                for ncm, pn in (("08013200", .93), ("08013100", .07)):
                    kg = base * f * pu * pn * rng.normal(1, .15)
                    pr = preco if ncm == "08013200" else preco * .22
                    com.append({"ano": d.year, "mes": d.month, "ncm": ncm, "produto": etl.NCMS[ncm], "uf": uf,
                                "pais": pais, "kg_liquido": max(kg, 0), "fob_usd": max(kg, 0) * pr})
    com = pd.DataFrame(com)

    prod = {"CIV": ("Côte d'Ivoire", 600e3, .07), "IND": ("India", 700e3, .02), "VNM": ("Viet Nam", 300e3, .03),
            "KHM": ("Cambodia", 100e3, .12), "BRA": ("Brazil", 120e3, -.01), "NGA": ("Nigeria", 200e3, .01),
            "TZA": ("United Republic of Tanzania", 150e3, .04), "BEN": ("Benin", 120e3, .05),
            "GNB": ("Guinea-Bissau", 150e3, .02), "IDN": ("Indonesia", 130e3, .01)}
    fao = []
    for iso, (nome, p0, g) in prod.items():
        for a in range(2005, 2024):
            p = p0 * (1 + g) ** (a - 2005) * rng.normal(1, .07) * (0.6 if iso == "BRA" and 2012 <= a <= 2016 else 1)
            y = rng.uniform(300, 1200)
            exp_val = p * rng.uniform(.1, 1.6) * (1.2 if iso in ("VNM", "IND") else .5)
            fao += [
                {"dominio": "QCL", "iso3": iso, "pais": nome, "item_cod": "217", "item": "Cashew nuts, in shell",
                 "elemento": "Production", "unidade": "t", "ano": a, "valor": p},
                {"dominio": "QCL", "iso3": iso, "pais": nome, "item_cod": "217", "item": "Cashew nuts, in shell",
                 "elemento": "Area harvested", "unidade": "ha", "ano": a, "valor": p / y * 1000},
                {"dominio": "QCL", "iso3": iso, "pais": nome, "item_cod": "217", "item": "Cashew nuts, in shell",
                 "elemento": "Yield", "unidade": "kg/ha", "ano": a, "valor": y},
                {"dominio": "TCL", "iso3": iso, "pais": nome, "item_cod": "230", "item": "Cashew nuts, shelled",
                 "elemento": "Export value", "unidade": "1000 USD", "ano": a, "valor": exp_val},
                {"dominio": "TCL", "iso3": iso, "pais": nome, "item_cod": "230", "item": "Cashew nuts, shelled",
                 "elemento": "Export quantity", "unidade": "t", "ano": a, "valor": exp_val / rng.uniform(5.5, 8.5)},
                {"dominio": "PP", "iso3": iso, "pais": nome, "item_cod": "217", "item": "Cashew nuts, in shell",
                 "elemento": "Producer Price (USD/tonne)", "unidade": "USD", "ano": a,
                 "valor": rng.uniform(700, 1600) * (1 + .02 * (a - 2005))},
            ]
    fao = pd.DataFrame(fao)
    w = fao[fao["dominio"] == "QCL"].groupby(["elemento", "ano", "item_cod", "item", "unidade", "dominio"],
                                             as_index=False)["valor"].sum()
    w["valor"] = np.where(w["elemento"] == "Production", w["valor"] * 1.25, w["valor"])
    fao = pd.concat([fao, w.assign(iso3="WLD", pais="World")], ignore_index=True)

    cli = []
    for loc in etl.LOCAIS:
        chuva_anual = 1100 if loc["pais_iso3"] == "BRA" else 1400
        pico = 3 if loc["pais_iso3"] == "BRA" else 7
        for a in range(2005, 2026):
            fator = 0.55 if loc["pais_iso3"] == "BRA" and 2012 <= a <= 2016 else rng.normal(1, .15)
            for m in range(1, 13):
                if a == 2025 and m > 11:
                    continue
                pr = max(0, chuva_anual * fator * np.exp(-((m - pico) % 12 - 0) ** 2 / 6) / 3.6 * rng.normal(1, .3))
                cli.append({"ano": a, "mes": m, **{k: loc[k] for k in ("local", "pais_iso3", "uf", "lat", "lon")},
                            "precip_mm": pr, "et0_mm": rng.uniform(110, 170),
                            "temp_media_c": 27 + 1.5 * np.sin(m / 12 * 2 * np.pi) + .03 * (a - 2005),
                            "temp_max_c": 32 + 2 * np.sin(m / 12 * 2 * np.pi) + .03 * (a - 2005)})
    cli = pd.DataFrame(cli)

    datas = pd.date_range("2005-01-01", "2025-11-01", freq="MS")
    camb = 2.2 + np.cumsum(rng.normal(0.012, 0.06, len(datas)))
    camb = np.clip(camb, 1.6, 6.2)
    bcb = pd.concat([
        pd.DataFrame({"data": datas.date, "serie": 3698, "descricao": etl.SERIES_BCB[3698], "valor": camb}),
        pd.DataFrame({"data": datas.date, "serie": 433, "descricao": etl.SERIES_BCB[433],
                      "valor": rng.normal(.4, .3, len(datas))}),
    ])
    return {"pam": pam, "comex": com, "fao": fao, "clima": cli, "bcb": bcb,
            "tarifa": etl.coletar_tarifa(0, 0), "log": pd.DataFrame()}


def preparar(D: dict) -> dict:
    D = {k: (v.copy() if isinstance(v, pd.DataFrame) else v) for k, v in D.items()}
    for k in ("pam", "comex", "fao", "clima", "bcb", "tarifa", "log"):
        D.setdefault(k, pd.DataFrame())

    p = D["pam"]
    if not p.empty:
        for c in ("area_colhida_ha", "qtd_t", "rendimento_kg_ha", "valor_mil_reais"):
            p[c] = pd.to_numeric(p[c], errors="coerce")
        p["cod_str"] = p["cod_uf"].astype(int).astype(str)

    b = D["bcb"]
    cambio = pd.Series(dtype=float)
    if not b.empty:
        b["data"] = pd.to_datetime(b["data"])
        b["valor"] = pd.to_numeric(b["valor"], errors="coerce")
        cambio = b[b["serie"] == 3698].set_index("data")["valor"].sort_index()
        cambio.index = cambio.index.to_period("M").to_timestamp()
        cambio = cambio.groupby(level=0).mean()
    D["cambio"] = cambio

    c = D["comex"]
    if not c.empty:
        c["fob_usd"] = pd.to_numeric(c["fob_usd"], errors="coerce").fillna(0)
        c["kg_liquido"] = pd.to_numeric(c["kg_liquido"], errors="coerce").fillna(0)
        c["data"] = pd.to_datetime(dict(year=c["ano"], month=c["mes"], day=1))
        c["regiao"] = c["uf"].map(etl.REGIAO_POR_UF).fillna("Não declarada")
        tx = cambio.reindex(c["data"]).ffill().bfill().to_numpy() if not cambio.empty else np.full(len(c), np.nan)
        c["fob_brl"] = c["fob_usd"] * tx
        c["pais"] = c["pais"].fillna("Não declarado")

    f = D["fao"]
    if not f.empty:
        f["valor"] = pd.to_numeric(f["valor"], errors="coerce")
        f["ano"] = f["ano"].astype(int)

    cl = D["clima"]
    if not cl.empty:
        for col in ("precip_mm", "et0_mm", "temp_media_c", "temp_max_c"):
            cl[col] = pd.to_numeric(cl[col], errors="coerce")
        cl["data"] = pd.to_datetime(dict(year=cl["ano"], month=cl["mes"], day=1))
        cl["balanco_mm"] = cl["precip_mm"] - cl["et0_mm"]

    t = D["tarifa"]
    if not t.empty:
        t["inicio"] = pd.to_datetime(t["inicio"])
        t["fim"] = pd.to_datetime(t["fim"])
        t["aliquota_caju_pct"] = pd.to_numeric(t["aliquota_caju_pct"], errors="coerce")
        t["aliquota_geral_brasil_pct"] = pd.to_numeric(t["aliquota_geral_brasil_pct"], errors="coerce")
    return D


# =============================================================================
# 4. FILTROS GLOBAIS SINCRONIZADOS (session_state + cross-filter por clique)
# =============================================================================
def _valores_selecionados(chave_widget: str, campo_idx: int = 0) -> list:
    estado = st.session_state.get(chave_widget)
    if not estado:
        return []
    try:
        pontos = estado["selection"]["points"]
    except Exception:
        try:
            pontos = estado.selection.points
        except Exception:
            return []
    vals = []
    for p in pontos:
        cd = p.get("customdata")
        if isinstance(cd, (list, tuple)) and cd:
            vals.append(cd[campo_idx])
        elif cd is not None:
            vals.append(cd)
        else:
            vals.append(p.get("location") or p.get("x") or p.get("y"))
    return [v for v in dict.fromkeys(vals) if v is not None]


def cb_grafico(chave_widget: str, filtro: str, opcoes: list):
    """Callback: clique/seleção num gráfico vira filtro global (sincroniza todo o app)."""
    vals = [v for v in _valores_selecionados(chave_widget) if v in opcoes]
    if vals:
        st.session_state[filtro] = vals


def cb_tabela(chave_widget: str, filtro: str, valores_por_linha: list):
    try:
        linhas = st.session_state[chave_widget]["selection"]["rows"]
    except Exception:
        linhas = []
    if linhas:
        st.session_state[filtro] = [valores_por_linha[i] for i in linhas if i < len(valores_por_linha)]


FILTROS_PADRAO = {"f_regioes": [], "f_ufs": [], "f_produtos": [], "f_paises": [], "f_moeda": "US$",
                  "f_paises_mundo": [], "f_locais": []}


def limpar_filtros(anos_padrao):
    for k, v in FILTROS_PADRAO.items():
        st.session_state[k] = v
    st.session_state["f_anos"] = anos_padrao


def barra_lateral(D: dict) -> str:
    with st.sidebar:
        st.markdown('<div class="sb-titulo">🌰 Caju Analytics</div>', unsafe_allow_html=True)
        pagina = option_menu(
            None,
            ["Visão geral", "Brasil regional", "Mundo", "Clima", "Tarifaço", "Previsões & cenários",
             "Dados", "Atualizar dados"],
            icons=["speedometer2", "geo-alt", "globe-americas", "cloud-sun", "bank", "graph-up-arrow",
                   "table", "arrow-repeat"],
            key="menu", default_index=0,
            styles={
                "container": {"padding": "4px", "background-color": "#FFFFFF", "border-radius": "12px",
                              "border": f"1px solid {BORDA}"},
                "icon": {"color": LARANJA, "font-size": "15px"},
                "nav-link": {"font-size": "14px", "margin": "2px", "border-radius": "8px", "color": TINTA,
                             "--hover-color": "#F3EADB"},
                "nav-link-selected": {"background-color": VERDE, "color": "white", "font-weight": "600"},
            },
        )

        anos = sorted(set(D["pam"].get("ano", pd.Series(dtype=int)).tolist()
                          + D["comex"].get("ano", pd.Series(dtype=int)).tolist()
                          + D["fao"].get("ano", pd.Series(dtype=int)).tolist()))
        a_min, a_max = (min(anos), max(anos)) if anos else (2005, dt.date.today().year)
        padrao = (max(a_min, a_max - 14), a_max)
        for k, v in FILTROS_PADRAO.items():
            st.session_state.setdefault(k, v)
        st.session_state.setdefault("f_anos", padrao)
        lo, hi = st.session_state["f_anos"]
        st.session_state["f_anos"] = (max(a_min, min(lo, a_max)), min(a_max, max(hi, a_min)))

        st.markdown("##### 🎛️ Filtros globais")
        st.slider("Período (anos)", a_min, max(a_max, a_min + 1), key="f_anos")
        st.multiselect("Região", ["Nordeste", "Norte", "Centro-Oeste", "Sudeste", "Sul"], key="f_regioes",
                       placeholder="Todas")
        ufs_opc = [v[0] for v in etl.UFS.values()]
        st.multiselect("UF", ufs_opc, key="f_ufs", placeholder="Todas · clique no mapa/barras")
        st.multiselect("Produto (NCM)", list(etl.NCMS.values()), key="f_produtos", placeholder="Ambos")
        paises_opc = (D["comex"].groupby("pais")["fob_usd"].sum().sort_values(ascending=False).index.tolist()
                      if not D["comex"].empty else [])
        st.session_state["f_paises"] = [p for p in st.session_state["f_paises"] if p in paises_opc]
        st.multiselect("Destino das exportações", paises_opc, key="f_paises", placeholder="Todos")
        st.radio("Moeda (exportações)", ["US$", "R$"], key="f_moeda", horizontal=True)
        st.button("↺ Limpar filtros", on_click=limpar_filtros, args=(padrao,), width="stretch")
        st.caption("Clique em barras, mapas ou linhas de tabela para filtrar todas as páginas.")
    return pagina


def ufs_ativas() -> list[str] | None:
    ufs = set(st.session_state["f_ufs"]) if st.session_state["f_ufs"] else None
    regs = st.session_state["f_regioes"]
    if regs:
        por_reg = {u for u, r in etl.REGIAO_POR_UF.items() if r in regs}
        ufs = (ufs & por_reg) if ufs else por_reg
    return sorted(ufs) if ufs is not None else None


def chips_filtros():
    a0, a1 = st.session_state["f_anos"]
    partes = [f"<span class='chip'>Período <b>{a0}–{a1}</b></span>"]
    for rot, k in (("Região", "f_regioes"), ("UF", "f_ufs"), ("Produto", "f_produtos"), ("Destino", "f_paises")):
        if st.session_state[k]:
            v = ", ".join(map(str, st.session_state[k][:4])) + ("…" if len(st.session_state[k]) > 4 else "")
            partes.append(f"<span class='chip'>{rot} <b>{v}</b></span>")
    partes.append(f"<span class='chip'>Moeda <b>{st.session_state['f_moeda']}</b></span>")
    st.markdown(f"<div class='chips'>{''.join(partes)}</div>", unsafe_allow_html=True)


def f_pam(p: pd.DataFrame) -> pd.DataFrame:
    if p.empty:
        return p
    a0, a1 = st.session_state["f_anos"]
    p = p[p["ano"].between(a0, a1)]
    u = ufs_ativas()
    return p[p["uf"].isin(u)] if u is not None else p


def f_comex(c: pd.DataFrame, usar_paises: bool = True, usar_anos: bool = True) -> pd.DataFrame:
    if c.empty:
        return c
    if usar_anos:
        a0, a1 = st.session_state["f_anos"]
        c = c[c["ano"].between(a0, a1)]
    u = ufs_ativas()
    if u is not None:
        c = c[c["uf"].isin(u)]
    if st.session_state["f_produtos"]:
        c = c[c["produto"].isin(st.session_state["f_produtos"])]
    if usar_paises and st.session_state["f_paises"]:
        c = c[c["pais"].isin(st.session_state["f_paises"])]
    return c


def col_valor() -> tuple[str, str]:
    return ("fob_brl", "R$") if st.session_state["f_moeda"] == "R$" else ("fob_usd", "US$")


# =============================================================================
# 5. PREVISÃO (Holt-Winters amortecido, com fallback linear)
# =============================================================================
def prever(y, h: int, sazonal: int | None = 12):
    y = np.asarray(y, dtype=float)
    y = y[np.isfinite(y)]
    if len(y) < 4:
        return np.full(h, np.nan), np.full(h, np.nan), np.full(h, np.nan)
    try:
        from statsmodels.tsa.holtwinters import ExponentialSmoothing

        usa_saz = bool(sazonal) and len(y) >= 2 * sazonal + 2
        m = ExponentialSmoothing(y, trend="add", damped_trend=True,
                                 seasonal="add" if usa_saz else None,
                                 seasonal_periods=sazonal if usa_saz else None,
                                 initialization_method="estimated").fit()
        fc, resid = np.asarray(m.forecast(h)), y - np.asarray(m.fittedvalues)
    except Exception:
        t = np.arange(len(y))
        a, b = np.polyfit(t, y, 1)
        fc, resid = a * np.arange(len(y), len(y) + h) + b, y - (a * t + b)
    banda = 1.96 * np.nanstd(resid) * np.sqrt(np.arange(1, h + 1))
    fc = np.maximum(fc, 0)
    return fc, np.maximum(fc - banda, 0), fc + banda


def grafico_previsao(hist: pd.Series, fut_idx, fc, li, ls, titulo, eixo_y, cor=VERDE) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=list(fut_idx) + list(fut_idx)[::-1], y=list(ls) + list(li)[::-1], fill="toself",
                             fillcolor="rgba(224,122,46,.15)", line=dict(width=0), hoverinfo="skip",
                             name="Intervalo 95%"))
    hist = hist.iloc[-48:]  # janela recente para a previsão ficar legível
    fig.add_trace(go.Scatter(x=hist.index, y=hist.values, mode="lines", name="Histórico", line=dict(color=cor)))
    fig.add_trace(go.Scatter(x=fut_idx, y=fc, mode="lines", name="Previsão",
                             line=dict(color=LARANJA, dash="dash")))
    fig.update_yaxes(title=eixo_y)
    return estilo(fig, titulo)


# =============================================================================
# 6. PÁGINAS
# =============================================================================
def pagina_visao_geral(D):
    hero("Castanha de caju · Brasil × Mundo",
         "Produção, exportações, preços, clima e o efeito do tarifaço dos EUA — dados públicos (IBGE, MDIC, "
         "FAO, Open-Meteo e Banco Central) gravados no Supabase.",
         ["IBGE · PAM", "MDIC · Comex Stat", "FAOSTAT", "Open-Meteo ERA5", "BCB · SGS"])
    chips_filtros()
    p, c = f_pam(D["pam"]), f_comex(D["comex"])
    vcol, moeda = col_valor()

    cards = []
    if not p.empty:
        anual = p.groupby("ano")[["qtd_t", "valor_mil_reais"]].sum()
        u, ant = anual.iloc[-1], (anual.iloc[-2] if len(anual) > 1 else None)
        cards.append(kpi(f"Produção {anual.index[-1]}", f"{compacto(u['qtd_t'])} t",
                         var_pct(u["qtd_t"], ant["qtd_t"]) if ant is not None else None, "vs ano anterior"))
        cards.append(kpi("Valor da produção", compacto(u["valor_mil_reais"] * 1000, "R$ "),
                         var_pct(u["valor_mil_reais"], ant["valor_mil_reais"]) if ant is not None else None,
                         "IBGE/PAM"))
    if not c.empty:
        fim = c["data"].max()
        ult = c[c["data"] > fim - pd.DateOffset(months=12)]
        ant12 = c[(c["data"] <= fim - pd.DateOffset(months=12)) & (c["data"] > fim - pd.DateOffset(months=24))]
        cards.append(kpi("Exportações · 12 meses", compacto(ult[vcol].sum(), moeda + " "),
                         var_pct(ult[vcol].sum(), ant12[vcol].sum()), f"até {fim:%m/%Y}"))
        pr, pr0 = ult["fob_usd"].sum() / max(ult["kg_liquido"].sum(), 1), \
            ant12["fob_usd"].sum() / max(ant12["kg_liquido"].sum(), 1)
        cards.append(kpi("Preço médio exportado", f"US$ {br(pr, 2)}/kg", var_pct(pr, pr0), "FOB"))
        call = f_comex(D["comex"], usar_paises=False)
        ult_all = call[call["data"] > fim - pd.DateOffset(months=12)]
        sh = ult_all.loc[ult_all["pais"] == "Estados Unidos", "fob_usd"].sum() / max(ult_all["fob_usd"].sum(), 1)
        cards.append(kpi("Fatia dos EUA", f"{br(sh * 100, 1)}%", None, "das exportações (12m)"))
    f = D["fao"]
    if not f.empty:
        q = f[(f["elemento"] == "Production") & (f["item_cod"] == "217") & (f["iso3"].str.len() == 3)
              & (f["iso3"] != "WLD")]
        if not q.empty:
            a = q["ano"].max()
            r = q[q["ano"] == a].sort_values("valor", ascending=False).reset_index(drop=True)
            pos = r.index[r["iso3"] == "BRA"]
            mundo = f[(f["iso3"] == "WLD") & (f["elemento"] == "Production") & (f["ano"] == a)]["valor"].sum() \
                or r["valor"].sum()
            if len(pos):
                cards.append(kpi(f"Brasil no mundo {a}", f"{pos[0] + 1}º produtor",
                                 None, f"{br(r.loc[pos[0], 'valor'] / mundo * 100, 1)}% da produção"))
    if cards:
        linha_kpis(cards)
    else:
        st.info("Sem dados para os filtros atuais.")
        return

    secao("Exportações brasileiras")
    gran = st.segmented_control("Granularidade", ["Mensal", "Anual"], default="Mensal", key="vg_gran")
    if not c.empty:
        chave = "data" if gran != "Anual" else "ano"
        s = c.groupby(chave).agg(v=(vcol, "sum"), kg=("kg_liquido", "sum"), usd=("fob_usd", "sum")).reset_index()
        s["preco"] = s["usd"] / s["kg"].replace(0, np.nan)
        e, d = st.columns(2)
        fig = px.bar(s, x=chave, y="v", labels={"v": f"FOB ({moeda})", chave: ""}, color_discrete_sequence=[VERDE])
        fig.update_traces(hovertemplate=f"%{{x}}<br>{moeda} %{{y:,.0f}}<extra></extra>")
        e.plotly_chart(estilo(fig, f"Valor exportado ({moeda})", legenda=False), width="stretch")
        fig = px.line(s, x=chave, y="preco", labels={"preco": "US$/kg", chave: ""}, color_discrete_sequence=[LARANJA],
                      markers=gran == "Anual")
        fig.update_traces(hovertemplate="%{x}<br>US$ %{y:.2f}/kg<extra></extra>")
        d.plotly_chart(estilo(fig, "Preço médio FOB (US$/kg)", legenda=False), width="stretch")

    e, d = st.columns([1.2, 1])
    if not p.empty:
        anual = p.groupby("ano")[["qtd_t", "area_colhida_ha"]].sum().reset_index()
        anual["rend"] = anual["qtd_t"] / anual["area_colhida_ha"] * 1000
        fig = px.line(anual, x="ano", y="qtd_t", markers=True, labels={"qtd_t": "toneladas", "ano": ""},
                      color_discrete_sequence=[VERDE])
        fig.update_traces(hovertemplate="%{x}: %{y:,.0f} t<extra></extra>")
        e.plotly_chart(estilo(fig, "Produção brasileira (t) — IBGE/PAM", legenda=False), width="stretch")
    if not c.empty:
        dest = (f_comex(D["comex"], usar_paises=False).groupby("pais")[vcol].sum()
                .sort_values(ascending=False).head(10).reset_index())
        dest["cor"] = np.where(dest["pais"].isin(st.session_state["f_paises"]), LARANJA, VERDE)
        fig = go.Figure(go.Bar(x=dest[vcol], y=dest["pais"], orientation="h", marker_color=dest["cor"],
                               customdata=dest[["pais"]],
                               hovertemplate=f"%{{y}}<br>{moeda} %{{x:,.0f}}<extra></extra>"))
        fig.update_yaxes(autorange="reversed")
        d.plotly_chart(estilo(fig, "Top destinos · clique para filtrar", legenda=False), width="stretch",
                       key="g_destinos", on_select=partial(cb_grafico, "g_destinos", "f_paises",
                                                           D["comex"]["pais"].unique().tolist()),
                       selection_mode="points")


def pagina_brasil(D):
    hero("Brasil regional", "Onde se produz e de onde se exporta castanha de caju — por região e UF.",
         ["Clique no mapa ou nas barras para filtrar UFs"])
    chips_filtros()
    p = f_pam(D["pam"])
    if p.empty:
        st.info("Sem dados da PAM para os filtros atuais.")
        return
    metricas = {"qtd_t": "Quantidade produzida (t)", "area_colhida_ha": "Área colhida (ha)",
                "rendimento_kg_ha": "Rendimento (kg/ha)", "valor_mil_reais": "Valor da produção (mil R$)"}
    e, d = st.columns([2, 1])
    met = e.selectbox("Métrica", list(metricas), format_func=metricas.get, key="br_met")
    ano = d.selectbox("Ano do mapa", sorted(p["ano"].unique(), reverse=True), key="br_ano")
    agg = "mean" if met == "rendimento_kg_ha" else "sum"

    pa = p[p["ano"] == ano].groupby(["uf", "uf_nome", "cod_str", "regiao"], as_index=False)[met].agg(agg)
    pa = pa.sort_values(met, ascending=False)
    total = pa[met].sum()
    linha_kpis([
        kpi(f"Total {ano}" if agg == "sum" else f"Média {ano}", br(total if agg == "sum" else pa[met].mean(), 0),
            None, metricas[met]),
        kpi("Maior UF", pa.iloc[0]["uf_nome"], None, f"{br(pa.iloc[0][met] / total * 100, 1)}% do total"
            if agg == "sum" else br(pa.iloc[0][met])),
        kpi("Nordeste", f"{br(pa.loc[pa['regiao'] == 'Nordeste', met].sum() / total * 100, 1)}%" if agg == "sum"
            else "—", None, "participação"),
        kpi("UFs produtoras", str(int((pa[met] > 0).sum())), None, f"em {ano}"),
    ])

    e, d = st.columns([1.15, 1])
    gj = geo_ufs()
    opcoes_uf = [v[0] for v in etl.UFS.values()]
    if gj:
        fig = px.choropleth(pa, geojson=gj, locations="cod_str", featureidkey="properties.codarea", color=met,
                            color_continuous_scale=SEQ_VERDE, custom_data=["uf", "uf_nome"],
                            labels={met: metricas[met]})
        fig.update_geos(fitbounds="locations", visible=False, bgcolor="rgba(0,0,0,0)")
        fig.update_traces(marker_line_color="white", marker_line_width=1,
                          hovertemplate="%{customdata[1]}<br>%{z:,.0f}<extra></extra>")
        fig.update_layout(coloraxis_colorbar=dict(title=None, thickness=10))
        e.plotly_chart(estilo(fig, f"{metricas[met]} · {ano}", h=440), width="stretch", key="g_mapa_uf",
                       on_select=partial(cb_grafico, "g_mapa_uf", "f_ufs", opcoes_uf), selection_mode="points")
    else:
        e.warning("Malha do IBGE indisponível agora — veja o ranking ao lado.")
    pa["cor"] = np.where(pa["uf"].isin(st.session_state["f_ufs"]), LARANJA, VERDE)
    fig = go.Figure(go.Bar(x=pa[met], y=pa["uf"], orientation="h", marker_color=pa["cor"], customdata=pa[["uf"]],
                           hovertemplate="%{y}: %{x:,.0f}<extra></extra>"))
    fig.update_yaxes(autorange="reversed")
    d.plotly_chart(estilo(fig, "Ranking por UF · clique para filtrar", h=440, legenda=False),
                   width="stretch", key="g_rank_uf",
                   on_select=partial(cb_grafico, "g_rank_uf", "f_ufs", opcoes_uf), selection_mode="points")

    secao("Evolução regional")
    e, d = st.columns(2)
    reg = p.groupby(["ano", "regiao"], as_index=False)[met].agg(agg)
    ordem_reg = D["pam"].groupby("regiao")["qtd_t"].sum().sort_values(ascending=False).index.tolist()
    fig = px.line(reg, x="ano", y=met, color="regiao", markers=True, color_discrete_map=mapa_cores(ordem_reg),
                  category_orders={"regiao": ordem_reg}, labels={met: metricas[met], "ano": "", "regiao": ""})
    e.plotly_chart(estilo(fig, f"{metricas[met]} por região"), width="stretch")
    heat = p.pivot_table(index="uf", columns="ano", values=met, aggfunc=agg)
    heat = heat.loc[heat.sum(axis=1).sort_values(ascending=False).index[:12]]
    fig = px.imshow(heat, color_continuous_scale=SEQ_VERDE, aspect="auto", labels=dict(color=metricas[met], x="", y=""))
    fig.update_traces(hovertemplate="%{y} · %{x}<br>%{z:,.0f}<extra></extra>")
    d.plotly_chart(estilo(fig, "Mapa de calor UF × ano (top 12)"), width="stretch")

    c = f_comex(D["comex"])
    if not c.empty:
        vcol, moeda = col_valor()
        secao("Exportações por UF de origem")
        ordem_uf = D["comex"].groupby("uf")["fob_usd"].sum().sort_values(ascending=False).index.tolist()
        top = ordem_uf[:5]
        s = dobrar_outros(c, "uf", top).groupby([pd.Grouper(key="data", freq="QS"), "uf"], as_index=False)[vcol].sum()
        fig = px.line(s, x="data", y=vcol, color="uf", color_discrete_map=mapa_cores(top),
                      category_orders={"uf": top + ["Outros"]}, labels={vcol: f"FOB ({moeda})", "data": "", "uf": ""})
        st.plotly_chart(estilo(fig, f"Exportações trimestrais por UF ({moeda})"), width="stretch")

    secao("Tabela por UF · selecione linhas para filtrar")
    tab = (p.groupby(["uf", "uf_nome", "regiao"], as_index=False)
           .agg(qtd_t=("qtd_t", "sum"), area_ha=("area_colhida_ha", "sum"), valor_mil=("valor_mil_reais", "sum"))
           .sort_values("qtd_t", ascending=False).reset_index(drop=True))
    tab["rend_kg_ha"] = tab["qtd_t"] / tab["area_ha"].replace(0, np.nan) * 1000
    tab["preco_r_kg"] = tab["valor_mil"] / tab["qtd_t"].replace(0, np.nan)
    tab["part"] = tab["qtd_t"] / tab["qtd_t"].sum()
    st.dataframe(
        tab, hide_index=True, width="stretch", key="t_ufs", selection_mode="multi-row",
        on_select=partial(cb_tabela, "t_ufs", "f_ufs", tab["uf"].tolist()),
        column_config={
            "uf": "UF", "uf_nome": "Estado", "regiao": "Região",
            "qtd_t": st.column_config.NumberColumn("Produção (t)", format="localized"),
            "area_ha": st.column_config.NumberColumn("Área (ha)", format="localized"),
            "valor_mil": st.column_config.NumberColumn("Valor (mil R$)", format="localized"),
            "rend_kg_ha": st.column_config.NumberColumn("Rendimento (kg/ha)", format="%.0f"),
            "preco_r_kg": st.column_config.NumberColumn("Preço ao produtor (R$/kg)", format="%.2f"),
            "part": st.column_config.ProgressColumn("Participação", format="percent", min_value=0, max_value=1),
        })


@st.cache_data(ttl=86400, show_spinner=False)
def geo_ufs():
    try:
        r = requests.get("https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR",
                         params={"formato": "application/vnd.geo+json", "intrarregiao": "UF", "qualidade": "minima"},
                         timeout=30)
        r.raise_for_status()
        return r.json()
    except Exception:
        return None


def pagina_mundo(D):
    hero("Mercado mundial", "Quem produz, quem exporta e quanto vale a castanha no mundo (FAOSTAT).",
         ["Castanha com casca · item 217", "Amêndoa · item 230"])
    f = D["fao"]
    if f.empty:
        st.info("Sem dados da FAO ainda. Rode a carga 'fao'.")
        return
    a0, a1 = st.session_state["f_anos"]
    f = f[f["ano"].between(a0, a1)]
    paises = f[(f["iso3"].str.len() == 3) & (f["iso3"] != "WLD")]
    elem_opc = {"Production": "Produção (t)", "Area harvested": "Área colhida (ha)", "Yield": "Rendimento"}
    e, d = st.columns([2, 1])
    el = e.selectbox("Indicador", list(elem_opc), format_func=elem_opc.get, key="mu_el")
    qcl = paises[(paises["dominio"] == "QCL") & (paises["elemento"] == el)]
    if qcl.empty:
        st.info("Sem dados para o período.")
        return
    ano = d.selectbox("Ano", sorted(qcl["ano"].unique(), reverse=True), key="mu_ano")
    qa = qcl[qcl["ano"] == ano].sort_values("valor", ascending=False)

    prod = paises[(paises["dominio"] == "QCL") & (paises["elemento"] == "Production")]
    ordem_hist = D["fao"].query("elemento == 'Production' and dominio == 'QCL'").groupby("pais")["valor"].sum() \
        .sort_values(ascending=False).index.tolist()
    ordem_hist = [x for x in ordem_hist if x != "World"]
    mundo_t = prod.groupby("ano")["valor"].sum()
    bra = prod[prod["iso3"] == "BRA"].set_index("ano")["valor"]
    linha_kpis([
        kpi(f"Produção mundial {ano}", f"{compacto(mundo_t.get(ano, np.nan))} t",
            var_pct(mundo_t.get(ano, np.nan), mundo_t.get(ano - 1, np.nan)), "soma dos países"),
        kpi("Maior produtor", qa.iloc[0]["pais"], None, f"{compacto(qa.iloc[0]['valor'])} ({elem_opc[el]})"),
        kpi("Brasil", f"{br(bra.get(ano, np.nan) / mundo_t.get(ano, np.nan) * 100, 1)}%",
            var_pct(bra.get(ano, np.nan), bra.get(ano - 1, np.nan)), "da produção mundial"),
        kpi("Países com dados", str(qa["iso3"].nunique()), None, f"em {ano}"),
    ])

    e, d = st.columns([1.4, 1])
    fig = px.choropleth(qa, locations="iso3", color="valor", hover_name="pais", custom_data=["pais"],
                        color_continuous_scale=SEQ_VERDE, labels={"valor": elem_opc[el]})
    fig.update_geos(showframe=False, showcoastlines=False, projection_type="natural earth", bgcolor="rgba(0,0,0,0)",
                    landcolor="#F4F1EC", showland=True)
    fig.update_layout(coloraxis_colorbar=dict(title=None, thickness=10))
    opc_paises = paises["pais"].dropna().unique().tolist()
    e.plotly_chart(estilo(fig, f"{elem_opc[el]} · {ano}", h=430), width="stretch", key="g_mapa_mundo",
                   on_select=partial(cb_grafico, "g_mapa_mundo", "f_paises_mundo", opc_paises),
                   selection_mode="points")
    top = qa.head(12).copy()
    top["cor"] = np.where(top["pais"].isin(st.session_state["f_paises_mundo"]), LARANJA,
                          np.where(top["iso3"] == "BRA", "#2F8A5C", VERDE))
    fig = go.Figure(go.Bar(x=top["valor"], y=top["pais"], orientation="h", marker_color=top["cor"],
                           customdata=top[["pais"]], hovertemplate="%{y}: %{x:,.0f}<extra></extra>"))
    fig.update_yaxes(autorange="reversed")
    d.plotly_chart(estilo(fig, "Top 12 · clique para comparar", h=430, legenda=False), width="stretch",
                   key="g_top_mundo",
                   on_select=partial(cb_grafico, "g_top_mundo", "f_paises_mundo", opc_paises), selection_mode="points")

    st.session_state["f_paises_mundo"] = [x for x in st.session_state["f_paises_mundo"] if x in opc_paises]
    st.multiselect("Países para comparar (até 8)", opc_paises, key="f_paises_mundo", max_selections=8,
                   placeholder="Padrão: 5 maiores + Brasil")
    sel = st.session_state["f_paises_mundo"] or list(dict.fromkeys(qa["pais"].head(5).tolist() + ["Brazil"]))
    cores = mapa_cores([x for x in ordem_hist if x in sel] + [x for x in sel if x not in ordem_hist])

    secao("Evolução e preços")
    e, d = st.columns(2)
    ev = qcl[qcl["pais"].isin(sel)]
    fig = px.line(ev, x="ano", y="valor", color="pais", markers=True, color_discrete_map=cores,
                  labels={"valor": elem_opc[el], "ano": "", "pais": ""})
    e.plotly_chart(estilo(fig, f"{elem_opc[el]} — países selecionados"), width="stretch")
    share = (bra / mundo_t * 100).dropna().reset_index()
    share.columns = ["ano", "pct"]
    fig = px.area(share, x="ano", y="pct", labels={"pct": "% da produção mundial", "ano": ""},
                  color_discrete_sequence=[VERDE])
    fig.update_traces(hovertemplate="%{x}: %{y:.1f}%<extra></extra>")
    d.plotly_chart(estilo(fig, "Participação do Brasil na produção mundial", legenda=False), width="stretch")

    tcl = paises[(paises["dominio"] == "TCL") & (paises["item_cod"] == "230")]
    pp = paises[(paises["dominio"] == "PP") & paises["elemento"].str.contains("USD", na=False)]
    e, d = st.columns(2)
    if not tcl.empty:
        v = tcl[tcl["elemento"] == "Export value"].pivot_table(index=["pais", "ano"], values="valor").rename(
            columns={"valor": "v"})
        q = tcl[tcl["elemento"] == "Export quantity"].pivot_table(index=["pais", "ano"], values="valor").rename(
            columns={"valor": "q"})
        uv = v.join(q, how="inner").reset_index()
        uv["usd_kg"] = uv["v"] * 1000 / (uv["q"] * 1000).replace(0, np.nan)
        uv = uv[uv["pais"].isin(sel)]
        fig = px.line(uv, x="ano", y="usd_kg", color="pais", markers=True, color_discrete_map=cores,
                      labels={"usd_kg": "US$/kg", "ano": "", "pais": ""})
        e.plotly_chart(estilo(fig, "Preço de exportação da amêndoa (US$/kg)"), width="stretch")
    if not pp.empty:
        fig = px.line(pp[pp["pais"].isin(sel)], x="ano", y="valor", color="pais", markers=True,
                      color_discrete_map=cores, labels={"valor": "US$/t", "ano": "", "pais": ""})
        d.plotly_chart(estilo(fig, "Preço ao produtor — castanha com casca (US$/t)"), width="stretch")

    if not tcl.empty:
        secao(f"Maiores exportadores de amêndoa · {tcl['ano'].max()}")
        ex = tcl[(tcl["elemento"] == "Export value") & (tcl["ano"] == tcl["ano"].max())] \
            .sort_values("valor", ascending=False).head(15)[["pais", "valor"]].reset_index(drop=True)
        ex["part"] = ex["valor"] / ex["valor"].sum()
        st.dataframe(ex, hide_index=True, width="stretch", column_config={
            "pais": "País", "valor": st.column_config.NumberColumn("Exportação (mil US$)", format="localized"),
            "part": st.column_config.ProgressColumn("Fatia (top 15)", format="percent", min_value=0, max_value=1)})


def _clima_anual(cl: pd.DataFrame) -> pd.DataFrame:
    return cl.groupby(["local", "pais_iso3", "uf", "ano"], dropna=False).agg(
        precip=("precip_mm", "sum"), meses=("mes", "nunique"), tmax=("temp_max_c", "mean")).reset_index() \
        .query("meses == 12")


def elasticidade_clima(D) -> tuple[float, float, int, pd.DataFrame]:
    """ln(rendimento) ~ ln(chuva) por UF — β = % de variação do rendimento para 1% a mais de chuva."""
    cl, p = D["clima"], D["pam"]
    if cl.empty or p.empty:
        return np.nan, np.nan, 0, pd.DataFrame()
    ca = _clima_anual(cl[cl["pais_iso3"] == "BRA"]).groupby(["uf", "ano"], as_index=False)["precip"].mean()
    m = ca.merge(p[["uf", "ano", "rendimento_kg_ha"]], on=["uf", "ano"]).dropna()
    m = m[(m["precip"] > 0) & (m["rendimento_kg_ha"] > 0)]
    if len(m) < 8:
        return np.nan, np.nan, len(m), m
    # remove efeito fixo por UF (desvio da média da UF)
    m["lx"] = np.log(m["precip"]) - m.groupby("uf")["precip"].transform(lambda s: np.log(s).mean())
    m["ly"] = np.log(m["rendimento_kg_ha"]) - m.groupby("uf")["rendimento_kg_ha"].transform(lambda s: np.log(s).mean())
    beta, _ = np.polyfit(m["lx"], m["ly"], 1)
    r2 = np.corrcoef(m["lx"], m["ly"])[0, 1] ** 2
    return float(beta), float(r2), len(m), m


def pagina_clima(D):
    hero("Clima nos polos produtores", "Chuva, evapotranspiração e calor (ERA5/Open-Meteo) e o impacto no "
         "rendimento dos cajueirais.", ["Anomalia = desvio da média histórica do mês"])
    cl = D["clima"]
    if cl.empty:
        st.info("Sem dados de clima ainda. Rode a carga 'clima'.")
        return
    a0, a1 = st.session_state["f_anos"]
    locais = cl["local"].unique().tolist()
    padrao = [x for x in locais if x.endswith(("(CE)", "(RN)", "(PI)"))][:3] or locais[:3]
    st.session_state["f_locais"] = [x for x in st.session_state["f_locais"] if x in locais] or padrao
    e, d = st.columns([3, 1])
    e.multiselect("Locais monitorados (até 8)", locais, key="f_locais", max_selections=8)
    var = d.selectbox("Variável", ["precip_mm", "balanco_mm", "temp_max_c"], key="cl_var",
                      format_func={"precip_mm": "Chuva (mm)", "balanco_mm": "Balanço hídrico (chuva − ET0)",
                                   "temp_max_c": "Temperatura máx. (°C)"}.get)
    sel = st.session_state["f_locais"]
    base = cl[cl["local"].isin(sel)].copy()
    clim = base.groupby(["local", "mes"])[var].transform("mean")
    base["anom"] = base[var] - clim
    base["anom_pct"] = np.where(clim.abs() > 1, base["anom"] / clim.abs() * 100, np.nan)
    per = base[base["ano"].between(a0, a1)]
    cores = mapa_cores([x for x in locais if x in sel])

    ult = per[per["data"] > per["data"].max() - pd.DateOffset(months=12)]
    cards = []
    for loc in sel[:4]:
        u = ult[ult["local"] == loc]
        hist = base[base["local"] == loc].groupby("ano")[var].sum() if var != "temp_max_c" else \
            base[base["local"] == loc].groupby("ano")[var].mean()
        v = u[var].sum() if var != "temp_max_c" else u[var].mean()
        cards.append(kpi(loc, br(v, 1 if var == "temp_max_c" else 0), var_pct(v, hist.mean()),
                         "últ. 12 meses vs média"))
    linha_kpis(cards)

    secao("Anomalias mensais")
    loc1 = st.selectbox("Local em destaque", sel, key="cl_loc1")
    s = per[per["local"] == loc1]
    fig = go.Figure(go.Bar(x=s["data"], y=s["anom"], marker=dict(color=s["anom"], colorscale=DIV_CHUVA, cmid=0,
                                                                 showscale=False),
                           hovertemplate="%{x|%m/%Y}<br>anomalia: %{y:,.1f}<extra></extra>"))
    st.plotly_chart(estilo(fig, f"Anomalia mensal · {loc1}", h=300, legenda=False), width="stretch")

    e, d = st.columns(2)
    hm = s.pivot_table(index="ano", columns="mes", values="anom_pct")
    fig = px.imshow(hm, color_continuous_scale=DIV_CHUVA, zmin=-100, zmax=100, aspect="auto",
                    labels=dict(color="% vs média", x="mês", y=""))
    fig.update_traces(hovertemplate="%{y} · mês %{x}<br>%{z:.0f}%<extra></extra>")
    e.plotly_chart(estilo(fig, "Mapa de calor da anomalia (%)"), width="stretch")
    anos_disp = sorted(s["ano"].unique(), reverse=True)
    ano_ref = d.selectbox("Comparar ano", anos_disp, key="cl_ano") if anos_disp else None
    if ano_ref:
        comp = pd.concat([
            base[base["local"] == loc1].groupby("mes")[var].mean().rename("Média histórica"),
            s[s["ano"] == ano_ref].set_index("mes")[var].rename(str(ano_ref)),
        ], axis=1).reset_index().melt(id_vars="mes", var_name="série", value_name="v")
        fig = px.bar(comp, x="mes", y="v", color="série", barmode="group",
                     color_discrete_map={"Média histórica": CINZA_OUTROS, str(ano_ref): CAT[0]},
                     labels={"v": "", "mes": "mês", "série": ""})
        d.plotly_chart(estilo(fig, f"{ano_ref} × média histórica"), width="stretch")

    anual = _clima_anual(per)
    anual = anual[anual["local"].isin(sel)]
    fig = px.line(anual, x="ano", y="tmax", color="local", markers=True, color_discrete_map=cores,
                  labels={"tmax": "°C", "ano": "", "local": ""})
    st.plotly_chart(estilo(fig, "Temperatura máxima média anual"), width="stretch")

    secao("Clima × rendimento (Brasil)")
    beta, r2, n, m = elasticidade_clima(D)
    if np.isfinite(beta):
        st.session_state["beta_clima"] = round(beta, 2)
        e, d = st.columns([1.4, 1])
        fig = px.scatter(m, x="lx", y="ly", color="uf", trendline="ols", trendline_scope="overall",
                         trendline_color_override=TINTA, color_discrete_map=mapa_cores(sorted(m["uf"].unique())),
                         hover_data={"ano": True, "precip": ":,.0f", "rendimento_kg_ha": ":,.0f"},
                         labels={"lx": "chuva anual (desvio log vs média da UF)",
                                 "ly": "rendimento (desvio log)", "uf": ""})
        fig.update_traces(marker=dict(size=9, line=dict(width=2, color="white")), selector=dict(mode="markers"))
        e.plotly_chart(estilo(fig, "Anos mais secos → rendimento menor?"), width="stretch")
        with d:
            linha_kpis([kpi("Elasticidade chuva→rendimento", br(beta, 2), None, f"R² = {br(r2, 2)} · n = {n}")])
            nota(f"Interpretação: cada <b>10% a menos de chuva</b> no ano está associado a "
                 f"<b>{br(abs(beta) * 10, 1)}% {'menos' if beta > 0 else 'mais'}</b> rendimento por hectare "
                 f"(efeito fixo por UF). Esse β alimenta o cenário climático em <b>Previsões & cenários</b>. "
                 f"Correlação não é causalidade — pragas, idade dos pomares e preço também pesam.")
    else:
        nota("Dados insuficientes para estimar a elasticidade chuva → rendimento (carregue 'pam' e 'clima').")


def periodos_tarifa(t: pd.DataFrame) -> pd.DataFrame:
    if t.empty:
        return t
    t = t.sort_values("inicio").copy()
    t["fim_ef"] = t["fim"].fillna(pd.Timestamp(dt.date.today()))
    return t


def pagina_tarifaco(D):
    hero("Tarifaço dos EUA", "Como as tarifas americanas afetaram o embarque de castanha de caju brasileira — "
         "volumes, preços, desvio de mercado e perda estimada.", ["EUA: principal destino da amêndoa brasileira"])
    chips_filtros()
    t = periodos_tarifa(D["tarifa"])
    c = f_comex(D["comex"], usar_paises=False, usar_anos=False)
    vcol, moeda = col_valor()
    if c.empty or t.empty:
        st.info("Carregue 'comex' e 'tarifa' para esta análise.")
        return
    atual = t.iloc[-1]
    nota(f"<b>Situação vigente</b> (desde {atual['inicio']:%d/%m/%Y}): castanha de caju paga "
         f"<b>{br(atual['aliquota_caju_pct'], 0)}%</b> adicional; a tarifa geral sobre o Brasil é "
         f"<b>{br(atual['aliquota_geral_brasil_pct'], 0)}%</b>. {atual['descricao']}. "
         "A tabela <code>tarifa_eua</code> é de referência — confira as ordens oficiais e edite no Supabase.")

    e, d = st.columns([1, 1.6])
    tt = pd.concat([t, t.tail(1).assign(inicio=t["fim_ef"].iloc[-1])])
    tl = tt.melt(id_vars="inicio", value_vars=["aliquota_caju_pct", "aliquota_geral_brasil_pct"],
                 var_name="s", value_name="pct")
    tl["s"] = tl["s"].map({"aliquota_caju_pct": "Castanha de caju", "aliquota_geral_brasil_pct": "Geral Brasil"})
    tl = tl.sort_values("s", ascending=False, kind="stable")  # caju desenhada por cima
    tl = tl[tl["inicio"] >= "2024-07-01"]
    fig = px.line(tl, x="inicio", y="pct", color="s", line_shape="hv",
                  color_discrete_map={"Castanha de caju": LARANJA, "Geral Brasil": CAT[0]},
                  labels={"pct": "% adicional", "inicio": "", "s": ""},
                  category_orders={"s": ["Geral Brasil", "Castanha de caju"]})
    fig.update_traces(selector=dict(name="Geral Brasil"), line=dict(dash="dot"))
    e.plotly_chart(estilo(fig, "Linha do tempo das tarifas"), width="stretch")

    us = c[c["pais"] == "Estados Unidos"].groupby("data").agg(v=(vcol, "sum"), kg=("kg_liquido", "sum"),
                                                             usd=("fob_usd", "sum"))
    tot = c.groupby("data").agg(vt=(vcol, "sum"))
    m = tot.join(us, how="left").fillna(0)
    m["share"] = m["v"] / m["vt"].replace(0, np.nan) * 100
    m = m[m.index >= "2022-01-01"]
    fig = go.Figure(go.Bar(x=m.index, y=m["v"], marker_color=VERDE, name="EUA",
                           hovertemplate=f"%{{x|%m/%Y}}<br>{moeda} %{{y:,.0f}}<extra></extra>"))
    for _, r in t[t["aliquota_caju_pct"] > 0].iterrows():
        fig.add_vrect(x0=r["inicio"], x1=r["fim_ef"], fillcolor=LARANJA, opacity=0.12, line_width=0,
                      annotation_text=f"{br(r['aliquota_caju_pct'], 0)}%", annotation_position="top left",
                      annotation_font_color=TINTA2)
    d.plotly_chart(estilo(fig, f"Exportações para os EUA ({moeda}) · faixas = tarifa em vigor", legenda=False),
                   width="stretch")

    fig = px.line(m.reset_index(), x="data", y="share", labels={"share": "% do valor exportado", "data": ""},
                  color_discrete_sequence=[CAT[0]])
    for _, r in t[t["aliquota_caju_pct"] > 0].iterrows():
        fig.add_vrect(x0=r["inicio"], x1=r["fim_ef"], fillcolor=LARANJA, opacity=0.12, line_width=0)
    st.plotly_chart(estilo(fig, "Fatia dos EUA nas exportações brasileiras", h=300, legenda=False),
                    width="stretch")

    # ---- comparação por período
    secao("Antes, durante e depois")
    fases = []
    for _, r in t[t["inicio"] >= "2025-01-01"].iterrows():
        fases.append((r["descricao"][:48], r["inicio"], r["fim_ef"], r["aliquota_caju_pct"]))
    primeiro = t[t["inicio"] >= "2025-01-01"]["inicio"].min()
    if pd.notna(primeiro):
        fases.insert(0, ("12 meses antes (referência)", primeiro - pd.DateOffset(months=12),
                         primeiro - pd.DateOffset(days=1), 0.0))
    linhas = []
    for nome, i, f_, aliq in fases:
        j = c[(c["data"] >= i.to_period("M").to_timestamp()) & (c["data"] <= f_)]
        meses = max(j["data"].nunique(), 1)
        ju, jo = j[j["pais"] == "Estados Unidos"], j[j["pais"] != "Estados Unidos"]
        linhas.append({"Fase": nome, "Tarifa caju (%)": aliq, "Meses": j["data"].nunique(),
                       f"EUA/mês ({moeda})": ju[vcol].sum() / meses,
                       "EUA t/mês": ju["kg_liquido"].sum() / meses / 1000,
                       "US$/kg EUA": ju["fob_usd"].sum() / max(ju["kg_liquido"].sum(), 1),
                       f"Outros destinos/mês ({moeda})": jo[vcol].sum() / meses,
                       "US$/kg outros": jo["fob_usd"].sum() / max(jo["kg_liquido"].sum(), 1)})
    tab = pd.DataFrame(linhas)
    st.dataframe(tab, hide_index=True, width="stretch", column_config={
        k: st.column_config.NumberColumn(k, format="localized") for k in tab.columns if k not in ("Fase",)} |
        {"US$/kg EUA": st.column_config.NumberColumn(format="%.2f"),
         "US$/kg outros": st.column_config.NumberColumn(format="%.2f")})

    # ---- perda estimada (contrafactual sazonal)
    secao("Perda estimada nas vendas aos EUA")
    nota("Contrafactual = média do mesmo mês nos 3 anos anteriores × tendência dos 12 meses pré-tarifa. "
         "Perda = contrafactual − realizado, apenas nos meses com tarifa sobre a castanha.")
    us_uf = c[c["pais"] == "Estados Unidos"].groupby(["uf", "data"])[vcol].sum().unstack(0).fillna(0)
    tarifados = [d_ for d_ in us_uf.index
                 if any((d_ >= r["inicio"].to_period("M").to_timestamp()) and (d_ <= r["fim_ef"])
                        for _, r in t[t["aliquota_caju_pct"] > 0].iterrows())]
    if not tarifados:
        st.info("Nenhum mês tarifado no período com dados.")
        return
    ini_tar = min(tarifados)
    pre = us_uf[(us_uf.index < ini_tar) & (us_uf.index >= ini_tar - pd.DateOffset(months=12))].sum()
    pre_ant = us_uf[(us_uf.index < ini_tar - pd.DateOffset(months=12))
                    & (us_uf.index >= ini_tar - pd.DateOffset(months=24))].sum()
    tend = (pre / pre_ant.replace(0, np.nan)).clip(0.5, 1.5).fillna(1)
    reg = []
    for d_ in tarifados:
        hist = us_uf[us_uf.index.isin([d_ - pd.DateOffset(years=k) for k in (1, 2, 3)])].mean()
        cf = hist * tend
        for uf in us_uf.columns:
            reg.append({"data": d_, "uf": uf, "contrafactual": cf[uf], "realizado": us_uf.loc[d_, uf]})
    perdas = pd.DataFrame(reg)
    perdas["perda"] = perdas["contrafactual"] - perdas["realizado"]
    tot_p = perdas["perda"].sum()
    mens = perdas.groupby("data")[["contrafactual", "realizado", "perda"]].sum().reset_index()
    linha_kpis([
        kpi("Perda estimada", compacto(tot_p, moeda + " "), None, f"{len(tarifados)} meses tarifados"),
        kpi("Queda vs contrafactual", f"{br(tot_p / max(mens['contrafactual'].sum(), 1) * 100, 1)}%", None,
            "vendas aos EUA"),
        kpi("Mês mais afetado", f"{mens.loc[mens['perda'].idxmax(), 'data']:%m/%Y}", None,
            compacto(mens["perda"].max(), moeda + " ")),
    ])
    e, d = st.columns([1.4, 1])
    mm = mens.melt(id_vars="data", value_vars=["contrafactual", "realizado"], var_name="s", value_name="v")
    mm["s"] = mm["s"].map({"contrafactual": "Sem tarifa (estimado)", "realizado": "Realizado"})
    fig = px.bar(mm, x="data", y="v", color="s", barmode="group",
                 color_discrete_map={"Sem tarifa (estimado)": CINZA_OUTROS, "Realizado": CAT[0]},
                 labels={"v": moeda, "data": "", "s": ""})
    e.plotly_chart(estilo(fig, "Realizado × contrafactual (EUA)"), width="stretch")
    pu = perdas.groupby("uf", as_index=False)["perda"].sum().sort_values("perda", ascending=False)
    pu = pu[pu["perda"].abs() > 0]
    fig = go.Figure(go.Bar(x=pu["perda"], y=pu["uf"], orientation="h", marker_color=LARANJA, customdata=pu[["uf"]],
                           hovertemplate=f"%{{y}}: {moeda} %{{x:,.0f}}<extra></extra>"))
    fig.update_yaxes(autorange="reversed")
    d.plotly_chart(estilo(fig, "Perda por UF de origem · clique filtra", legenda=False), width="stretch",
                   key="g_perda_uf", on_select=partial(cb_grafico, "g_perda_uf", "f_ufs",
                                                       [v[0] for v in etl.UFS.values()]),
                   selection_mode="points")


def pagina_previsoes(D):
    hero("Previsões & cenários", "Projeção de volumes e preços de exportação e simulação de prejuízos: "
         "choque climático, tarifaço e os dois juntos.", ["Holt-Winters amortecido", "Intervalo de 95%"])
    chips_filtros()
    c = f_comex(D["comex"])
    vcol, moeda = col_valor()
    if c.empty or c["data"].nunique() < 18:
        st.info("São necessários pelo menos 18 meses de exportações (com os filtros atuais) para prever.")
        return
    mens = c.groupby("data").agg(kg=("kg_liquido", "sum"), usd=("fob_usd", "sum")).asfreq("MS").fillna(0)
    mens["preco"] = mens["usd"] / mens["kg"].replace(0, np.nan)
    mens["preco"] = mens["preco"].interpolate().bfill()

    e, d = st.columns([1, 3])
    h = e.slider("Horizonte (meses)", 6, 36, 18, key="pv_h")
    fut = pd.date_range(mens.index[-1] + pd.offsets.MonthBegin(1), periods=h, freq="MS")
    kg_fc, kg_li, kg_ls = prever(mens["kg"], h)
    pr_fc, pr_li, pr_ls = prever(mens["preco"], h)
    e1, e2 = d.columns(2)
    e1.plotly_chart(grafico_previsao(mens["kg"] / 1000, fut, kg_fc / 1000, kg_li / 1000, kg_ls / 1000,
                                     "Volume exportado (t/mês)", "t"), width="stretch")
    e2.plotly_chart(grafico_previsao(mens["preco"], fut, pr_fc, pr_li, pr_ls, "Preço FOB (US$/kg)", "US$/kg",
                                     cor=CAT[0]), width="stretch")

    secao("Parâmetros dos cenários")
    beta_padrao = float(st.session_state.get("beta_clima", np.nan))
    if not np.isfinite(beta_padrao):
        beta_padrao = elasticidade_clima(D)[0]
    beta_padrao = float(np.clip(beta_padrao if np.isfinite(beta_padrao) else 0.6, 0.05, 2.0))
    tar_atual = D["tarifa"]["aliquota_geral_brasil_pct"].iloc[-1] if not D["tarifa"].empty else 50.0
    a, b, cc = st.columns(3)
    with a:
        st.markdown("**🌦️ Clima (seca)**")
        anom = st.slider("Anomalia de chuva (%)", -70, 30, -35, key="pv_anom")
        beta = st.number_input("Elasticidade chuva→produção (β)", 0.0, 3.0, round(beta_padrao, 2), 0.05,
                               key="pv_beta", help="Estimada na página Clima (efeito fixo por UF).")
        flex = st.slider("Repasse ao preço (% do choque de oferta)", 0, 100, 30, key="pv_flex",
                         help="Quanto o preço sobe para cada 1% a menos de oferta. O Brasil é preço-tomador; use valores baixos.") / 100
    with b:
        st.markdown("**🇺🇸 Tarifaço**")
        tar = st.slider("Alíquota adicional nos EUA (%)", 0, 100, int(tar_atual or 50), key="pv_tar") / 100
        elas = st.slider("Elasticidade-preço da demanda dos EUA", -4.0, 0.0, -1.5, 0.1, key="pv_elas")
        absorve = st.slider("Parte da tarifa absorvida pelo exportador (%)", 0, 100, 30, key="pv_abs") / 100
    with cc:
        st.markdown("**🔁 Mercado e câmbio**")
        redir = st.slider("Volume perdido redirecionado a outros mercados (%)", 0, 100, 60, key="pv_redir") / 100
        desc = st.slider("Desconto no redirecionado (%)", 0, 40, 8, key="pv_desc") / 100
        dcamb = st.slider("Variação do dólar (%)", -30, 30, 0, key="pv_camb") / 100

    ult12 = c[c["data"] > c["data"].max() - pd.DateOffset(months=12)]
    s_us = ult12.loc[ult12["pais"] == "Estados Unidos", "kg_liquido"].sum() / max(ult12["kg_liquido"].sum(), 1)
    fx = 1.0
    if moeda == "R$":
        fx = (D["cambio"].iloc[-1] if not D["cambio"].empty else 5.5) * (1 + dcamb)

    def tarifar(kg, p):
        kg_us, kg_out = kg * s_us, kg * (1 - s_us)
        alta_consumidor = tar * (1 - absorve)
        kg_us_t = np.maximum(kg_us * (1 + elas * alta_consumidor), 0)
        p_us = p * (1 + tar * (1 - absorve)) / (1 + tar)
        perdido = kg_us - kg_us_t
        return kg_us_t * p_us + kg_out * p + perdido * redir * p * (1 - desc), kg_us_t + kg_out + perdido * redir

    choque = beta * anom / 100
    kg_cl, pr_cl = kg_fc * (1 + choque), pr_fc * (1 - choque * flex)
    rec = {"Base": kg_fc * pr_fc, "Clima": kg_cl * pr_cl}
    rec["Tarifaço"], _ = tarifar(kg_fc, pr_fc)
    rec["Combinado"], _ = tarifar(kg_cl, pr_cl)
    cen = pd.DataFrame({k: v * fx for k, v in rec.items()}, index=fut)

    base_tot = cen["Base"].sum()
    cards = [kpi("Receita base prevista", compacto(base_tot, moeda + " "), None, f"{h} meses")]
    for k in ("Clima", "Tarifaço", "Combinado"):
        perda = base_tot - cen[k].sum()
        cards.append(kpi(f"Prejuízo · {k}", compacto(perda, moeda + " "), -perda / base_tot, "vs base",
                         inverter=False))
    linha_kpis(cards)
    nota(f"Choque climático aplicado: <b>{br(choque * 100, 1)}%</b> no volume e "
         f"<b>{br(-choque * flex * 100, 1)}%</b> no preço · Fatia EUA (12m): <b>{br(s_us * 100, 1)}%</b>.")

    e, d = st.columns([1.5, 1])
    cl_ = cen.reset_index(names="data").melt(id_vars="data", var_name="Cenário", value_name="v")
    fig = px.line(cl_, x="data", y="v", color="Cenário", color_discrete_map=CORES_CENARIO,
                  labels={"v": f"Receita ({moeda})", "data": ""})
    e.plotly_chart(estilo(fig, "Receita mensal de exportação por cenário"), width="stretch")
    anual = cen.groupby(cen.index.year).sum()
    pa = pd.DataFrame({k: anual["Base"] - anual[k] for k in ("Clima", "Tarifaço", "Combinado")})
    pal = pa.reset_index(names="ano").melt(id_vars="ano", var_name="Cenário", value_name="perda")
    pal["ano"] = pal["ano"].astype(str)
    fig = px.bar(pal, x="ano", y="perda", color="Cenário", barmode="group", color_discrete_map=CORES_CENARIO,
                 labels={"perda": f"Prejuízo ({moeda})", "ano": ""})
    d.plotly_chart(estilo(fig, "Prejuízo anual vs base"), width="stretch")

    secao("Prejuízo regional (rateio pela receita dos últimos 12 meses por UF)")
    sh_uf = ult12.groupby("uf")[vcol].sum()
    sh_uf = (sh_uf / sh_uf.sum()).sort_values(ascending=False)
    us_uf = ult12[ult12["pais"] == "Estados Unidos"].groupby("uf")[vcol].sum()
    us_uf = us_uf / max(us_uf.sum(), 1)
    reg = pd.DataFrame({
        "UF": sh_uf.index,
        "Participação": sh_uf.values,
        "Clima": (base_tot - cen["Clima"].sum()) * sh_uf.values,
        "Tarifaço": (base_tot - cen["Tarifaço"].sum()) * us_uf.reindex(sh_uf.index).fillna(0).values,
    })
    reg["Combinado"] = reg["Clima"] + reg["Tarifaço"]
    st.dataframe(reg, hide_index=True, width="stretch", key="t_prej_uf", selection_mode="multi-row",
                 on_select=partial(cb_tabela, "t_prej_uf", "f_ufs", reg["UF"].tolist()),
                 column_config={"Participação": st.column_config.ProgressColumn(format="percent", min_value=0,
                                                                                max_value=1),
                                **{k: st.column_config.NumberColumn(f"{k} ({moeda})", format="localized")
                                   for k in ("Clima", "Tarifaço", "Combinado")}})

    p = f_pam(D["pam"])
    if not p.empty and p["ano"].nunique() >= 6:
        secao("Produção anual (IBGE) — previsão e quebra de safra")
        an = p.groupby("ano")[["qtd_t", "valor_mil_reais"]].sum()
        hz = st.slider("Anos à frente", 1, 5, 3, key="pv_anos")
        fc, li, ls = prever(an["qtd_t"], hz, sazonal=None)
        anos_f = list(range(an.index.max() + 1, an.index.max() + 1 + hz))
        preco_t = (an["valor_mil_reais"].iloc[-3:].sum() * 1000) / an["qtd_t"].iloc[-3:].sum()
        perda_t = -fc * choque
        e, d = st.columns([1.5, 1])
        fig = grafico_previsao(an["qtd_t"], anos_f, fc, li, ls, "Produção brasileira (t)", "t")
        fig.add_trace(go.Scatter(x=anos_f, y=fc * (1 + choque), mode="lines+markers", name="Com seca",
                                 line=dict(color=CORES_CENARIO["Clima"], dash="dot")))
        e.plotly_chart(fig, width="stretch")
        tb = pd.DataFrame({"Ano": anos_f, "Produção prevista (t)": fc, "Com seca (t)": fc * (1 + choque),
                           "Quebra (t)": perda_t, "Prejuízo ao produtor (R$)": perda_t * preco_t})
        d.dataframe(tb, hide_index=True, width="stretch",
                    column_config={k: st.column_config.NumberColumn(format="localized") for k in tb.columns if k != "Ano"})
        d.caption(f"Preço médio ao produtor (3 últimos anos): R$ {br(preco_t / 1000, 2)}/kg")


def pagina_dados(D, demo: bool):
    hero("Dados", "Tabelas com os filtros globais aplicados — ordene, pesquise e baixe em CSV.",
         ["Modo demonstração" if demo else "Fonte: Supabase"])
    chips_filtros()
    tabelas = {
        "PAM (IBGE)": f_pam(D["pam"]).drop(columns=["cod_str"], errors="ignore"),
        "Exportações (MDIC)": f_comex(D["comex"]),
        "FAOSTAT": D["fao"][D["fao"]["ano"].between(*st.session_state["f_anos"])] if not D["fao"].empty else D["fao"],
        "Clima": D["clima"][D["clima"]["ano"].between(*st.session_state["f_anos"])] if not D["clima"].empty
        else D["clima"],
        "BCB": D["bcb"], "Tarifas EUA": D["tarifa"], "Log ETL": D["log"],
    }
    for aba, (nome, df) in zip(st.tabs(list(tabelas)), tabelas.items()):
        with aba:
            busca = st.text_input("🔎 Buscar", key=f"busca_{nome}", placeholder="filtra qualquer coluna de texto")
            if busca and not df.empty:
                txt = df.select_dtypes(include="object").astype(str)
                df = df[txt.apply(lambda col: col.str.contains(busca, case=False, na=False)).any(axis=1)]
            st.caption(f"{br(len(df))} linhas")
            st.dataframe(df, width="stretch", hide_index=True, height=460)
            st.download_button("⬇️ Baixar CSV", df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                               file_name=f"{nome.split(' ')[0].lower()}.csv", mime="text/csv", key=f"dl_{nome}")


def pagina_atualizar():
    hero("Atualizar dados", "Roda o ETL das APIs públicas e grava no Supabase (upsert, sem duplicar).",
         ["Protegido por senha (secrets)"])
    try:
        senha_cfg = st.secrets["app"]["admin_password"]
    except Exception:
        senha_cfg = None
    if not senha_cfg:
        st.warning("Defina `[app] admin_password` no secrets para habilitar esta página.")
        return
    if st.text_input("Senha de administrador", type="password", key="adm_pw") != senha_cfg:
        st.info("Informe a senha para continuar.")
        return
    e, d = st.columns([2, 1])
    fontes = e.multiselect("Fontes", list(etl.FONTES), default=list(etl.FONTES), key="adm_fontes")
    ano_ini = d.number_input("Ano inicial", 1997, dt.date.today().year, 2005, key="adm_ano")
    c1, c2 = st.columns(2)
    if c1.button("🛠️ Criar/atualizar tabelas", width="stretch"):
        try:
            etl.criar_schema(_conn().engine)
            st.success("Schema ok.")
        except Exception as ex:
            st.error(f"Falhou: {ex}")
    if c2.button("🚀 Rodar carga agora", type="primary", width="stretch"):
        with st.status("Executando ETL…", expanded=True) as status:
            res = etl.executar(fontes, int(ano_ini), engine=_conn().engine, log=status.write)
            ok = all(v["status"] == "ok" for v in res.values())
            status.update(label="Carga concluída" if ok else "Carga concluída com erros",
                          state="complete" if ok else "error")
        st.dataframe(pd.DataFrame(res).T, width="stretch")
        carregar_banco.clear()
        st.toast("Cache limpo — os painéis já usam os dados novos.", icon="✅")


# =============================================================================
# 7. MAIN
# =============================================================================
def main():
    bruto, erro = carregar_banco()
    vazio = not bruto or all(bruto.get(k, pd.DataFrame()).empty for k in ("pam", "comex", "fao"))
    demo = False
    if vazio:
        with st.sidebar:
            demo = st.toggle("Modo demonstração", value=True, key="modo_demo",
                             help="O banco está vazio ou inacessível. Mostra dados sintéticos até a 1ª carga.")
    D = preparar(dados_demo() if demo else (bruto or {}))
    pagina = barra_lateral(D)

    if demo:
        st.warning("🧪 **Modo demonstração** — dados SINTÉTICOS, só para navegar. "
                   "Rode a carga em *Atualizar dados* (ou `python etl.py`) para usar os dados reais."
                   + (f"\n\nDetalhe da conexão: `{erro}`" if erro else ""))
    elif erro:
        st.caption(f"⚠️ {erro}")

    {"Visão geral": pagina_visao_geral, "Brasil regional": pagina_brasil, "Mundo": pagina_mundo,
     "Clima": pagina_clima, "Tarifaço": pagina_tarifaco, "Previsões & cenários": pagina_previsoes,
     "Dados": lambda d: pagina_dados(d, demo), "Atualizar dados": lambda d: pagina_atualizar()}[pagina](D)

    st.markdown('<div class="rodape">Fontes: IBGE/SIDRA (PAM 5457) · MDIC Comex Stat (NCM 0801.31/0801.32) · '
                'FAOSTAT (QCL, TCL, PP) · Open-Meteo Archive (ERA5) · Banco Central SGS (3698, 433). '
                'Previsões são estimativas estatísticas, não recomendações de negócio.</div>',
                unsafe_allow_html=True)


main()
