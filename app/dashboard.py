"""Дашборд UzBrias (Streamlit): охват данных и очередь проверки, лоты, группы-кандидаты, компании,
загрузка данных, качество модели, агент инспектора.

Запуск: ``streamlit run app/dashboard.py`` (реальные данные); синтетика — ``BIDRIG_SOURCE=synth``.
"""

from __future__ import annotations

import io
import json
import sys
import textwrap
from pathlib import Path

import networkx as nx
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data import (INSUFFICIENT, amount_col, artifacts_dir, data_dir, first_url, fmt_uzs,  # noqa: E402
                      load_store, metrics_table, model_label_key, strip_urls)
from app.i18n import (AGENT_EXAMPLES, DEFAULT_LANG, FEATURE_LABELS, FEATURE_LABELS_UZ, RISK_KEYS,  # noqa: E402
                      TEXTS, available_langs)
from app.i18n import t as _t  # noqa: E402

# --- палитра (валидированная: статусы, дивергентная пара, последовательная шкала) ---------------
RISK_COLORS = {"low": "#0ca30c", "medium": "#fab219", "high": "#d03b3b", "urgent": "#7a0f2b", INSUFFICIENT: "#b5b4ad"}
RISK_ICONS = {"low": "🟢", "medium": "🟡", "high": "🔴", "urgent": "🟥", INSUFFICIENT: "⚪"}
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]  # категориальные слоты 1–4
NEUTRAL = "#b5b4ad"
MODEL_COLORS = {"model_ml": SERIES[0], "model_rules": SERIES[1], "model_iforest": SERIES[2]}
POS, NEG = "#e34948", "#2a78d6"  # SHAP: повышает / понижает риск
SEQ_BLUE = [[0, "#cde2fb"], [0.5, "#3987e5"], [1, "#0d366b"]]
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e7e6e2"

st.set_page_config(page_title="UzBrias — сговор на торгах", page_icon="⚖️", layout="wide")

if "lang" not in st.session_state:
    st.session_state.lang = DEFAULT_LANG


def t(key: str, **kw) -> str:
    return _t(key, st.session_state.lang, **kw)


def risk_label(level: str) -> str:
    return f"{RISK_ICONS.get(level, '⚪')} {t(RISK_KEYS[level])}" if level in RISK_KEYS else str(level)


TEXTS_RU = TEXTS[DEFAULT_LANG]


def feature_label(f: str) -> str:
    if st.session_state.lang == "uz" and f in FEATURE_LABELS_UZ:
        return FEATURE_LABELS_UZ[f]
    return FEATURE_LABELS.get(f, f)


def risk_text(level: str) -> str:  # без иконки — для подписей на графиках
    return t(RISK_KEYS[level]) if level in RISK_KEYS else str(level)


def md(x) -> str:
    """Экранирует обратные кавычки (в узбекских названиях: YO`L) — иначе markdown рисует их как код."""
    return str(x).replace("`", "\\`")


def money(x) -> str:
    return fmt_uzs(x, t("bln"), t("mln"), t("sum_uzs"))


st.markdown(
    """
    <style>
    .block-container {padding-top: 1.6rem; max-width: 1400px;}
    h1, h2, h3 {color: #0d2c54; letter-spacing: -0.01em;}
    .kpi {background: #fff; border: 1px solid #e2e6ec; border-left: 4px solid #1c5cab;
          border-radius: 6px; padding: 14px 18px; height: 100%;}
    .kpi.risk {border-left-color: #d03b3b;}
    .kpi .label {font-size: 0.82rem; color: #52514e; text-transform: uppercase; letter-spacing: .04em;}
    .kpi .value {font-size: 1.9rem; font-weight: 650; color: #0b0b0b; margin-top: 2px; font-variant-numeric: tabular-nums;}
    .kpi .sub {font-size: 0.85rem; color: #52514e;}
    .reason {background: #fff; border: 1px solid #e2e6ec; border-left: 4px solid #d03b3b;
             border-radius: 6px; padding: 8px 12px; margin-bottom: 6px;}
    .evidence {background: #fbfbfa; border: 1px solid #e2e6ec; border-radius: 6px; padding: 8px 12px; margin-bottom: 6px;}
    .badge {display: inline-block; padding: 2px 10px; border-radius: 12px; font-weight: 600; font-size: .9rem; color: #fff;}
    .disclaimer {font-size: .8rem; color: #52514e; border-top: 1px solid #e2e6ec; padding-top: 8px;}
    </style>
    """,
    unsafe_allow_html=True,
)


def kpi(label: str, value: str, sub: str = "", risk: bool = False, help_: str = "", small: bool = False):
    size = ' style="font-size:1.25rem"' if small else ""
    st.markdown(
        f'<div class="kpi{" risk" if risk else ""}" title="{help_}"><div class="label">{label}</div>'
        f'<div class="value"{size}>{value}</div><div class="sub">{sub}</div></div>',
        unsafe_allow_html=True,
    )


def badge(level: str) -> str:
    color = RISK_COLORS.get(level, NEUTRAL)
    txt = "#0b0b0b" if level == "medium" else "#fff"
    return f'<span class="badge" style="background:{color};color:{txt}">{risk_text(level)}</span>'


def style(fig: go.Figure, height: int = 340, title: str | None = None) -> go.Figure:
    fig.update_layout(
        height=height, margin=dict(l=10, r=10, t=76 if title else 30, b=10),
        title=dict(text=title, font=dict(size=15, color=INK), y=0.99, yanchor="top", x=0, xanchor="left")
        if title else None,
        paper_bgcolor="#ffffff", plot_bgcolor="#ffffff",
        font=dict(family="Inter, Segoe UI, Arial, sans-serif", color=INK2, size=12),
        hoverlabel=dict(bgcolor="#ffffff", font_color=INK),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0),
        bargap=0.25,
    )
    fig.update_xaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    return fig


def chart(fig: go.Figure):
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})


def opt(df: pd.DataFrame, col: str) -> list:
    return sorted(df[col].dropna().unique().tolist()) if col in df.columns else []


# --- страницы ------------------------------------------------------------------------------------

def coverage_block(s):
    """Охват реальных данных — первым экраном: честно, сколько лотов вообще можно оценить."""
    cv = s.coverage
    levels = cv.get("risk_levels", {})
    rng = cv.get("published_range_catalog") or ["?", "?"]
    c = st.columns(4)
    with c[0]:
        kpi(t("cov_catalog"), f"{cv.get('n_catalog', 0):,}".replace(",", " "), t("cov_catalog_sub", start=rng[0], end=rng[1]))
    with c[1]:
        kpi(t("cov_complete"), f"{cv.get('n_complete_bids', 0):,}".replace(",", " "),
            t("cov_complete_sub", share=cv.get("complete_share") or 0))
    with c[2]:
        kpi(t("cov_bids"), f"{cv.get('n_bids', 0)} / {cv.get('n_companies', 0)}", t("cov_bids_sub"))
    with c[3]:
        kpi(t("cov_queue"), str(levels.get("high", 0) + levels.get("medium", 0)),
            t("cov_queue_sub", h=levels.get("high", 0), m=levels.get("medium", 0)), risk=True)
    st.write("")
    st.info(t("cov_honest", n=f"{cv.get('n_catalog', 0):,}".replace(",", " "), c=cv.get("n_complete_bids", 0),
              share=cv.get("complete_share") or 0, i=f"{cv.get('n_insufficient_data', 0):,}".replace(",", " ")))
    table = cv.get("coverage_table") or []
    if table:
        with st.expander(t("cov_details")):
            st.dataframe(pd.DataFrame(table).rename(columns={"metric": t("cov_metric"), "value": t("cov_value")}),
                         hide_index=True, width="stretch")


def queue_table(df: pd.DataFrame, key: str, height: int | None = None):
    """Таблица лотов со ссылкой на протокол; возвращает событие выбора строки."""
    cols = [c for c in ["tender_id", "risk_score", "risk_level", "title", "customer_name", "procuring_entity",
                        "region", "category", "announce_date", "estimated_price", "n_bidders",
                        "coalition_group_id", "top_reasons", "protocol_url"] if c in df.columns]
    if "customer_name" in cols and "procuring_entity" in cols:
        cols.remove("procuring_entity")
    view = df[cols].copy()
    view["risk_level"] = view["risk_level"].map(risk_label)
    if "top_reasons" in view.columns:
        view["top_reasons"] = view["top_reasons"].str.split("|").str[0].map(strip_urls)
    if "protocol_url" in view.columns:
        view["protocol_url"] = view["protocol_url"].where(view["protocol_url"].notna(), None)
    return st.dataframe(
        view, hide_index=True, width="stretch", height=height or "auto", key=key,
        on_select="rerun", selection_mode="single-row",
        column_config={
            "tender_id": st.column_config.TextColumn("ID"),
            "risk_score": st.column_config.ProgressColumn(t("risk_score"), min_value=0, max_value=1, format="%.3f"),
            "risk_level": t("risk_level"), "region": t("region"), "category": t("category"),
            "title": st.column_config.TextColumn(t("title"), width="medium"),
            "customer_name": t("customer"), "procuring_entity": t("procuring_entity"),
            "announce_date": st.column_config.DateColumn(t("announce_date"), format="DD.MM.YYYY"),
            "estimated_price": st.column_config.NumberColumn(t("starting_price") if s_is_real() else t("estimated_price"),
                                                             format="%,.0f"),
            "n_bidders": st.column_config.NumberColumn(t("n_bidders")),
            "coalition_group_id": t("group_id"),
            "top_reasons": st.column_config.TextColumn(t("reasons"), width="large"),
            "protocol_url": st.column_config.LinkColumn(t("protocol"), display_text="PDF ↗"),
        })


def s_is_real() -> bool:
    return load_store().is_real


def page_overview(s):
    if s.is_real:
        coverage_block(s)
        cv = s.coverage
        st.markdown(f"### {t('queue_title')}")
        st.caption(t("queue_hint"))
        q = s.tenders[s.tenders["risk_level"].isin(["urgent", "high", "medium"])]
        queue_table(q, "queue_table", height=40 + 35 * min(len(q), 15))
        st.markdown(t("legal_limit", d5=cv.get("discount_5pct"), n=cv.get("discount_lots"),
                      dl=cv.get("discount_at_legal_limit")) + f" [{t('legal_link')}]({cv.get('legal_discount_url')})")
        st.write("")
        df = s.scored
    else:
        df = s.tenders
        high = df[df["risk_level"] == "high"]
        acol = amount_col(df)
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            kpi(t("kpi_tenders"), f"{len(df):,}".replace(",", " "))
        with c2:
            kpi(t("kpi_high_share"), f"{len(high) / max(len(df), 1):.1%}", t("kpi_high_count", n=len(high)), risk=True)
        with c3:
            kpi(t("kpi_sum_at_risk"), money(high[acol].sum()) if acol else "—", help_=t("kpi_sum_at_risk_help"), risk=True)
        with c4:
            kpi(t("kpi_groups"), str(len(s.groups)))
        st.write("")

    left, right = st.columns([3, 2])
    with left:
        fig = go.Figure()
        for lvl in ["low", "medium", "high"]:
            sub = df[df["risk_level"] == lvl]
            fig.add_histogram(x=sub["risk_score"], name=risk_text(lvl), marker_color=RISK_COLORS[lvl],
                              xbins=dict(start=0, end=1.0001, size=0.025),
                              marker_line=dict(color="#fff", width=1),
                              hovertemplate=f"{t('risk_score')}: %{{x}}<br>{t('chart_count')}: %{{y}}<extra></extra>")
        fig.update_layout(barmode="stack")
        fig.update_xaxes(title=t("chart_risk_dist_x"), range=[0, 1])
        fig.update_yaxes(title=t("chart_count"))
        chart(style(fig, 340, t("chart_risk_dist")))
    with right:
        order = ["urgent", "high", "medium", "low"] + ([INSUFFICIENT] if s.is_real else [])
        counts = s.tenders["risk_level"].value_counts().reindex(order).fillna(0)
        fig = go.Figure(go.Bar(
            y=[risk_text(lvl) for lvl in counts.index], x=counts.values, orientation="h",
            marker_color=[RISK_COLORS[lvl] for lvl in counts.index],
            text=[f"{int(v):,}".replace(",", " ") for v in counts.values], textposition="outside", cliponaxis=False,
            hovertemplate="%{y}: %{x}<extra></extra>"))
        fig.update_yaxes(autorange="reversed")
        if s.is_real:  # 5 328 «нет данных» против 5 high — логарифмическая шкала, иначе high не виден
            fig.update_xaxes(title=t("chart_count"), type="log", range=[0, 4.3])
        else:
            fig.update_xaxes(title=t("chart_count"), range=[0, counts.max() * 1.18])
        chart(style(fig, 340, t("risk_level")))

    if s.is_real:
        if "region" in df.columns:
            g = df.groupby(["region", "risk_level"]).size().unstack(fill_value=0)
            g = g.reindex(columns=["high", "medium", "low"], fill_value=0)
            g = g.loc[g.sum(axis=1).sort_values().index]
            fig = go.Figure()
            for lvl in g.columns:
                fig.add_bar(y=g.index, x=g[lvl], orientation="h", name=risk_text(lvl), marker_color=RISK_COLORS[lvl],
                            hovertemplate="%{y}<br>" + risk_text(lvl) + ": %{x}<extra></extra>")
            fig.update_layout(barmode="stack")
            fig.update_xaxes(title=t("chart_count"))
            chart(style(fig, 140 + 34 * len(g), t("chart_scored_by_region")))
        return

    c1, c2 = st.columns(2)
    for col, key, box in (("region", "chart_by_region", c1), ("category", "chart_by_category", c2)):
        if col not in df.columns:
            continue
        g = df.groupby(col).agg(n=("tender_id", "size"), high=("risk_level", lambda x: (x == "high").sum()))
        g["share"] = g["high"] / g["n"]
        g = g.sort_values("high")
        fig = go.Figure(go.Bar(
            y=g.index, x=g["high"], orientation="h", marker_color=SERIES[0],
            text=[f"{h} · {v:.0%}" for h, v in zip(g["high"], g["share"])], textposition="outside", cliponaxis=False,
            customdata=g[["n", "share"]].values,
            hovertemplate="%{y}<br>" + t("risk_high") + ": %{x} из %{customdata[0]}<br>"
                          + t("chart_share_high") + ": %{customdata[1]:.1%}<extra></extra>"))
        fig.update_xaxes(title=t("chart_count"), range=[0, max(g["high"].max(), 1) * 1.25])
        with box:
            chart(style(fig, 320, t(key)))

    if {"region", "category"}.issubset(df.columns):
        pv = df.pivot_table(index="region", columns="category", values="risk_score", aggfunc="mean")
        fig = go.Figure(go.Heatmap(
            z=pv.values, x=pv.columns, y=pv.index, colorscale=SEQ_BLUE, zmin=0,
            text=[[f"{v:.2f}" if pd.notna(v) else "" for v in row] for row in pv.values],
            texttemplate="%{text}", xgap=2, ygap=2, colorbar=dict(title=t("risk_score"), thickness=12),
            hovertemplate="%{y} · %{x}<br>" + t("risk_score") + ": %{z:.3f}<extra></extra>"))
        chart(style(fig, 360, t("chart_heatmap")))

    if "announce_date" in df.columns and df["announce_date"].notna().any():
        m = df.assign(month=df["announce_date"].dt.to_period("M").dt.to_timestamp())
        g = m.groupby("month").agg(n=("tender_id", "size"), high=("risk_level", lambda x: (x == "high").sum()))
        fig = go.Figure(go.Scatter(x=g.index, y=g["high"], mode="lines+markers", line=dict(color=POS, width=2),
                                   marker=dict(size=8), customdata=g["n"],
                                   hovertemplate="%{x|%m.%Y}<br>" + t("risk_high") + ": %{y} из %{customdata}<extra></extra>"))
        fig.update_xaxes(title=t("chart_month"))
        fig.update_yaxes(title=t("chart_count"), rangemode="tozero")
        chart(style(fig, 300, t("chart_timeline")))


def offline_explanation(s, tid: str, tr: dict, g: dict | None) -> str:
    """Объяснение без LLM: шаблон из причин модели — работает и без ключа API, ничего не додумывает."""
    lines = [t("ex_head", tid=tid, level=risk_text(tr["risk_level"]).lower(),
                score=f"{tr['risk_score']:.2f}" if pd.notna(tr.get("risk_score")) else "—")]
    expl = sorted(s.explanations.get(tid, []), key=lambda d: -(d.get("contribution") or 0))
    items = [strip_urls(e.get("text") or feature_label(e.get("feature", ""))) for e in expl
             if (e.get("contribution") or 0) > 0]
    if not items:
        items = [strip_urls(r) for r in str(tr.get("top_reasons", "")).split("|") if r.strip()]
    if items:
        lines.append(f"**{t('ex_why')}**")
        lines += [f"{i}. {md(x)}" for i, x in enumerate(items[:5], 1)]
    if g and (g.get("score") or 0) > 0:
        lines.append(t("ex_group", gid=g.get("group_id", ""), n=len(g.get("members", []))))
    lines.append(f"**{t('ex_check')}** {t('ex_check_steps')}")
    lines.append(f"_{t('disclaimer')}_")
    return "\n\n".join(lines)


def _api_error_text(e: Exception) -> str:
    """Короткая причина сбоя Claude API без трассировки (нет кредитов, лимит, сеть)."""
    body = getattr(e, "body", None)
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        return body["error"].get("message") or type(e).__name__
    return f"{type(e).__name__}: {e}"


def explain_box(s, tid: str, tr: dict, g: dict | None):
    """Кнопка «Объяснить простыми словами»: Claude-агент по реальным данным, без ключа — шаблон из причин."""
    lang = st.session_state.lang
    cache = st.session_state.setdefault("lot_explain", {})
    key = (tid, lang)
    llm_ok = False
    if s.is_real:
        try:
            from app import agent
            agent.ensure_ready()
            llm_ok = True
        except Exception:  # noqa: BLE001 — нет ключа или SDK: показываем шаблонное объяснение
            pass
    with st.container(border=True):
        c1, c2 = st.columns([3, 1])
        c1.markdown(f"#### 🤖 {t('ex_title')}")
        clicked = c2.button(t("ex_button") if key not in cache else t("ex_again"), key=f"ex_btn_{tid}",
                            type="primary" if key not in cache else "secondary", width="stretch")
        if clicked and not llm_ok:
            cache[key] = {"answer": offline_explanation(s, tid, tr, g), "sources": [], "offline": True}
            st.rerun()
        elif clicked:
            prompt = agent.explain_prompt(tid, lang)
            status = st.status(t("agent_working"), expanded=False)
            final: dict = {}

            def text_events():
                for ev in agent.chat_stream([{"role": "user", "content": prompt}]):
                    if ev["type"] == "text":
                        yield ev["text"]
                    elif ev["type"] == "tool_call":
                        status.write(f"🔧 `{ev['name']}` — {ev.get('summary', '')}")
                    elif ev["type"] == "done":
                        final.update(ev)
            try:
                st.write_stream(text_events())
                status.update(state="complete")
                cache[key] = {"answer": final.get("answer", ""), "sources": final.get("sources", []),
                              "prompt": prompt}
            except Exception as e:  # noqa: BLE001 — сбой API: откатываемся на шаблон
                status.update(state="error")
                cache[key] = {"answer": offline_explanation(s, tid, tr, g), "sources": [], "offline": True,
                              "error": _api_error_text(e)}
            st.rerun()
        res = cache.get(key)
        if res is None:
            st.caption(t("ex_hint_llm") if llm_ok else t("ex_hint_offline"))
            return
        if res.get("error"):
            st.warning(t("agent_error", err=res["error"]))
        if res.get("offline"):
            st.caption(t("ex_offline_note"))
        st.markdown(res["answer"] if res.get("offline") else md(res["answer"]))  # YO`LI — не код
        for u in res.get("sources", [])[:6]:
            st.caption(f"[{u}]({u})")
        if res.get("prompt") and st.button(t("ex_continue"), key=f"ex_chat_{tid}"):
            st.session_state.agent_msgs = [{"role": "user", "content": res["prompt"]},
                                           {"role": "assistant", "content": res["answer"],
                                            "sources": res.get("sources", [])}]
            st.session_state.goto_page = "page_agent"
            st.rerun()


def tender_card(s, tid: str):
    tr = s.tender(tid)
    if tr is None:
        return
    st.markdown(f"### {t('tender_card', tid=tid)} &nbsp; {badge(tr['risk_level'])}", unsafe_allow_html=True)
    if isinstance(tr.get("title"), str):
        st.markdown(f"**{md(tr['title'])}**")
    links = [(t("open_protocol"), tr.get("protocol_url")), (t("open_source"), tr.get("source_url"))]
    links = [(lbl, u) for lbl, u in links if isinstance(u, str) and u]
    if links:
        for col, (lbl, u) in zip(st.columns([1, 1, 2])[:len(links)], links):
            col.link_button(lbl, u, type="primary" if "protocol" in u else "secondary", width="stretch")
    elif s.is_real:
        st.caption(t("no_protocol"))
    if tr["risk_level"] == INSUFFICIENT:
        n = tr.get("n_bidders")
        st.warning(t("insufficient_card", cov=tr.get("bid_coverage", "—"), n=int(n) if pd.notna(n) else "—"))

    cards = [(t("risk_score"), f"{tr['risk_score']:.3f}")] if pd.notna(tr.get("risk_score")) else []
    if pd.notna(tr.get("estimated_price")):
        cards.append((t("starting_price") if s.is_real else t("estimated_price"), money(tr["estimated_price"])))
    if pd.notna(tr.get("winning_bid")):
        cards.append((t("winning_bid"), money(tr["winning_bid"])))
    if pd.notna(tr.get("n_bidders")):
        cards.append((t("n_bidders"), str(int(tr["n_bidders"]))))
    if isinstance(tr.get("winner_id"), str) and tr["winner_id"]:
        cards.append((t("winner"), s.company_name(tr["winner_id"])))
    for col, (label, value) in zip(st.columns(len(cards)), cards):
        with col:
            kpi(label, value, small=True)
    st.write("")
    ent = "customer_name" if "customer_name" in tr else "procuring_entity"
    meta = [f"**{t(k)}:** {md(tr[col])}" for k, col in
            (("procuring_entity", ent), ("region", "region"), ("category", "category"))
            if col in tr and pd.notna(tr[col])]
    if pd.notna(tr.get("announce_date")):
        meta.append(f"**{t('announce_date')}:** {pd.Timestamp(tr['announce_date']):%d.%m.%Y}")
    st.markdown(" · ".join(meta))
    gid = tr.get("coalition_group_id")
    g = s.group(gid) if isinstance(gid, str) and gid else None
    if g and (g.get("score") or 0) > 0:
        st.markdown(t("group_of_lot", gid=gid, score=g["score"],
                      members=", ".join(f"{md(s.company_name(m))} ({m})" for m in g["members"])))
    if tr["risk_level"] != INSUFFICIENT:
        explain_box(s, tid, tr, g)

    left, right = st.columns([1, 1])
    with left:
        st.markdown(f"#### {t('reasons')}")
        reasons = [r for r in str(tr.get("top_reasons", "")).split("|") if r.strip()]
        expl = s.explanations.get(tid, [])
        if expl:  # причины с цветом знака вклада: красный — повышает риск, синий — понижает
            for item in sorted(expl, key=lambda d: -(d.get("contribution") or 0)):
                color = POS if (item.get("contribution") or 0) > 0 else NEG
                url = item.get("protocol_url") or item.get("source_url") or first_url(item.get("text"))
                link = f' <a href="{url}" target="_blank">[{t("protocol")}]</a>' if url else ""
                st.markdown(f'<div class="reason" style="border-left-color:{color}">'
                            f'{strip_urls(item.get("text") or item.get("feature"))}{link}</div>', unsafe_allow_html=True)
        elif tr["risk_level"] != INSUFFICIENT:
            for r in reasons:
                st.markdown(f'<div class="reason">{strip_urls(r)}</div>', unsafe_allow_html=True)
        if expl:
            e = pd.DataFrame(expl)
            e["contribution"] = pd.to_numeric(e.get("contribution"), errors="coerce").fillna(0)
            e = e.iloc[e["contribution"].abs().argsort()]
            if "value" not in e.columns:
                e["value"] = ""
            if "text" not in e.columns:
                e["text"] = e["feature"]

            def short(f, v):
                v = f"{v:.3g}" if isinstance(v, (int, float)) and pd.notna(v) else str(v)
                return f"{feature_label(f)} = {v}"
            labels = [short(f, v) for f, v in zip(e["feature"], e["value"])]
            wrapped = ["<br>".join(textwrap.wrap(strip_urls(x), 60)) for x in e["text"]]
            fig = go.Figure(go.Bar(
                x=e["contribution"], y=labels, orientation="h",
                marker_color=[POS if v > 0 else NEG for v in e["contribution"]],
                customdata=wrapped,
                hovertemplate="%{customdata}<br>" + t("contribution") + ": %{x:+.3f}<extra></extra>"))
            fig.add_vline(x=0, line_color=INK2, line_width=1)
            fig.update_xaxes(title=t("contrib_x") if s.is_real else t("shap_x"))
            chart(style(fig, 80 + 48 * len(e), t("contrib_chart") if s.is_real else t("shap_chart")))
        elif not reasons:
            st.info(t("no_expl"))
    with right:
        bids = s.tender_bids(tid)
        if bids.empty:
            st.info(t("no_bids"))
        else:
            b = bids.copy()
            b["name"] = b["bidder_id"].map(s.company_name)
            start = tr.get("estimated_price")
            wmin = b["bid_amount"].min()
            b["delta"] = b["bid_amount"] / wmin - 1
            is_w = b["is_winner"] == 1 if "is_winner" in b.columns else b["bid_amount"] == wmin
            at_start = ((b["bid_amount"] - start).abs() <= 0.01) if s.is_real and pd.notna(start) \
                else pd.Series(False, index=b.index)
            disq = b["is_disqualified"] == 1 if "is_disqualified" in b.columns else pd.Series(False, index=b.index)
            b["is_start_price"] = at_start
            if s.is_real and pd.notna(start):
                b["discount"] = 1 - b["bid_amount"] / start

            def mark(w, d, a, q):
                parts = [t("winner_mark")] if w else [f"+{d:.1%}"]
                if a:
                    parts.append(t("start_mark"))
                if q:
                    parts.append(t("disq_mark"))
                return " · ".join(parts)
            colors = [SERIES[0] if w else SERIES[1] if a else NEUTRAL for w, a in zip(is_w, at_start)]
            fig = go.Figure(go.Bar(
                x=b["bid_amount"], y=b["name"] + "  ", orientation="h", marker_color=colors,
                text=[mark(w, d, a, q) for w, d, a, q in zip(is_w, b["delta"], at_start, disq)],
                textposition="outside", cliponaxis=False,
                hovertemplate="%{y}<br>" + t("bid_amount") + ": %{x:,.0f}<extra></extra>"))
            if pd.notna(start):
                fig.add_vline(x=start, line_dash="dash", line_color=INK2,
                              annotation_text=t("starting_price") if s.is_real else t("est_price_line"),
                              annotation_position="top right")
            lo = b["bid_amount"].min() * 0.9
            hi = max(b["bid_amount"].max(), start if pd.notna(start) else 0) * 1.12
            fig.update_xaxes(title=t("bid_amount"), range=[lo, hi], tickformat=",.0f")
            fig.update_yaxes(autorange="reversed")
            chart(style(fig, 170 + 46 * len(b), t("bids_chart")))
            with st.expander(t("bids_table"), expanded=s.is_real):
                cols = [c for c in ["bidder_id", "name", "bid_amount", "is_winner", "is_reserve", "is_disqualified",
                                    "is_start_price", "discount", "submitted_date", "submit_time"] if c in b.columns]
                st.dataframe(b[cols], hide_index=True, width="stretch", column_config={
                    "bidder_id": "ИНН" if s.is_real else "ID", "name": t("company_name"),
                    "bid_amount": st.column_config.NumberColumn(t("bid_amount"), format="%,.0f"),
                    "is_winner": st.column_config.CheckboxColumn(t("winner")),
                    "is_reserve": st.column_config.CheckboxColumn(t("reserve")),
                    "is_disqualified": st.column_config.CheckboxColumn(t("disqualified")),
                    "is_start_price": st.column_config.CheckboxColumn(t("is_start_price")),
                    "discount": st.column_config.NumberColumn(t("discount"), format="percent"),
                    "submitted_date": t("submit_time"), "submit_time": t("submit_time")})


def page_tenders(s):
    df = s.tenders
    level_opts = ["urgent", "high", "medium", "low"] + ([INSUFFICIENT] if s.is_real else [])
    with st.container(border=True):
        c = st.columns([1.3, 1.2, 1.2, 1, 1.6])
        # Real data: scale v1.1 (0..100); show every scored lot by default, insufficient only on request.
        levels = c[0].multiselect(t("risk_level"), level_opts, default=[] if s.is_real else ["high"],
                                  format_func=risk_label, placeholder=t("all"))
        regions = c[1].multiselect(t("region"), opt(df, "region"), placeholder=t("all"))
        cats = c[2].multiselect(t("category"), opt(df, "category"), placeholder=t("all"))
        min_score = (c[3].slider(t("min_score"), 0, 100, 0, 5) if s.is_real
                     else c[3].slider(t("min_score"), 0.0, 1.0, 0.0, 0.05))
        q = c[4].text_input(t("search_tender"))
    f = df
    if levels:
        f = f[f["risk_level"].isin(levels)]
    elif s.is_real:  # «все» = все оценённые; лоты без данных — только явным выбором
        f = f[f["risk_level"] != INSUFFICIENT]
    if regions:
        f = f[f["region"].isin(regions)]
    if cats:
        f = f[f["category"].isin(cats)]
    if min_score > 0:
        f = f[f["risk_score"] >= min_score]
    if q:
        mask = pd.Series(False, index=f.index)
        for col in ("tender_id", "lot_number", "title", "customer_name", "procuring_entity"):
            if col in f.columns:
                mask |= f[col].astype(str).str.contains(q, case=False, na=False, regex=False)
        f = f[mask]
    f = f.reset_index(drop=True)

    st.caption(t("found_n", n=len(f)) + " · " + t("table_hint"))
    event = queue_table(f, "tender_table", height=360)
    st.download_button(t("download_csv"), f.to_csv(index=False).encode("utf-8-sig"), "risky_tenders.csv", "text/csv")
    if f.empty:
        return
    rows = getattr(getattr(event, "selection", None), "rows", None) or []
    ids = f["tender_id"].tolist()
    if rows:
        st.session_state.tender_pick = ids[rows[0]]
    qp = st.query_params.get("tender")
    if qp in ids and st.session_state.get("_tender_qp") != qp:  # прямая ссылка ?page=page_tenders&tender=MC-…
        st.session_state.tender_pick = st.session_state._tender_qp = qp
    if st.session_state.get("tender_pick") not in ids:
        st.session_state.tender_pick = ids[0]
    tid = st.selectbox(t("select_tender"), ids, key="tender_pick")
    st.divider()
    tender_card(s, tid)


def network_figure(s, group: dict, n_outside: int = 6) -> go.Figure:
    """Граф совместного участия: члены группы (синие) и их самые частые внешние соучастники (серые)."""
    members = list(group["members"])
    outside: list[str] = []
    if s.bids is not None:
        mine = s.bids[s.bids["bidder_id"].isin(members)]["tender_id"].unique()
        co = s.bids[s.bids["tender_id"].isin(mine) & ~s.bids["bidder_id"].isin(members)]
        outside = co["bidder_id"].value_counts().head(n_outside).index.tolist()
    edges = s.co_bidding(members + outside)
    edges = edges[edges["a"].isin(members) | edges["b"].isin(members)]
    if edges.empty:
        return go.Figure()
    wmax = edges["n"].max()
    G = nx.Graph()
    G.add_nodes_from(members + outside)
    for _, e in edges.iterrows():
        G.add_edge(e["a"], e["b"], weight=e["n"] / wmax)
    pos = nx.spring_layout(G, seed=7, weight="weight", k=1.6 / len(G) ** 0.5, iterations=200)
    fig = go.Figure()
    for _, e in edges.sort_values("n").iterrows():
        inner = e["a"] in members and e["b"] in members
        (x0, y0), (x1, y1) = pos[e["a"]], pos[e["b"]]
        fig.add_trace(go.Scatter(
            x=[x0, (x0 + x1) / 2, x1], y=[y0, (y0 + y1) / 2, y1], mode="lines", showlegend=False,
            line=dict(color=SERIES[0] if inner else "#c9c8c2", width=1 + 7 * e["n"] / wmax),
            opacity=0.85 if inner else 0.7,
            hovertemplate=f"{s.company_name(e['a'])} — {s.company_name(e['b'])}<br>"
                          f"{t('group_shared')}: {int(e['n'])}<extra></extra>"))
    comp = s.companies.set_index("company_id") if not s.companies.empty else pd.DataFrame()
    for is_member, color, label in ((False, "#8f8e88", t("graph_outside")), (True, SERIES[0], t("graph_members"))):
        sub = [n for n in G.nodes if (n in members) == is_member]
        if not sub:
            continue
        risk = [comp.loc[n, "risk_score"] if "risk_score" in comp.columns and n in comp.index else None for n in sub]
        fig.add_trace(go.Scatter(
            x=[pos[n][0] for n in sub], y=[pos[n][1] for n in sub], mode="markers+text", name=label,
            text=[s.company_name(n) for n in sub], textposition="top center",
            textfont=dict(color=INK if is_member else INK2, size=12 if is_member else 10),
            marker=dict(size=26 if is_member else 16, color=color, line=dict(color="#fff", width=2)),
            customdata=[[n, f"{r:.2f}" if r is not None and pd.notna(r) else "—"] for n, r in zip(sub, risk)],
            hovertemplate="<b>%{text}</b> (%{customdata[0]})<br>" + t("risk_score") + ": %{customdata[1]}<extra></extra>"))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def company_codes(s) -> dict[str, str]:
    """Коды C001… для слайдов: по порядку первого появления в группах с положительным баллом."""
    codes: dict[str, str] = {}
    for g in s.groups:
        for m in g["members"]:
            if m not in codes:
                codes[m] = f"C{len(codes) + 1:03d}"
    return codes


def groups_map_figure(s, groups: list[dict]) -> go.Figure:
    """Все пары/тройки с положительным баллом: компании — узлы, группы — рёбра (тройка — треугольник)."""
    codes = company_codes(s)
    G = nx.Graph()
    edges = []
    for g in groups:
        m = g["members"]
        for i in range(len(m)):
            for j in range(i + 1, len(m)):
                edges.append((m[i], m[j], g))
                w = G.get_edge_data(m[i], m[j], {}).get("weight", 0)
                G.add_edge(m[i], m[j], weight=max(w, g["score"] or 0))
    if not G.nodes:
        return go.Figure()
    # компоненты связности — рядом, слева направо по максимальному баллу группы (G0001 — первой)
    comps = sorted(nx.connected_components(G), key=lambda c: -max(d["weight"] for *_, d in G.subgraph(c).edges(data=True)))
    pos, x0 = {}, 0.0
    for comp in comps:
        sub = G.subgraph(comp)
        lay = nx.kamada_kawai_layout(sub, weight=None) if len(sub) > 2 else dict(zip(sub.nodes, [(-0.5, 0.0), (0.5, 0.0)]))
        xs = [p[0] for p in lay.values()]
        w = max(max(xs) - min(xs), 0.6)
        for n, (x, y) in lay.items():
            pos[n] = (x0 + (x - min(xs)), y)
        x0 += w + 0.7
    smax = max((g["score"] or 0) for g in groups) or 1
    fig = go.Figure()
    top_id = groups[0]["group_id"]
    for a_, b_, g in sorted(edges, key=lambda e: e[2]["score"] or 0):
        (x0, y0), (x1, y1) = pos[a_], pos[b_]
        top = g["group_id"] == top_id
        fig.add_trace(go.Scatter(
            x=[x0, (x0 + x1) / 2, x1], y=[y0, (y0 + y1) / 2, y1], mode="lines", showlegend=False,
            line=dict(color=POS if top else SERIES[0] if g.get("type") == "pair" else SERIES[1],
                      width=1.5 + 9 * (g["score"] or 0) / smax),
            opacity=0.9 if top else 0.6,
            hovertemplate=f"<b>{g['group_id']}</b> · {t(g.get('type', 'pair'))} · {t('group_score').lower()} "
                          f"{(g['score'] or 0):.3f}<br>{t('group_shared')}: {g.get('n_shared_tenders')}<extra></extra>"))
    seen = set()
    for g in groups:  # подпись группы — у центра её участников
        if g["group_id"] in seen:
            continue
        seen.add(g["group_id"])
        cx = sum(pos[m][0] for m in g["members"]) / len(g["members"])
        cy = sum(pos[m][1] for m in g["members"]) / len(g["members"])
        fig.add_annotation(x=cx, y=cy, text=f"{g['group_id']} · {(g['score'] or 0):.2f}", showarrow=False,
                           yshift=-14 if g.get("type") == "pair" else 0, font=dict(size=10, color=INK2),
                           bgcolor="rgba(255,255,255,.8)")
    nodes = list(G.nodes)
    fig.add_trace(go.Scatter(
        x=[pos[n][0] for n in nodes], y=[pos[n][1] for n in nodes], mode="markers+text", showlegend=False,
        text=[codes.get(n, n) for n in nodes], textposition="middle right", textfont=dict(color=INK, size=12),
        marker=dict(size=20, color="#0d366b", line=dict(color="#fff", width=2)),
        customdata=[[n, s.company_name(n)] for n in nodes],
        hovertemplate="<b>%{customdata[1]}</b><br>ИНН %{customdata[0]}<extra></extra>"))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def page_groups(s):
    if not s.groups:
        st.info(t("no_groups"))
        return
    groups = s.groups
    if s.is_real:
        st.caption(t("groups_intro_real"))
        c = st.columns([1.2, 2, 3])
        types = {t("type_all"): None, t("type_pair"): "pair", t("type_triple"): "triple"}
        gtype = types[c[0].radio(t("group_type"), list(types), horizontal=True, key="group_type")]
        show_zero = c[1].checkbox(t("show_zero_groups"), value=False, key="show_zero")
        positive = [g for g in groups if (g["score"] or 0) > 0]
        groups = [g for g in groups if (show_zero or (g["score"] or 0) > 0) and (not gtype or g.get("type") == gtype)]
        if positive:
            st.markdown(f"#### {t('groups_map')}")
            st.caption(t("groups_map_hint"))
            chart(style(groups_map_figure(s, positive), 420))
        if not groups:
            st.info(t("no_groups"))
            return
    else:
        st.caption(t("groups_intro"))

    def label(g):
        kind = f" · {t(g['type'])}" if g.get("type") else ""
        return f"{g['group_id']}{kind} · {len(g['members'])} · {t('group_score').lower()} {(g['score'] or 0):.3f}"
    labels = {g["group_id"]: label(g) for g in groups[:1000]}
    by_label = {v: k for k, v in labels.items()}
    gid = by_label[st.selectbox(t("select_group"), list(by_label), key="group_pick")]
    g = s.group(gid)
    c = st.columns(4)
    c[0].metric(t("group_score"), f"{(g['score'] or 0):.3f}")
    c[1].metric(t("group_members"), len(g["members"]))
    c[2].metric(t("group_shared"), g.get("n_shared_tenders") or "—")
    if s.is_real:
        c[3].metric(t("cover_lots"), len(g.get("cover_lots") or []))

    left, right = st.columns([3, 2])
    with left:
        chart(style(network_figure(s, g), 520, t("graph_title")))
    with right:
        comp = g.get("components") or {}
        if comp:
            st.markdown(f"#### {t('components')}")
            keys = [k for k in ("directed_cover", "exact_buyer", "exact_winner", "ml") if k in comp]
            fig = go.Figure(go.Bar(
                x=[comp[k] for k in keys], y=[t(f"comp_{k}") for k in keys], orientation="h",
                marker_color=[SERIES[0] if comp[k] > 0 else NEUTRAL for k in keys],
                text=[f"{comp[k]:.3f}" for k in keys], textposition="outside", cliponaxis=False,
                hovertemplate="%{y}: %{x:.3f}<extra></extra>"))
            fig.update_yaxes(autorange="reversed")
            fig.update_xaxes(range=[0, 0.62])
            chart(style(fig, 200))
        st.markdown(f"#### {t('evidence')}")
        for ev in g["evidence"]:
            url = first_url(ev)
            link = f' <a href="{url}" target="_blank">[{t("protocol")}]</a>' if url else ""
            st.markdown(f'<div class="evidence">{strip_urls(ev)}{link}</div>', unsafe_allow_html=True)
        st.markdown(f"#### {t('members_table')}")
        m = s.companies[s.companies["company_id"].isin(g["members"])]
        cols = [c for c in ["company_id", "name", "region", "risk_score", "n_bids", "n_wins", "win_rate",
                            "director"] if c in m.columns]
        st.dataframe(m[cols], hide_index=True, width="stretch", column_config={
            "company_id": "ИНН" if s.is_real else "ID", "name": t("company_name"), "region": t("region"),
            "risk_score": st.column_config.ProgressColumn(t("risk_score"), min_value=0, max_value=1, format="%.2f"),
            "n_bids": t("n_bids"), "n_wins": t("n_wins"),
            "win_rate": st.column_config.NumberColumn(t("win_rate"), format="%.2f"),
            "director": t("director"), "address": t("address"), "phone": t("phone")})

    if s.is_real:
        shared = pd.DataFrame(s.shared_tenders(g))
        if "announce_date" in shared.columns:
            shared["announce_date"] = pd.to_datetime(shared["announce_date"], errors="coerce")
        if not shared.empty:
            st.markdown(f"#### {t('shared_lots')} ({len(shared)})")
            shared = shared.sort_values(["directed_cover", "tender_id"], ascending=[False, True]) \
                if "directed_cover" in shared.columns else shared
            cols = [c for c in ["tender_id", "directed_cover", "exact_field", "title", "customer_name",
                                "announce_date", "starting_price_uzs", "winning_bid", "winner_name", "n_bidders",
                                "risk_score", "protocol_url", "source_url"] if c in shared.columns]
            st.dataframe(shared[cols], hide_index=True, width="stretch", column_config={
                "tender_id": "ID", "directed_cover": st.column_config.CheckboxColumn(t("directed_cover")),
                "exact_field": st.column_config.CheckboxColumn(t("exact_field")),
                "title": st.column_config.TextColumn(t("title"), width="medium"), "customer_name": t("customer"),
                "announce_date": st.column_config.DateColumn(t("announce_date"), format="DD.MM.YYYY"),
                "starting_price_uzs": st.column_config.NumberColumn(t("starting_price"), format="%,.0f"),
                "winning_bid": st.column_config.NumberColumn(t("winning_bid"), format="%,.0f"),
                "winner_name": t("winner"), "n_bidders": t("n_bidders"),
                "risk_score": st.column_config.NumberColumn(t("risk_score"), format="%.3f"),
                "protocol_url": st.column_config.LinkColumn(t("protocol"), display_text="PDF ↗"),
                "source_url": st.column_config.LinkColumn("tender.mc.uz", display_text="↗")})

    wins = s.group_wins(g["members"])
    if not wins.empty and "announce_date" in wins.columns:
        st.markdown(f"#### {t('rotation')}")
        st.caption(t("rotation_hint"))
        wins = wins.assign(name=wins["bidder_id"].map(s.company_name))
        order = wins.groupby("name")["announce_date"].min().sort_values().index.tolist()
        fig = go.Figure(go.Scatter(
            x=wins["announce_date"], y=wins["name"], mode="markers",
            marker=dict(size=10, color=SERIES[0], line=dict(color="#fff", width=2), symbol="diamond"),
            customdata=wins[[c for c in ["tender_id", "procuring_entity", "region"] if c in wins.columns]].values,
            hovertemplate="%{y}<br>%{x|%d.%m.%Y}<br>%{customdata[0]}<br>%{customdata[1]}<extra></extra>"))
        fig.update_yaxes(categoryorder="array", categoryarray=order[::-1])
        chart(style(fig, 120 + 40 * len(order)))

    if not s.is_real:
        gt = s.group_tenders(g["members"])
        if not gt.empty:
            with st.expander(f"{t('group_tenders')} ({len(gt)})"):
                cols = [c for c in ["tender_id", "risk_score", "risk_level", "group_bidders", "region", "category",
                                    "procuring_entity", "announce_date", "winner_id"] if c in gt.columns]
                st.dataframe(gt[cols], hide_index=True, width="stretch")


def page_company(s):
    comp = s.companies
    if comp.empty:
        st.info(t("no_data"))
        return
    q = st.text_input(t("search_company"))
    f = comp
    if q:
        mask = comp["company_id"].str.contains(q, case=False, na=False)
        if "name" in comp.columns:
            mask |= comp["name"].astype(str).str.contains(q, case=False, na=False)
        f = comp[mask]
    if f.empty:
        st.warning(t("company_not_found"))
        return
    ids = f["company_id"].tolist()[:500]
    by_label = {f"{x} — {s.company_name(x)}": x for x in ids}
    cid = by_label[st.selectbox(t("company_card"), list(by_label))]
    c = s.company(cid)
    risk = c.get("risk_score")
    # Уровень компании — по рангу среди всех компаний (у скора компаний своя шкала).
    rank = int((comp["risk_score"] > risk).sum()) + 1 if "risk_score" in comp.columns and pd.notna(risk) else None
    pct = rank / len(comp) if rank else 1
    lvl = "high" if pct <= 0.1 else "medium" if pct <= 0.3 else "low"
    rank_txt = t("company_rank", rank=rank, n=len(comp)) if rank else ""
    st.markdown(f"### {md(s.company_name(cid))} &nbsp; {badge(lvl)} &nbsp; <span style='color:{INK2};font-size:1rem'>"
                f"{rank_txt}</span>", unsafe_allow_html=True)
    cols = st.columns(5)
    cols[0].metric(t("risk_score"), f"{risk:.3f}" if risk is not None and pd.notna(risk) else "—")
    cols[1].metric(t("n_bids"), int(c["n_bids"]) if pd.notna(c.get("n_bids")) else "—")
    cols[2].metric(t("n_wins"), int(c["n_wins"]) if pd.notna(c.get("n_wins")) else "—")
    cols[3].metric(t("win_rate"), f"{c['win_rate']:.0%}" if pd.notna(c.get("win_rate")) else "—")
    cols[4].metric(t("group_id"), c.get("group_id") or t("no_group"))
    info = [f"**{t(k)}:** {md(c[k])}" for k in ("director", "address", "phone", "location_status") if pd.notna(c.get(k))]
    if pd.notna(c.get("registration_date")):
        info.append(f"**{t('reg_date')}:** {c['registration_date']}")
    if pd.notna(c.get("region")):
        info.append(f"**{t('region')}:** {c['region']}")
    st.markdown(" · ".join(info))
    if s.is_real:
        st.caption(t("registry_warning"))
        cg = s.company_groups(cid)
        if cg:
            st.markdown(f"#### {t('company_groups')}")
            st.dataframe(pd.DataFrame([{
                "group_id": g["group_id"], "type": t(g.get("type", "pair")), "score": g["score"],
                "members": ", ".join(s.company_name(m) for m in g["members"] if m != cid),
                "n_shared_tenders": g.get("n_shared_tenders")} for g in cg]),
                hide_index=True, width="stretch", column_config={
                    "group_id": t("group_id"), "type": t("group_type"),
                    "score": st.column_config.NumberColumn(t("group_score"), format="%.3f"),
                    "members": t("members_table"), "n_shared_tenders": t("group_shared")})

    hist = s.company_history(cid)
    if not hist.empty and "announce_date" in hist.columns:
        left, right = st.columns([3, 2])
        with left:
            fig = go.Figure()
            for won, color, key in ((0, NEUTRAL, "lost"), (1, SERIES[0], "won")):
                h = hist[hist["is_winner"] == won]
                fig.add_trace(go.Scatter(
                    x=h["announce_date"], y=h["risk_score"], mode="markers", name=t(key),
                    marker=dict(size=9, color=color, line=dict(color="#fff", width=1.5)),
                    customdata=h[["tender_id"]].values,
                    hovertemplate="%{customdata[0]}<br>%{x|%d.%m.%Y}<br>" + t("risk_score") + ": %{y:.3f}<extra></extra>"))
            fig.update_yaxes(title=t("risk_score"), range=[0, 1.02])
            chart(style(fig, 340, t("history_chart")))
        with right:
            st.markdown(f"#### {t('company_partners')}")
            b = s.bids
            mine = b[b["bidder_id"] == cid]["tender_id"]
            co = b[b["tender_id"].isin(mine) & (b["bidder_id"] != cid)]
            top = co["bidder_id"].value_counts().head(10).rename_axis("company_id").reset_index(name="n")
            top["name"] = top["company_id"].map(s.company_name)
            st.dataframe(top[["company_id", "name", "n"]], hide_index=True, width="stretch",
                         column_config={"company_id": "ID", "name": t("company_name"), "n": t("group_shared")})
        with st.expander(f"{t('company_history')} ({len(hist)})"):
            hcols = [c for c in ["tender_id", "announce_date", "title", "procuring_entity", "bid_amount", "is_winner",
                                 "is_reserve", "is_disqualified", "risk_score", "risk_level", "protocol_url"]
                     if c in hist.columns] if s.is_real else list(hist.columns)
            st.dataframe(hist[hcols], hide_index=True, width="stretch", column_config={
                "protocol_url": st.column_config.LinkColumn(t("protocol"), display_text="PDF ↗")})

    st.markdown(f"#### {t('top_risky_companies')}")
    cols = [c for c in ["company_id", "name", "risk_score", "n_bids", "n_wins", "win_rate", "group_id"] if c in comp.columns]
    st.dataframe(comp[cols].head(20), hide_index=True, width="stretch", column_config={
        "company_id": "ID", "name": t("company_name"),
        "risk_score": st.column_config.ProgressColumn(t("risk_score"), min_value=0, max_value=1, format="%.3f"),
        "n_bids": t("n_bids"), "n_wins": t("n_wins"), "group_id": t("group_id"),
        "win_rate": st.column_config.NumberColumn(t("win_rate"), format="%.2f")})


def run_scoring(bids_df: pd.DataFrame, ten_df: pd.DataFrame | None, comp_df: pd.DataFrame | None):
    try:
        from bidrig.scoring import score_bids
    except Exception as e:  # noqa: BLE001
        st.error(t("core_missing", err=e))
        return
    try:
        with st.spinner(t("scoring_progress")):
            res = score_bids(bids_df, ten_df, comp_df, model_path=str(artifacts_dir() / "model.joblib"))
        st.session_state.score_result = res.sort_values("risk_score", ascending=False,
                                                        na_position="last").reset_index(drop=True)
    except Exception as e:  # noqa: BLE001
        st.error(t("scoring_error", err=f"{type(e).__name__}: {e}"))


def demo_sample(s) -> pd.DataFrame | None:
    if s.ok and s.is_real and s.bids is not None:  # архивные заявки лотов очереди + несколько низких
        q = s.scored["tender_id"].head(12)
        cols = ["tender_id", "company_stir", "bid_price_uzs", "is_winner", "is_reserve", "is_disqualified"]
        b = s.bids[s.bids["tender_id"].isin(q)]
        return b[[c for c in cols if c in b.columns]]
    sample_path = data_dir() / "bids.csv"
    if not sample_path.exists():
        return None
    bids = pd.read_csv(sample_path)
    keep = bids["tender_id"].drop_duplicates().tail(50)
    return bids[bids["tender_id"].isin(keep)]


def page_score(s):
    real = s.ok and s.is_real
    st.caption(t("score_intro_real") if real else t("score_intro"))
    sample = demo_sample(s)
    model_path = artifacts_dir() / "model.joblib"
    if not model_path.exists():
        st.warning(t("no_model", path=model_path))
    c1, c2, c3 = st.columns(3)
    up_bids = c1.file_uploader(t("upload_bids_real") if real else t("upload_bids"), type=["csv"])
    up_tenders = c2.file_uploader(t("upload_tenders"), type=["csv"])
    up_comp = c3.file_uploader(t("upload_companies"), type=["csv"])
    b1, b2, b3 = st.columns([1, 1, 3])
    if b1.button(t("run_scoring"), type="primary", disabled=up_bids is None):
        try:
            dt = str if real else None  # ИНН и номера лотов — строки
            bids_df = pd.read_csv(io.BytesIO(up_bids.getvalue()), dtype=dt)
            ten_df = pd.read_csv(io.BytesIO(up_tenders.getvalue()), dtype=dt) if up_tenders else None
            comp_df = pd.read_csv(io.BytesIO(up_comp.getvalue()), dtype=dt) if up_comp else None
        except Exception as e:  # noqa: BLE001
            st.error(t("scoring_error", err=f"{type(e).__name__}: {e}"))
        else:
            run_scoring(bids_df, ten_df, comp_df)
    if sample is not None:
        if b2.button(t("run_demo"), help=t("run_demo_help_real") if real else t("run_demo_help")):
            run_scoring(sample, None, None)
        b3.download_button(t("sample_download"), sample.to_csv(index=False).encode("utf-8"), "sample_bids.csv", "text/csv")
    res = st.session_state.get("score_result")
    if res is None:
        return
    n_high = int((res["risk_level"] == "high").sum()) if "risk_level" in res.columns else 0
    st.success(t("scoring_done", n=len(res), h=n_high))
    view = res.drop(columns=[c for c in ["explanation"] if c in res.columns])
    if "top_reasons" in view.columns:
        view["top_reasons"] = view["top_reasons"].fillna("").map(
            lambda x: " | ".join(strip_urls(r) for r in str(x).split("|") if r.strip()))
    front = [c for c in ["tender_id", "risk_score", "risk_level", "top_reasons"] if c in view.columns]
    view = view[front + [c for c in view.columns if c not in front]]
    st.dataframe(view, hide_index=True, width="stretch", height=380, column_config={
        "risk_score": st.column_config.ProgressColumn(t("risk_score"), min_value=0, max_value=1, format="%.3f"),
        "top_reasons": st.column_config.TextColumn(t("reasons"), width="large")})
    out = res.copy()
    if "explanation" in out.columns:
        out["explanation"] = out["explanation"].map(lambda v: json.dumps(v, ensure_ascii=False, default=str)
                                                    if isinstance(v, (list, dict)) else v)
    st.download_button(t("download_result"), out.to_csv(index=False).encode("utf-8-sig"), "bidrig_scores.csv",
                       "text/csv", type="primary")


METRIC_NAMES = {"roc_auc": "ROC-AUC", "pr_auc": "PR-AUC", "precision_at_50": "Precision@50",
                "precision_at_100": "Precision@100", "f1": "F1", "threshold": "Порог"}


def metrics_block(tbl: pd.DataFrame, best: str | None):
    def name(m):
        key = model_label_key(m)
        label = t(key) if key else m
        return f"★ {label}" if m == best else label
    order = {"model_ml": 0, "model_rules": 1, "model_iforest": 2, "model_random": 3}
    tbl = tbl.loc[sorted(tbl.index, key=lambda m: order.get(model_label_key(m), 9))].copy()
    colors = [MODEL_COLORS.get(model_label_key(m), NEUTRAL) for m in tbl.index]
    tbl.index = [name(m) for m in tbl.index]
    main = [c for c in tbl.columns if c != "threshold" and tbl[c].between(0, 1).all()]
    show = tbl[main + [c for c in tbl.columns if c not in main]].rename(columns=METRIC_NAMES)
    st.dataframe(show.style.format("{:.3f}").highlight_max(axis=0, subset=[METRIC_NAMES.get(c, c) for c in main],
                                                          color="#cde2fb"), width="stretch")
    fig = go.Figure()
    for color, (m, row) in zip(colors, tbl.iterrows()):
        fig.add_bar(x=[METRIC_NAMES.get(c, c) for c in main], y=row[main], name=m, marker_color=color,
                    text=[f"{v:.2f}" for v in row[main]], textposition="outside",
                    hovertemplate=f"{m}<br>%{{x}}: %{{y:.3f}}<extra></extra>")
    fig.update_layout(barmode="group", bargroupgap=0.08)
    fig.update_yaxes(range=[0, 1.12], title=t("metric"))
    chart(style(fig, 400, t("metrics_chart")))


METHOD_KEYS = {"gradient_boosting": "Бустинг", "logistic_regression": "Логистическая регрессия", "rule_based": "Правила"}
METHOD_COLORS = {"gradient_boosting": SERIES[0], "logistic_regression": SERIES[2], "rule_based": SERIES[1]}
COUNTRIES = {"Switzerland": "Швейцария", "Japan": "Япония", "Italy": "Италия"}


def country_table(section: dict) -> pd.DataFrame:
    rows = []
    for country, info in (section or {}).items():
        if not isinstance(info, dict):
            continue
        base = {t("q_country"): COUNTRIES.get(country, country),
                t("q_rows"): f"{info.get('n_test', 0)} / {info.get('positives', '—')}"}
        if not info.get("models"):
            rows.append({**base, t("q_method"): f"{t('q_unavailable')}: {info.get('reason', '')}"})
            continue
        for method, v in info["models"].items():
            rows.append({**base, t("q_method"): METHOD_KEYS.get(method, method),
                         "ROC-AUC": v.get("roc_auc"), "AP": v.get("pr_auc"), "P@50": v.get("precision_at_50"),
                         "P@100": v.get("precision_at_100"), "F1": v.get("f1")})
    df = pd.DataFrame(rows)
    for c in ("ROC-AUC", "AP", "P@50", "P@100", "F1"):
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def page_quality_real(s, m: dict):
    st.caption(t("quality_intro_real") + f" [Mendeley]({m.get('source', '')})")
    macro = m.get("models") or {}
    dep = m.get("deployment_model")
    c = st.columns(len(macro) or 1)
    for col, (method, v) in zip(c, macro.items()):
        with col:
            star = "★ " if method == dep else ""
            kpi(f"{star}{METHOD_KEYS.get(method, method)}", f"{v.get('roc_auc', 0):.3f}",
                f"{t('q_macro')}: ROC-AUC · AP {v.get('pr_auc', 0):.3f}")
    if dep:
        st.caption(t("q_deploy", m=METHOD_KEYS.get(dep, dep)) + (f" — {m.get('deployment_rationale')}"
                                                                 if m.get("deployment_rationale") else ""))
    st.markdown(f"#### {t('q_loco')}")
    loco = country_table(m.get("leave_one_country_out"))
    num = [c for c in ["ROC-AUC", "AP", "P@50", "P@100", "F1"] if c in loco.columns]
    st.dataframe(loco.style.format("{:.3f}", subset=num, na_rep="—"), hide_index=True, width="stretch")
    fig = go.Figure()
    for method in METHOD_KEYS:
        xs, ys = [], []
        for country, info in (m.get("leave_one_country_out") or {}).items():
            v = ((info or {}).get("models") or {}).get(method)
            if v:
                xs.append(COUNTRIES.get(country, country))
                ys.append(v.get("pr_auc"))
        if xs:
            fig.add_bar(x=xs, y=ys, name=METHOD_KEYS[method], marker_color=METHOD_COLORS[method],
                        text=[f"{y:.2f}" for y in ys], textposition="outside",
                        hovertemplate=f"{METHOD_KEYS[method]}<br>%{{x}}: AP %{{y:.3f}}<extra></extra>")
    prev = [(COUNTRIES.get(c, c), (i or {}).get("prevalence")) for c, i in (m.get("leave_one_country_out") or {}).items()]
    for x, p in prev:
        if p is not None:
            fig.add_scatter(x=[x], y=[p], mode="markers", marker=dict(symbol="line-ew-open", size=46, color=INK2),
                            showlegend=False, hovertemplate=f"{x}: доля положительных {p:.1%}<extra></extra>")
    fig.update_layout(barmode="group")
    fig.update_yaxes(range=[0, 1.05], title="AP")
    chart(style(fig, 360, t("q_ap_chart")))

    st.markdown(f"#### {t('q_gkf')}")
    gkf = country_table(m.get("group_kfold"))
    num = [c for c in ["ROC-AUC", "AP", "P@50", "P@100", "F1"] if c in gkf.columns]
    st.dataframe(gkf.style.format("{:.3f}", subset=num, na_rep="—"), hide_index=True, width="stretch")
    if m.get("group_kfold_method"):
        st.caption(m["group_kfold_method"])

    uz = m.get("uzbekistan") or {}
    lv = uz.get("risk_levels") or {}
    st.markdown(f"### {t('q_uz_title')}")
    st.warning(t("q_uz_text", n=uz.get("n_scored", "—"), h=lv.get("high", 0), m=lv.get("medium", 0)))
    left, right = st.columns(2)
    with left:
        st.markdown(f"#### {t('q_why_ml')}")
        st.markdown(t("q_why_ml_text"))
        shift = (m.get("distribution_shift") or {})
        rows = []
        for market, feats in shift.items():
            f = (feats or {}).get("median3cvbid") or {}
            if f:
                rows.append({t("q_market"): COUNTRIES.get(market, market),
                             t("q_ref_median"): f.get("reference_median"), t("q_uz_median"): f.get("uz_median"),
                             "KS": f.get("ks"), t("q_outside"): f.get("outside_p05_p95")})
        if rows:
            st.caption(t("q_shift"))
            df = pd.DataFrame(rows)
            st.dataframe(df.style.format({t("q_ref_median"): "{:.2f}", t("q_uz_median"): "{:.2f}", "KS": "{:.3f}",
                                          t("q_outside"): "{:.1%}"}), hide_index=True, width="stretch")
    with right:
        th = uz.get("thresholds") or {}
        st.markdown(f"#### {t('q_formula')}")
        st.markdown(t("q_formula_text", m=th.get("medium", "—"), h=th.get("high", "—")))
        w = uz.get("weights") or {}
        if w:
            wt = pd.DataFrame([{t("q_signal"): feature_label(k), t("q_weight"): v} for k, v in w.items()])
            st.dataframe(wt.style.format({t("q_weight"): "{:.2f}"}), hide_index=True, width="stretch")
    with st.expander(t("metrics_raw")):
        st.json(m, expanded=False)


def page_quality(s):
    m = s.metrics
    if not m:
        st.info(t("no_metrics"))
        return
    if "leave_one_country_out" in m:
        page_quality_real(s, m)
        return
    st.caption(t("quality_intro"))
    best = m.get("best_model")
    split = m.get("split") if isinstance(m.get("split"), dict) else {}
    if split:
        cols = st.columns(len(split))
        for col, (part, info) in zip(cols, split.items()):
            if isinstance(info, dict):
                with col:
                        kpi(t(f"split_{part}") if f"split_{part}" in TEXTS_RU else part,
                        f"{info.get('n', '—'):,}".replace(",", " "),
                        t("split_sub", start=info.get("start", "?"), end=info.get("end", "?"),
                          prev=info.get("prevalence", 0)))
        st.write("")
    tabs = [(k, t(f"metrics_{k}")) for k in ("models", "validation") if isinstance(m.get(k), dict)]
    if tabs:
        for (key, _), tab in zip(tabs, st.tabs([lbl for _, lbl in tabs])):
            with tab:
                tbl = metrics_table({key: m[key]})
                if not tbl.empty:
                    metrics_block(tbl, best)
    else:
        tbl = metrics_table(m)
        if not tbl.empty:
            metrics_block(tbl, best)
    fi = m.get("feature_importance")
    if isinstance(fi, dict) and fi:
        imp = pd.Series(fi, dtype=float).sort_values().tail(15)
        fig = go.Figure(go.Bar(x=imp.values, y=[feature_label(f) for f in imp.index], orientation="h",
                               marker_color=SERIES[0], customdata=imp.index,
                               hovertemplate="%{customdata}<br>%{x:.3f}<extra></extra>"))
        fig.update_xaxes(title=t("importance_x"))
        chart(style(fig, 120 + 26 * len(imp), t("importance_title")))
    with st.expander(t("metrics_raw")):
        st.json(m)


def page_agent(s):
    st.caption(t("agent_intro"))
    try:
        from app import agent
    except Exception as e:  # noqa: BLE001
        st.error(t("agent_unavailable", err=f"{type(e).__name__}: {e}"))
        return
    try:
        agent.ensure_ready()
        ready, why = True, ""
    except Exception as e:  # noqa: BLE001 — AgentConfigError: нет ключа или SDK
        ready, why = False, str(e)

    msgs = st.session_state.setdefault("agent_msgs", [])
    st.markdown(f"#### {t('agent_examples')}")
    picked = None
    if ready:
        for i, q in enumerate(AGENT_EXAMPLES):
            if st.button(q, key=f"agent_ex_{i}"):
                picked = q
    else:
        st.markdown("\n".join(f"- {q}" for q in AGENT_EXAMPLES))

    if not ready:
        st.warning(t("agent_no_key"))
        if "ANTHROPIC_API_KEY" not in why:  # другая причина (нет SDK) — показываем как есть
            st.caption(why)
        with st.container(border=True):
            st.markdown(f"#### {t('agent_tools')}")
            presets = {
                "get_lot": {"tender_id": "MC-293439"},
                "find_lots_with_companies": {"stirs": ["306587809", "310795589"]},
                "get_risk": {"group_id": "G0001"},
                "get_company": {"stir_or_name": "306587809"},
                "top_pairs": {"limit": 5},
                "search_lots": {"region": "Хорезмская область", "complete_only": True, "limit": 5},
            }
            names = [n for n in presets if n in getattr(agent, "TOOL_FUNCS", presets)]
            c1, c2, c3 = st.columns([1.2, 3, 0.8])
            name = c1.selectbox(t("agent_tool"), names, key="agent_tool")
            args = c2.text_input(t("agent_tool_args"), json.dumps(presets[name], ensure_ascii=False),
                                 key=f"agent_args_{name}")
            c3.write("")
            if c3.button(t("agent_tool_run"), key="agent_tool_run", type="primary"):
                try:
                    st.session_state.agent_tool_result = agent.run_tool(name, json.loads(args or "{}"))
                except Exception as e:  # noqa: BLE001
                    st.session_state.agent_tool_result = {"error": f"{type(e).__name__}: {e}"}
            res = st.session_state.get("agent_tool_result")
            if res is not None:
                for u in (res.get("sources") or [])[:5] if isinstance(res, dict) else []:
                    st.markdown(f"- [{u}]({u})")
                st.json(res, expanded=1)
        return

    if msgs and st.button(t("agent_clear"), key="agent_clear"):
        st.session_state.agent_msgs = msgs = []
    for msg in msgs:
        with st.chat_message(msg["role"]):
            st.markdown(md(msg["content"]))
            for u in msg.get("sources", [])[:8]:
                st.caption(f"[{u}]({u})")
    prompt = st.chat_input(t("agent_input")) or picked
    if not prompt:
        return
    msgs.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    history = [{"role": m["role"], "content": m["content"]} for m in msgs]
    with st.chat_message("assistant"):
        status = st.status(t("agent_working"), expanded=False)
        final: dict = {}

        def text_events():
            for ev in agent.chat_stream(history):
                if ev["type"] == "text":
                    yield ev["text"]
                elif ev["type"] == "tool_call":
                    status.write(f"🔧 `{ev['name']}` {json.dumps(ev.get('input', {}), ensure_ascii=False)} — "
                                 f"{ev.get('summary', '')}")
                elif ev["type"] == "done":
                    final.update(ev)
        try:
            st.write_stream(text_events())
        except Exception as e:  # noqa: BLE001
            status.update(state="error")
            st.error(t("agent_error", err=f"{type(e).__name__}: {e}"))
            msgs.pop()
            return
        status.update(state="complete")
        sources = final.get("sources", [])
        if sources:
            st.markdown(f"**{t('agent_sources')}:**")
            for u in sources[:8]:
                st.caption(f"[{u}]({u})")
    msgs.append({"role": "assistant", "content": final.get("answer", ""), "sources": sources})


PAGES = {
    "page_overview": page_overview,
    "page_tenders": page_tenders,
    "page_groups": page_groups,
    "page_company": page_company,
    "page_score": page_score,
    "page_quality": page_quality,
    "page_agent": page_agent,
}


def main():
    with st.sidebar:
        st.markdown("## ⚖️ UzBrias")
        st.caption(t("app_subtitle"))
        langs = available_langs()
        if len(langs) > 1:
            st.selectbox(t("lang"), langs, key="lang", format_func=str.upper)
        keys = list(PAGES)
        labels = [t(k) for k in keys]
        goto = st.session_state.pop("goto_page", None)  # переход из карточки лота в чат агента
        if goto in PAGES:
            st.query_params["page"] = goto
            st.session_state[f"nav_{st.session_state.lang}"] = t(goto)
        qp = st.query_params.get("page")
        label = st.radio(t("nav_header"), labels, index=keys.index(qp) if qp in PAGES else 0,
                         key=f"nav_{st.session_state.lang}")
        page = keys[labels.index(label)]
        st.markdown(f'<div class="disclaimer">{t("disclaimer")}</div>', unsafe_allow_html=True)

    s = load_store()
    st.title(t(page))
    if page == "page_overview":
        st.caption(t("app_title"))
    if not s.ok and page not in ("page_score", "page_agent"):
        st.error(t("no_artifacts", path=s.path))
        return
    st.query_params["page"] = page
    PAGES[page](s)
    st.sidebar.caption((t("source_real") if s.is_real else t("source_synth")) + " · " + t("data_source", path=s.path))


main()
