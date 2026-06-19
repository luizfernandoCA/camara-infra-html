from __future__ import annotations

import html
import json
import math
from pathlib import Path

import pandas as pd


ROOT = Path("/Users/luizfernandodecamargoalves/outputs/camara-infra-html")
XLSX = Path("/Users/luizfernandodecamargoalves/Downloads/Mun_Faixa_de_Fronteira_Cidades_Gemeas_2024.xlsx")
GEOJSON = ROOT / "data" / "ro_municipios.geojson"
OUT = ROOT / "camara-infraestrutura-desenvolvimento-ro.html"


def fmt_area(value: float) -> str:
    return f"{value:,.0f}".replace(",", ".")


def collect_points(geom):
    if geom["type"] == "Polygon":
        for ring in geom["coordinates"]:
            for lon, lat in ring:
                yield lon, lat
    elif geom["type"] == "MultiPolygon":
        for poly in geom["coordinates"]:
            for ring in poly:
                for lon, lat in ring:
                    yield lon, lat


def make_projector(features, width=860, height=690, pad=28):
    points = [pt for f in features for pt in collect_points(f["geometry"])]
    min_lon = min(x for x, _ in points)
    max_lon = max(x for x, _ in points)
    min_lat = min(y for _, y in points)
    max_lat = max(y for _, y in points)
    scale = min((width - pad * 2) / (max_lon - min_lon), (height - pad * 2) / (max_lat - min_lat))
    xoff = (width - (max_lon - min_lon) * scale) / 2
    yoff = (height - (max_lat - min_lat) * scale) / 2

    def project(lon, lat):
        x = xoff + (lon - min_lon) * scale
        y = height - (yoff + (lat - min_lat) * scale)
        return x, y

    return project


def ring_to_path(ring, project):
    parts = []
    for idx, (lon, lat) in enumerate(ring):
        x, y = project(lon, lat)
        parts.append(("M" if idx == 0 else "L") + f"{x:.1f},{y:.1f}")
    return " ".join(parts) + " Z"


def geom_to_path(geom, project):
    if geom["type"] == "Polygon":
        return " ".join(ring_to_path(r, project) for r in geom["coordinates"])
    if geom["type"] == "MultiPolygon":
        return " ".join(ring_to_path(r, project) for poly in geom["coordinates"] for r in poly)
    return ""


def centroid(geom, project):
    pts = list(collect_points(geom))
    lon = sum(x for x, _ in pts) / len(pts)
    lat = sum(y for _, y in pts) / len(pts)
    return project(lon, lat)


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    df = pd.read_excel(XLSX, sheet_name="Faixa de Fronteira - Município ")
    df["CD_MUN"] = df["CD_MUN"].astype(str)
    selected = set(df["CD_MUN"])
    row_by_code = df.set_index("CD_MUN").to_dict("index")
    features = json.loads(GEOJSON.read_text())["features"]
    project = make_projector(features)

    paths = []
    labels = []
    priority_codes = {
        "1100205",
        "1100106",
        "1100338",
        "1100080",
        "1100304",
        "1101468",
        "1101492",
        "1100015",
    }
    for feat in features:
        code = str(feat["properties"]["codarea"])
        in_band = code in selected
        name = row_by_code[code]["NM_MUN"] if in_band else ""
        cls = "mun selected" if in_band else "mun"
        if in_band and str(row_by_code[code]["TOCA_LIM"]).upper() == "SIM":
            cls += " border-touch"
        title = html.escape(name or code)
        if in_band:
            rec = row_by_code[code]
            paths.append(
                f'<path class="{cls}" data-code="{code}" data-name="{title}" '
                f'data-area="{fmt_area(float(rec["AREA INT"]))}" '
                f'data-touch="{html.escape(str(rec["TOCA_LIM"]))}" '
                f'data-sede="{html.escape(str(rec["FAIXA_SEDE"]))}" '
                f'd="{geom_to_path(feat["geometry"], project)}"><title>{title}</title></path>'
            )
        else:
            paths.append(f'<path class="{cls}" data-code="{code}" data-name="{title}" d="{geom_to_path(feat["geometry"], project)}"><title>{title}</title></path>')
        if code in priority_codes:
            x, y = centroid(feat["geometry"], project)
            labels.append(f'<text x="{x:.1f}" y="{y:.1f}" class="map-label">{html.escape(name)}</text>')

    municipalities = sorted(df["NM_MUN"].tolist())
    total_area = float(df["AREA INT"].sum())
    touch_count = int((df["TOCA_LIM"].astype(str).str.upper() == "SIM").sum())
    sede_count = int((df["FAIXA_SEDE"].astype(str).str.lower() == "sim").sum())
    gem_count = int(df["CID_GEMEA"].notna().sum())
    top_area = df.sort_values("AREA INT", ascending=False).head(4)
    chips = "".join(f"<span>{html.escape(x)}</span>" for x in municipalities)
    top_rows = "".join(
        f"<div><strong>{html.escape(str(r['NM_MUN']))}</strong><span>{fmt_area(float(r['AREA INT']))} km² na faixa</span></div>"
        for _, r in top_area.iterrows()
    )
    municipality_cards = "".join(
        f"<div class='mun-card'><strong>{html.escape(str(r['NM_MUN']))}</strong><span>{fmt_area(float(r['AREA INT']))} km² na faixa · limite: {html.escape(str(r['TOCA_LIM']))}</span></div>"
        for _, r in df.sort_values("NM_MUN").iterrows()
    )
    brand_bar = """
      <div class="brand-strip">
        <div class="brand-mark gov"><img src="assets/governo-rondonia.png" alt="Governo do Estado de Rondônia"><span>Governo de Rondônia</span></div>
        <div class="brand-mark sepog"><img src="assets/sepog-logo.png" alt="SEPOG Rondônia"></div>
        <div class="brand-mark dam"><img src="assets/dam-logo-crop.png" alt="Diretoria de Ações Municipalistas"></div>
      </div>
    """

    html_doc = f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Câmara Temática de Infraestrutura e Desenvolvimento Econômico | NEIFRO Rondônia</title>
  <style>
    :root {{
      --ink: #07111f;
      --muted: #5d6978;
      --paper: #f7fbff;
      --cyan: #00b8ff;
      --blue: #1555ff;
      --green: #00c46a;
      --lime: #d7ff3f;
      --orange: #ff8a18;
      --coral: #ff4d5e;
      --violet: #7b3ff2;
      --line: rgba(7,17,31,.14);
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-snap-type: y mandatory; background: #06111f; }}
    body {{ margin: 0; color: var(--ink); background:
      radial-gradient(circle at 12% 8%, rgba(0,184,255,.34), transparent 26rem),
      radial-gradient(circle at 88% 15%, rgba(255,138,24,.28), transparent 25rem),
      linear-gradient(135deg, #07111f 0%, #10213d 42%, #07111f 100%);
      overflow-x: hidden;
    }}
    body::before {{
      content: ""; position: fixed; inset: -20%; pointer-events: none; opacity: .38;
      background: conic-gradient(from 150deg, rgba(0,184,255,.16), rgba(215,255,63,.13), rgba(255,77,94,.14), rgba(21,85,255,.16), rgba(0,184,255,.16));
      filter: blur(70px); animation: drift 16s linear infinite; z-index: 0;
    }}
    @keyframes drift {{ to {{ transform: rotate(360deg) scale(1.05); }} }}
    .deck {{ position: relative; z-index: 1; }}
    .slide {{
      min-height: 100vh; scroll-snap-align: start; display: grid; place-items: center; padding: 38px;
    }}
    .canvas {{
      width: min(1440px, 100%); height: min(810px, calc(100vh - 76px)); border-radius: 28px;
      background: linear-gradient(135deg, rgba(255,255,255,.96), rgba(240,248,255,.92));
      box-shadow: 0 30px 90px rgba(0,0,0,.34), inset 0 1px 0 rgba(255,255,255,.7);
      overflow: hidden; position: relative; isolation: isolate; border: 1px solid rgba(255,255,255,.45);
    }}
    .canvas::after {{
      content: ""; position: absolute; inset: 0; pointer-events: none; opacity: .08;
      background-image: linear-gradient(rgba(7,17,31,.28) 1px, transparent 1px), linear-gradient(90deg, rgba(7,17,31,.24) 1px, transparent 1px);
      background-size: 42px 42px;
    }}
    .content {{ position: relative; z-index: 2; padding: 58px 64px; height: 100%; }}
    .brand-strip {{ position:absolute; right: 56px; top: 24px; z-index: 4; display:flex; align-items:center; gap: 12px; padding: 8px 10px; border-radius: 18px; background: rgba(255,255,255,.78); border:1px solid rgba(7,17,31,.08); box-shadow: 0 12px 34px rgba(14,32,62,.08); backdrop-filter: blur(10px); }}
    .brand-mark {{ height: 38px; display:flex; align-items:center; justify-content:center; }}
    .brand-mark img {{ display:block; max-height: 100%; max-width: 152px; object-fit: contain; }}
    .brand-mark.gov {{ gap: 8px; font-weight: 880; color:#163260; font-size: 12px; text-transform: uppercase; line-height: 1.05; }}
    .brand-mark.gov img {{ width: 30px; }}
    .brand-mark.sepog img {{ max-width: 68px; }}
    .brand-mark.dam img {{ max-width: 150px; mix-blend-mode: multiply; }}
    .kicker {{ color: var(--blue); text-transform: uppercase; font-weight: 850; letter-spacing: .16em; font-size: 13px; }}
    h1, h2, h3, p {{ margin: 0; letter-spacing: 0; }}
    h1 {{ max-width: 980px; font-size: clamp(50px, 6.3vw, 100px); line-height: .92; font-weight: 920; }}
    h2 {{ font-size: clamp(38px, 4.5vw, 68px); line-height: .96; font-weight: 910; max-width: 980px; }}
    h3 {{ font-size: 25px; line-height: 1.05; font-weight: 880; }}
    p {{ color: var(--muted); font-size: 20px; line-height: 1.42; max-width: 780px; }}
    .accent {{ background: linear-gradient(90deg, var(--blue), var(--green), var(--orange)); -webkit-background-clip: text; color: transparent; }}
    .hero-grid {{ display: grid; grid-template-columns: 1.05fr .95fr; gap: 42px; align-items: center; min-height: inherit; }}
    .hero-orbit {{ position: relative; height: 540px; }}
    .ring {{ position:absolute; inset: 38px; border: 2px solid rgba(21,85,255,.18); border-radius: 50%; animation: pulse 4s ease-in-out infinite; }}
    .ring:nth-child(2) {{ inset: 92px; border-color: rgba(0,196,106,.24); animation-delay: -1.4s; }}
    .ring:nth-child(3) {{ inset: 148px; border-color: rgba(255,138,24,.25); animation-delay: -2.5s; }}
    @keyframes pulse {{ 50% {{ transform: scale(1.04); opacity: .58; }} }}
    .node {{ position: absolute; padding: 16px 18px; border-radius: 18px; color: #fff; font-weight: 850; box-shadow: 0 18px 42px rgba(0,0,0,.18); }}
    .node.a {{ left: 8%; top: 18%; background: var(--blue); }}
    .node.b {{ right: 3%; top: 32%; background: var(--green); color: #062014; }}
    .node.c {{ left: 25%; bottom: 13%; background: var(--coral); }}
    .node.d {{ right: 22%; bottom: 4%; background: var(--orange); color: #221000; }}
    .badge-row {{ display:flex; flex-wrap: wrap; gap: 12px; margin-top: 28px; }}
    .badge-row span {{ padding: 10px 14px; border-radius: 999px; background: rgba(21,85,255,.09); border:1px solid rgba(21,85,255,.18); font-weight: 750; color:#17366d; }}
    .metric-strip {{ display:grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-top: 38px; }}
    .metric {{ padding: 24px; border-radius: 22px; background: #fff; border: 1px solid var(--line); box-shadow: 0 18px 42px rgba(14,32,62,.08); }}
    .metric strong {{ display:block; font-size: 42px; line-height: 1; }}
    .metric span {{ display:block; color: var(--muted); margin-top: 8px; font-weight: 720; }}
    .split {{ display:grid; grid-template-columns: .9fr 1.1fr; gap: 34px; align-items:center; min-height: inherit; }}
    .issue-stack {{ display:grid; gap: 18px; }}
    .issue {{ display:grid; grid-template-columns: 70px 1fr; gap: 18px; align-items:center; background:#fff; border:1px solid var(--line); border-radius: 24px; padding: 22px; box-shadow: 0 16px 40px rgba(14,32,62,.08); }}
    .issue i {{ display:grid; place-items:center; width: 70px; height:70px; border-radius: 18px; font-style: normal; font-weight:900; background: linear-gradient(135deg, var(--coral), var(--orange)); color:#fff; font-size: 26px; }}
    .fusion {{ display:grid; grid-template-columns: 1fr 120px 1fr; align-items:center; gap: 24px; margin-top: 44px; }}
    .pillar {{ min-height: 250px; border-radius: 28px; padding: 30px; color: #fff; display:flex; flex-direction:column; justify-content:space-between; box-shadow: 0 20px 54px rgba(0,0,0,.18); }}
    .pillar.one {{ background: linear-gradient(145deg, #1555ff, #00b8ff); }}
    .pillar.two {{ background: linear-gradient(145deg, #00c46a, #d7ff3f); color:#082114; }}
    .plus {{ display:grid; place-items:center; width: 120px; height:120px; border-radius: 50%; background: #07111f; color:#fff; font-size:58px; font-weight:900; box-shadow: 0 20px 52px rgba(7,17,31,.24); }}
    .action-grid {{ display:grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-top: 34px; }}
    .action {{ min-height: 178px; padding: 22px; border-radius: 22px; background: #fff; border: 1px solid var(--line); position:relative; overflow:hidden; }}
    .action::before {{ content: attr(data-n); position:absolute; right: 14px; top: 8px; font-size: 64px; font-weight: 950; color: rgba(21,85,255,.08); }}
    .action strong {{ display:block; font-size: 20px; margin-bottom: 10px; }}
    .governance {{ display:grid; grid-template-columns: 1.1fr .9fr; gap: 32px; align-items:center; margin-top: 28px; }}
    .hub {{ position:relative; height: 510px; border-radius: 28px; background: linear-gradient(135deg, #07111f, #142b4f); overflow:hidden; }}
    .hub::before {{ content:""; position:absolute; inset: 44px; border-radius: 50%; border: 1px dashed rgba(255,255,255,.26); animation: spin 18s linear infinite; }}
    @keyframes spin {{ to {{ transform: rotate(360deg); }} }}
    .hub-center {{ position:absolute; left:50%; top:50%; transform:translate(-50%,-50%); width: 190px; height:190px; border-radius:50%; display:grid; place-items:center; text-align:center; background: linear-gradient(135deg, var(--lime), var(--green)); color:#07111f; font-weight: 930; box-shadow: 0 20px 60px rgba(0,196,106,.25); }}
    .hub-tag {{ position:absolute; color:#fff; background: rgba(255,255,255,.12); border:1px solid rgba(255,255,255,.22); padding: 14px 16px; border-radius: 16px; backdrop-filter: blur(10px); font-weight: 800; max-width: 210px; }}
    .hub-tag.t1 {{ left: 34px; top: 54px; }} .hub-tag.t2 {{ right: 38px; top: 78px; }} .hub-tag.t3 {{ left: 48px; bottom: 70px; }} .hub-tag.t4 {{ right: 46px; bottom: 56px; }}
    .orgs {{ display:flex; flex-wrap:wrap; gap:10px; margin-top: 16px; }}
    .orgs span {{ background:#07111f; color:#fff; padding:10px 12px; border-radius:999px; font-weight:820; font-size:14px; }}
    .map-layout {{ display:grid; grid-template-columns: 1.08fr .92fr; gap: 26px; align-items:start; }}
    .map-card {{ background: linear-gradient(145deg, #08203c, #07111f); border-radius: 30px; padding: 18px; box-shadow: 0 24px 64px rgba(0,0,0,.22); }}
    svg.map {{ width: 100%; height: auto; display:block; overflow:visible; }}
    .mun {{ fill: rgba(255,255,255,.13); stroke: rgba(255,255,255,.32); stroke-width: 1.1; transition: fill .25s, opacity .25s, stroke-width .25s; }}
    .selected {{ fill: url(#frontierGrad); stroke: rgba(255,255,255,.82); stroke-width: 1.5; filter: drop-shadow(0 4px 8px rgba(0,184,255,.28)); cursor: pointer; }}
    .selected:hover, .selected.is-active {{ opacity: 1; stroke: #fff; stroke-width: 3; filter: drop-shadow(0 0 12px rgba(215,255,63,.72)); }}
    .border-touch {{ stroke: #d7ff3f; stroke-width: 2.4; }}
    .map-label {{ fill:#fff; font-size: 13px; font-weight: 850; paint-order: stroke; stroke:#07111f; stroke-width: 4px; stroke-linejoin: round; pointer-events:none; }}
    .legend {{ display:flex; gap: 14px; color:#d9efff; font-weight:750; flex-wrap:wrap; margin: 10px 8px 0; }}
    .legend i {{ display:inline-block; width:14px; height:14px; border-radius:4px; margin-right:6px; vertical-align:-2px; }}
    .side-panel {{ display:grid; gap: 18px; }}
    .map-inspector {{ display:grid; gap: 8px; padding: 16px 18px; border-radius: 18px; background:#07111f; color:#fff; box-shadow: 0 18px 42px rgba(7,17,31,.18); }}
    .map-inspector strong {{ font-size: 24px; line-height: 1.05; }}
    .map-inspector span {{ color:#d9efff; font-weight:760; }}
    .top-list {{ display:grid; gap: 10px; }}
    .top-list div {{ display:flex; justify-content:space-between; gap: 16px; padding: 15px 16px; border-radius: 16px; background:#fff; border:1px solid var(--line); }}
    .top-list span {{ color:var(--muted); font-weight:760; text-align:right; }}
    .chips {{ display:flex; flex-wrap:wrap; gap: 8px; max-height: 215px; overflow:hidden; }}
    .chips span {{ font-size: 12px; font-weight: 780; padding: 7px 9px; border-radius: 999px; background: rgba(0,184,255,.11); color:#12315b; }}
    .map-layout h2 {{ font-size: clamp(34px, 3.7vw, 58px); }}
    .map-layout .metric {{ padding: 20px 24px; border-radius: 18px; }}
    .map-layout .metric strong {{ font-size: 34px; }}
    .map-layout .top-list div {{ padding: 12px 16px; }}
    .map-layout .chips {{ display: none; }}
    .municipality-slide h2 {{ font-size: clamp(34px, 3.8vw, 58px); max-width: 1160px; }}
    .municipality-grid {{ display:grid; grid-template-columns: repeat(4, 1fr); gap: 8px 10px; margin-top: 20px; }}
    .mun-card {{ min-height: 54px; padding: 9px 12px; border-radius: 14px; background:#fff; border:1px solid var(--line); box-shadow: 0 10px 22px rgba(14,32,62,.06); }}
    .mun-card strong {{ display:block; font-size: 14px; line-height: 1.08; }}
    .mun-card span {{ display:block; margin-top: 5px; color:var(--muted); font-size: 11px; font-weight: 760; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .axis-grid {{ display:grid; grid-template-columns: repeat(3, 1fr); gap: 18px; margin-top: 36px; }}
    .axis {{ min-height: 360px; border-radius: 26px; padding: 28px; color:#fff; display:flex; flex-direction:column; justify-content:space-between; overflow:hidden; position:relative; }}
    .axis::after {{ content:""; position:absolute; width: 220px; height:220px; right:-90px; bottom:-80px; border-radius: 50%; background: rgba(255,255,255,.18); }}
    .axis:nth-child(1) {{ background:linear-gradient(145deg, #1555ff, #00b8ff); }} .axis:nth-child(2) {{ background:linear-gradient(145deg, #00a86b, #d7ff3f); color:#07111f; }} .axis:nth-child(3) {{ background:linear-gradient(145deg, #ff4d5e, #ff8a18); }}
    .timeline {{ display:grid; grid-template-columns: repeat(3, 1fr); gap: 18px; margin-top: 42px; }}
    .phase {{ background:#fff; border:1px solid var(--line); border-radius: 26px; padding: 28px; min-height: 390px; position:relative; overflow:hidden; }}
    .phase::before {{ content: attr(data-days); display:inline-flex; align-items:center; justify-content:center; padding: 8px 12px; border-radius: 999px; background: rgba(21,85,255,.1); color:#1555ff; font-weight: 900; font-size: 15px; margin-bottom: 20px; }}
    .phase h3 {{ margin-top: 8px; }}
    .phase ul {{ margin: 24px 0 0; padding-left: 20px; color: var(--muted); font-size: 19px; line-height: 1.5; }}
    .close {{ display:grid; place-items:center; text-align:center; min-height: inherit; }}
    .close h2 {{ margin-inline:auto; }}
    .next-steps {{ display:grid; grid-template-columns: repeat(3, 1fr); gap: 18px; margin-top: 36px; text-align:left; }}
    .next-step {{ min-height: 250px; border-radius: 26px; padding: 26px; color:#fff; position:relative; overflow:hidden; box-shadow: 0 20px 48px rgba(7,17,31,.15); }}
    .next-step:nth-child(1) {{ background:linear-gradient(145deg, #1555ff, #00b8ff); }}
    .next-step:nth-child(2) {{ background:linear-gradient(145deg, #00a86b, #d7ff3f); color:#07111f; }}
    .next-step:nth-child(3) {{ background:linear-gradient(145deg, #ff4d5e, #ff8a18); }}
    .next-step::after {{ content: attr(data-n); position:absolute; right: 18px; bottom: -14px; font-size: 96px; line-height:1; font-weight:950; opacity:.18; }}
    .next-step p {{ color: inherit; opacity:.82; font-size: 19px; margin-top: 12px; }}
    .cta {{ display:inline-flex; align-items:center; gap:12px; margin-top: 32px; padding: 18px 24px; border-radius:999px; background:#07111f; color:#fff; font-weight: 900; box-shadow: 0 16px 38px rgba(7,17,31,.2); }}
    .footer {{ position:absolute; left: 64px; right: 64px; bottom: 28px; display:flex; justify-content:space-between; color:rgba(7,17,31,.48); font-size: 13px; font-weight: 780; z-index: 3; }}
    .slide .content > * {{ opacity: 1; transform: translateY(0); }}
    .slide.visible .content > * {{ animation: rise .7s ease both; }}
    @keyframes rise {{ from {{ opacity: .72; transform: translateY(18px); }} to {{ opacity: 1; transform: translateY(0); }} }}
    .nav {{ position: fixed; right: 22px; top: 50%; transform: translateY(-50%); display:grid; gap: 8px; z-index: 9; }}
    .nav a {{ width: 10px; height: 10px; border-radius:50%; background: rgba(255,255,255,.36); border:1px solid rgba(255,255,255,.45); }}
    .progress {{ position: fixed; left:0; top:0; height: 5px; width:0; background: linear-gradient(90deg, var(--cyan), var(--lime), var(--orange), var(--coral)); z-index:10; }}
    @media (max-width: 980px) {{
      .slide {{ padding: 14px; }}
      .canvas {{ border-radius: 18px; height: auto; min-height: calc(100vh - 28px); }}
      .content {{ padding: 34px 24px 58px; }}
      .hero-grid, .split, .governance, .map-layout {{ grid-template-columns: 1fr; }}
      .hero-orbit {{ height: 330px; }}
      .metric-strip, .action-grid, .axis-grid, .timeline, .municipality-grid, .next-steps {{ grid-template-columns: 1fr; }}
      .fusion {{ grid-template-columns: 1fr; }}
      .plus {{ width: 82px; height: 82px; font-size: 42px; margin:auto; }}
      .footer {{ left:24px; right:24px; }}
      .nav {{ display:none; }}
    }}
  </style>
</head>
<body>
  <div class="progress" id="progress"></div>
  <nav class="nav" aria-label="Navegação dos slides">{''.join(f'<a href="#s{i}" aria-label="Slide {i}"></a>' for i in range(1, 12))}</nav>
  <main class="deck">
    <section class="slide visible" id="s1"><div class="canvas">{brand_bar}<div class="content hero-grid">
      <div>
        <div class="kicker">NEIFRO Rondônia | Faixa de Fronteira</div>
        <h1>Câmara Temática de <span class="accent">Infraestrutura e Desenvolvimento Econômico</span></h1>
        <p style="margin-top:26px">Uma instância coordenadora para transformar gargalos territoriais em carteira executável de projetos, investimentos e integração Brasil-Bolívia.</p>
        <div class="badge-row"><span>Fronteira</span><span>Infraestrutura</span><span>Desenvolvimento</span><span>Integração</span></div>
      </div>
      <div class="hero-orbit" aria-hidden="true">
        <div class="ring"></div><div class="ring"></div><div class="ring"></div>
        <div class="node a">Governança ativa</div><div class="node b">Carteira de projetos</div><div class="node c">Logística integrada</div><div class="node d">Captação</div>
      </div>
      <div class="footer"><span>Proposta ao NEIFRO</span><span>01 / 11</span></div>
    </div></div></section>

    <section class="slide" id="s2"><div class="canvas">{brand_bar}<div class="content split">
      <div>
        <div class="kicker">Diagnóstico central</div>
        <h2>A fronteira é estratégica, mas ainda opera abaixo do seu potencial.</h2>
        <p style="margin-top:22px">O desafio não é apenas técnico. É de coordenação, priorização e execução continuada entre órgãos, setor produtivo e territórios.</p>
      </div>
      <div class="issue-stack">
        <div class="issue"><i>01</i><div><h3>Falta de governança ativa</h3><p>Agendas dispersas reduzem velocidade decisória e capacidade de acompanhamento.</p></div></div>
        <div class="issue"><i>02</i><div><h3>Gargalos logísticos e digitais</h3><p>Rodovias, pontes, conectividade e corredores de exportação exigem priorização integrada.</p></div></div>
        <div class="issue"><i>03</i><div><h3>Potencial subaproveitado</h3><p>Comércio exterior, produção, turismo e inovação precisam de projetos estruturantes.</p></div></div>
      </div>
      <div class="footer"><span>O problema atual</span><span>02 / 11</span></div>
    </div></div></section>

    <section class="slide" id="s3"><div class="canvas">{brand_bar}<div class="content">
      <div class="kicker">Situação institucional</div>
      <h2>O NEIFRO já tem base formal para avançar com mais capacidade de entrega.</h2>
      <div class="metric-strip">
        <div class="metric"><strong>7</strong><span>Câmaras temáticas previstas</span></div>
        <div class="metric"><strong>1</strong><span>Em funcionamento: Saúde</span></div>
        <div class="metric"><strong>2</strong><span>Temas integráveis em uma agenda</span></div>
        <div class="metric"><strong>1</strong><span>Nova instância executiva proposta</span></div>
      </div>
      <p style="margin-top:34px">A fusão de infraestrutura e desenvolvimento econômico reduz fragmentação e cria foco em resultados mensuráveis para a faixa de fronteira.</p>
      <div class="footer"><span>Câmaras temáticas do NEIFRO</span><span>03 / 11</span></div>
    </div></div></section>

    <section class="slide" id="s4"><div class="canvas">{brand_bar}<div class="content">
      <div class="kicker">A proposta</div>
      <h2>Unificar duas agendas para gerar capacidade real de execução.</h2>
      <div class="fusion">
        <div class="pillar one"><h3>Câmara de Infraestrutura</h3><p style="color:rgba(255,255,255,.82)">Logística, conectividade, vias, pontes e suporte físico à integração.</p></div>
        <div class="plus">+</div>
        <div class="pillar two"><h3>Câmara de Desenvolvimento Econômico</h3><p style="color:rgba(7,17,31,.72)">Projetos produtivos, investimentos, comércio, turismo e inovação territorial.</p></div>
      </div>
      <p style="margin-top:32px"><strong>Missão:</strong> articular, priorizar e transformar infraestrutura e desenvolvimento econômico em agenda estratégica para Rondônia.</p>
      <div class="footer"><span>Fusão das câmaras temáticas</span><span>04 / 11</span></div>
    </div></div></section>

    <section class="slide" id="s5"><div class="canvas">{brand_bar}<div class="content">
      <div class="kicker">Mandato operacional</div>
      <h2>O que a Câmara fará na prática.</h2>
      <div class="action-grid">
        <div class="action" data-n="01"><strong>Identificar gargalos</strong><p>Mapear e diagnosticar problemas de infraestrutura e logística na região.</p></div>
        <div class="action" data-n="02"><strong>Propor diretrizes</strong><p>Estabelecer normas e protocolos para desenvolvimento sustentável.</p></div>
        <div class="action" data-n="03"><strong>Articular atores</strong><p>Coordenar governos, empresas, universidades e sociedade civil.</p></div>
        <div class="action" data-n="04"><strong>Estruturar projetos</strong><p>Desenvolver projetos estruturantes com escopo, prioridade e governança.</p></div>
        <div class="action" data-n="05"><strong>Captar recursos</strong><p>Buscar financiamentos, convênios e oportunidades de investimento.</p></div>
        <div class="action" data-n="06"><strong>Monitorar resultados</strong><p>Acompanhar indicadores, marcos de execução e entregas territoriais.</p></div>
      </div>
      <div class="footer"><span>Agenda de atuação</span><span>05 / 11</span></div>
    </div></div></section>

    <section class="slide" id="s6"><div class="canvas">{brand_bar}<div class="content">
      <div class="kicker">Governança proposta</div>
      <h2>Coordenação central, execução em rede.</h2>
      <div class="governance">
        <div class="hub">
          <div class="hub-center">Casa Civil<br/>SEPOG<br/>NEIFRO</div>
          <div class="hub-tag t1">Órgãos estaduais</div><div class="hub-tag t2">Setor produtivo</div><div class="hub-tag t3">Universidades</div><div class="hub-tag t4">Sociedade civil e organismos internacionais</div>
        </div>
        <div>
          <h3>Órgãos estaduais participantes</h3>
          <p style="margin-top:12px">A Casa Civil e a SEPOG coordenam a agenda junto ao NEIFRO, integrando capacidade técnica, regulatória, fiscal, produtiva, turística e operacional.</p>
          <div class="orgs"><span>Casa Civil</span><span>SEPOG</span><span>DER</span><span>SEDI</span><span>IDARON</span><span>SEFIN</span><span>SEAGRI</span><span>SETUR</span><span>SEOPS</span></div>
        </div>
      </div>
      <div class="footer"><span>Modelo de coordenação</span><span>06 / 11</span></div>
    </div></div></section>

    <section class="slide" id="s7"><div class="canvas">{brand_bar}<div class="content map-layout">
      <div class="map-card">
        <svg class="map" viewBox="0 0 860 690" role="img" aria-label="Mapa de Rondônia com municípios da faixa de fronteira destacados">
          <defs>
            <linearGradient id="frontierGrad" x1="0" x2="1" y1="0" y2="1"><stop offset="0%" stop-color="#00b8ff"/><stop offset="48%" stop-color="#00c46a"/><stop offset="100%" stop-color="#ff8a18"/></linearGradient>
            <filter id="glow"><feGaussianBlur stdDeviation="4" result="blur"/><feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
          </defs>
          <rect x="0" y="0" width="860" height="690" rx="26" fill="url(#bg)"/>
          <g filter="url(#glow)">{''.join(paths)}</g>
          {''.join(labels)}
        </svg>
        <div class="legend"><span><i style="background:linear-gradient(135deg,#00b8ff,#00c46a,#ff8a18)"></i>Faixa de fronteira</span><span><i style="background:#d7ff3f"></i>Toca limite internacional</span><span><i style="background:rgba(255,255,255,.2)"></i>Demais municípios</span></div>
      </div>
      <div class="side-panel">
        <div><div class="kicker">Território-alvo</div><h2>28 municípios compõem a agenda de fronteira.</h2></div>
        <div class="map-inspector" id="mapInspector"><strong>Guajará-Mirim</strong><span>24.089 km² na faixa · limite internacional: SIM · sede: sim</span></div>
        <div class="metric-strip" style="grid-template-columns: repeat(2, 1fr); margin-top:0">
          <div class="metric"><strong>{len(df)}</strong><span>Municípios na faixa</span></div>
          <div class="metric"><strong>{touch_count}</strong><span>Tocam limite internacional</span></div>
          <div class="metric"><strong>{sede_count}</strong><span>Sedes dentro da faixa</span></div>
          <div class="metric"><strong>{gem_count}</strong><span>Cidade gêmea indicada</span></div>
        </div>
        <div class="top-list">{top_rows}</div>
        <div class="chips">{chips}</div>
      </div>
      <div class="footer"><span>Fonte: planilha anexa e malha municipal digital 2024 / IBGE</span><span>07 / 11</span></div>
    </div></div></section>

    <section class="slide" id="s8"><div class="canvas">{brand_bar}<div class="content municipality-slide">
      <div class="kicker">Municípios da faixa de fronteira</div>
      <h2>Lista completa dos municípios integrados à agenda territorial.</h2>
      <div class="municipality-grid">{municipality_cards}</div>
      <div class="footer"><span>Fonte: Mun_Faixa_de_Fronteira_Cidades_Gemeas_2024.xlsx</span><span>08 / 11</span></div>
    </div></div></section>

    <section class="slide" id="s9"><div class="canvas">{brand_bar}<div class="content">
      <div class="kicker">Territórios e eixos prioritários</div>
      <h2>Três frentes estruturam a carteira inicial.</h2>
      <div class="axis-grid">
        <div class="axis"><div><h3>Rodovias e Pontes</h3><p style="color:rgba(255,255,255,.82); margin-top:12px">BR-425/RO, Nova Mamoré, Ponte Binacional Brasil-Bolívia e manutenção de vias.</p></div><strong>01</strong></div>
        <div class="axis"><div><h3>Logística de Exportação</h3><p style="color:rgba(7,17,31,.72); margin-top:12px">Corredores de exportação, integração com a Bolívia e fluidez operacional.</p></div><strong>02</strong></div>
        <div class="axis"><div><h3>Conectividade Digital</h3><p style="color:rgba(255,255,255,.82); margin-top:12px">Infraestrutura de internet, comunicação regional e serviços digitais.</p></div><strong>03</strong></div>
      </div>
      <div class="footer"><span>Carteira territorial</span><span>09 / 11</span></div>
    </div></div></section>

    <section class="slide" id="s10"><div class="canvas">{brand_bar}<div class="content">
      <div class="kicker">Plano de ação</div>
      <h2>Da aprovação à execução em 365 dias.</h2>
      <div class="timeline">
        <div class="phase" data-days="0-30"><h3>Fase 1: Instalação</h3><ul><li>Aprovar no NEIFRO</li><li>Atualizar Regimento Interno</li><li>Nomear membros</li><li>Realizar reunião inaugural</li></ul></div>
        <div class="phase" data-days="30-90"><h3>Fase 2: Estruturação</h3><ul><li>Plano de Trabalho</li><li>Subgrupos temáticos</li><li>Diagnóstico Territorial</li><li>Plano Estratégico</li></ul></div>
        <div class="phase" data-days="90-365"><h3>Fase 3: Execução</h3><ul><li>Carteira de Projetos</li><li>Captação de recursos</li><li>Monitoramento de projetos</li><li>Relatórios de resultados</li></ul></div>
      </div>
      <div class="footer"><span>Implementação da nova Câmara Temática</span><span>10 / 11</span></div>
    </div></div></section>

    <section class="slide" id="s11"><div class="canvas">{brand_bar}<div class="content close">
      <div>
        <div class="kicker">Próximos passos</div>
        <h2>Organizar a adesão institucional e preparar a base técnica do plano de ação.</h2>
        <div class="next-steps">
          <div class="next-step" data-n="01"><h3>Adesão dos stakeholders</h3><p>Mobilizar órgãos públicos, setor produtivo, universidades, sociedade civil e parceiros estratégicos.</p></div>
          <div class="next-step" data-n="02"><h3>Portaria de nomeação</h3><p>Publicar portaria nomeando instituições, servidores e colaboradores indicados para a Câmara.</p></div>
          <div class="next-step" data-n="03"><h3>Consultoria prévia</h3><p>Definir cronograma da consultoria e do levantamento de informações para subsidiar o plano de ação.</p></div>
        </div>
      </div>
      <div class="footer"><span>Encaminhamento</span><span>11 / 11</span></div>
    </div></div></section>
  </main>
  <script>
    const slides = [...document.querySelectorAll('.slide')];
    const io = new IntersectionObserver(entries => entries.forEach(e => e.target.classList.toggle('visible', e.isIntersecting)), {{ threshold: .45 }});
    slides.forEach(s => io.observe(s));
    const inspector = document.getElementById('mapInspector');
    const selectedMunicipalities = [...document.querySelectorAll('svg.map path.selected')];
    const focusMunicipality = path => {{
      if (!path || !inspector) return;
      selectedMunicipalities.forEach(p => p.classList.toggle('is-active', p === path));
      inspector.innerHTML = `<strong>${{path.dataset.name}}</strong><span>${{path.dataset.area}} km² na faixa · limite internacional: ${{path.dataset.touch}} · sede: ${{path.dataset.sede}}</span>`;
    }};
    selectedMunicipalities.forEach(path => {{
      path.setAttribute('tabindex', '0');
      path.setAttribute('role', 'button');
      path.setAttribute('aria-label', path.dataset.name);
      path.addEventListener('mouseenter', () => focusMunicipality(path));
      path.addEventListener('focus', () => focusMunicipality(path));
      path.addEventListener('click', () => focusMunicipality(path));
    }});
    focusMunicipality(selectedMunicipalities.find(p => p.dataset.name === 'Guajará-Mirim') || selectedMunicipalities[0]);
    const progress = document.getElementById('progress');
    addEventListener('scroll', () => {{
      const max = document.documentElement.scrollHeight - innerHeight;
      progress.style.width = `${{Math.max(0, scrollY / max * 100)}}%`;
    }}, {{ passive: true }});
    addEventListener('keydown', e => {{
      const current = Math.round(scrollY / innerHeight);
      if (e.key === 'ArrowDown' || e.key === 'PageDown') slides[Math.min(slides.length - 1, current + 1)]?.scrollIntoView({{ behavior: 'smooth' }});
      if (e.key === 'ArrowUp' || e.key === 'PageUp') slides[Math.max(0, current - 1)]?.scrollIntoView({{ behavior: 'smooth' }});
    }});
  </script>
</body>
</html>"""

    OUT.write_text(html_doc, encoding="utf-8")
    print(OUT)
    print(f"municipios={len(df)} area_int={fmt_area(total_area)} km2")


if __name__ == "__main__":
    main()
