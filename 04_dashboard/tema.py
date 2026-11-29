"""
Tema visual compartido por las tres pestanas: colores, tipografia, estilo de los graficos y piezas de HTML.

Reglas de diseno del tablero:
  - Fondo blanco. Un solo acento por grafico; todo lo demas en gris.
  - Ambar = cuantos (accidentes, victimas).   Azul = que tan graves (muertos por cada 1.000 victimas).
  - Sin leyendas: etiquetas directas. Sin ejes dobles: cuando hay dos medidas, dos paneles alineados.

Si cambian un color, cambienlo SOLO aqui.
"""
import glob, io, os, re
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.colors import LinearSegmentedColormap

AQUI = os.path.dirname(os.path.abspath(__file__))

# ---------------- paleta ----------------
BLANCO = "#FFFFFF"       # fondo de la pagina
TINTA = "#14212B"        # texto principal
TINTA_2 = "#4B5B67"      # texto secundario
NEUTRO = "#9AA8B2"       # marcas de contexto (lo que NO es el mensaje)
NEUTRO_OSC = "#6E7E8A"   # contexto con un poco mas de peso
REGLA = "#D3DBE0"        # lineas guia, rejillas y bordes
AMBAR = "#B87300"        # cuantos (el acento principal)
SENAL = "#F2B705"        # amarillo de senal: extremo claro del mapa de calor
AZUL = "#3350A8"         # que tan graves

# mapa de calor: un solo tono (amarillo -> ambar -> marron), de claro a oscuro
CALOR = LinearSegmentedColormap.from_list("calor", ["#FCF5E1", "#F6D77C", SENAL, "#D9930A", AMBAR, "#6B4200"])

# ---------------- tipografia de los graficos ----------------
for _f in glob.glob(os.path.join(AQUI, "fuentes", "*.otf")):
    fm.fontManager.addfont(_f)
FUENTE = "TeX Gyre Heros Cn"
plt.rcParams.update({
    "font.family": [FUENTE, "DejaVu Sans"], "font.size": 10.5, "text.color": TINTA,
    "axes.labelcolor": TINTA_2, "xtick.color": TINTA_2, "ytick.color": TINTA_2,
    "axes.edgecolor": REGLA, "axes.linewidth": 1.0, "axes.unicode_minus": True,
    "xtick.labelsize": 10.5, "ytick.labelsize": 10.5, "figure.dpi": 100, "savefig.dpi": 190,
    "axes.spines.top": False, "axes.spines.right": False,
})
DPI = 190
ESCALA = 0.72     # tamano de las figuras en pulgadas: mas pequeno = texto relativamente mas grande en pantalla


def fs(ancho, alto):
    return (ancho * ESCALA, alto * ESCALA)


def png(fig):
    """Convierte una figura en bytes PNG (transparente: se ve el fondo blanco de la pagina)."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=DPI, transparent=True, facecolor="none", edgecolor="none")
    plt.close(fig)
    return buf.getvalue()


def limpiar(ax, rejilla="y"):
    """Ejes discretos: sin marco salvo la base, rejilla muy tenue solo en un sentido."""
    for lado in ("top", "right", "left"):
        ax.spines[lado].set_visible(False)
    ax.spines["bottom"].set_color(NEUTRO)
    ax.tick_params(length=0, pad=5)
    ax.set_facecolor("none")
    if rejilla:
        ax.grid(axis=rejilla, color=REGLA, lw=0.7, alpha=0.9)
        ax.set_axisbelow(True)


def color_texto_sobre(rgba):
    """Texto claro sobre fondos oscuros y texto oscuro sobre fondos claros."""
    r, g, b = rgba[:3]
    return BLANCO if 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.40 else TINTA


# ---------------- piezas de HTML (una sola linea: Streamlit rompe el HTML con lineas en blanco) ----------------
def _h(s):
    """Colapsa espacios y saltos de linea (pero NO los espacios duros, que evitan cortar "7 a. m." en dos renglones)."""
    return re.sub(r"[ \t\r\n]+", " ", s).strip()


def encabezado(titulo, subtitulo):
    return _h(f'<div class="cabecera"><div class="titulopagina" role="heading" aria-level="1">{titulo}</div>'
              f'<div class="subtitulopagina">{subtitulo}</div></div><div class="lineacentral"></div>')


def kpis(items):
    """items = [(valor, rotulo, nota), ...] -> franja de cifras separadas por lineas discontinuas (como un carril)."""
    celdas = "".join(
        f'<div class="kpi"><div class="valor">{v}</div><div class="rotulo">{r}</div>'
        + (f'<div class="nota">{n}</div>' if n else "") + "</div>" for v, r, n in items)
    return _h(f'<div class="kpis">{celdas}</div>')


def grafico(titulo, subtitulo=None):
    """Encima de cada grafico: el titulo es la CONCLUSION; el subtitulo dice que se mide."""
    t = f'<div class="gtitulo" role="heading" aria-level="3">{titulo}</div>'
    if subtitulo:
        t += f'<div class="gsub">{subtitulo}</div>'
    return _h(t)


def fuente(texto):
    return _h(f'<div class="fuente">{texto}</div>')


CSS = _h(f"""
@import url('https://fonts.googleapis.com/css2?family=Overpass:wght@400;600;700;800&display=swap');
html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{ background: {BLANCO}; }}
.stApp, .stApp p, .stApp li, .stApp label, .stApp span, .stApp button, .stApp input, .stApp div[data-baseweb] {{
  font-family: 'Overpass', 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; }}
.stApp .material-icons, .stApp [data-testid="stIconMaterial"], .stApp [class*="material"] {{ font-family: 'Material Symbols Rounded', 'Material Icons' !important; }}
header[data-testid="stHeader"] {{ background: transparent; }}
#MainMenu, footer {{ visibility: hidden; }}
.block-container {{ max-width: 1280px; padding-top: 1.6rem; padding-bottom: 2.5rem; }}
[data-testid="stSidebar"] {{ background: {BLANCO}; border-right: 1px solid {REGLA}; }}
[data-testid="stSidebar"] .block-container {{ padding-top: 2rem; }}
.stApp .titulopagina {{ font-family: 'Overpass', sans-serif; font-weight: 800; font-size: 2.1rem; letter-spacing: -0.015em; color: {TINTA}; margin: 0; padding: 0; line-height: 1.1; }}
.stApp .subtitulopagina {{ color: {TINTA_2}; font-size: 1rem; margin: .35rem 0 0 0; }}
.stApp .lineacentral {{ height: 0; border-top: 3px dashed {AMBAR}; margin: .9rem 0 .2rem 0; opacity: .9; }}
.stApp .kpis {{ display: flex; flex-wrap: wrap; margin: .8rem 0 1rem 0; }}
.stApp .kpi {{ flex: 1 1 180px; padding: .15rem 1.5rem; border-left: 2px dashed {NEUTRO}; }}
.stApp .kpi:first-child {{ border-left: none; padding-left: 0; }}
.stApp .kpi .valor {{ font-weight: 800; font-size: 2rem; line-height: 1.05; color: {TINTA}; }}
.stApp .kpi .rotulo {{ font-weight: 600; font-size: .98rem; color: {TINTA}; margin-top: .15rem; }}
.stApp .kpi .nota {{ font-size: .85rem; color: {TINTA_2}; margin-top: .1rem; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 2.2rem; border-bottom: 1px solid {REGLA}; }}
.stTabs [data-baseweb="tab"] {{ height: 3rem; padding: 0; background: transparent; }}
.stTabs [data-baseweb="tab"] p {{ font-weight: 700; font-size: 1.15rem; color: {TINTA_2}; }}
.stTabs [aria-selected="true"] p {{ color: {TINTA}; }}
.stTabs [data-baseweb="tab-highlight"] {{ background-color: {AMBAR}; height: 4px; }}
.stApp .gtitulo {{ font-family: 'Overpass', sans-serif; font-weight: 800; font-size: 1.28rem; line-height: 1.22; letter-spacing: -0.005em; color: {TINTA}; margin: .9rem 0 .2rem 0; padding: 0; min-height: 3.1rem; }}
.stApp .gsub {{ font-size: .92rem; color: {TINTA_2}; margin-bottom: .45rem; }}
.stApp .fuente {{ font-size: .82rem; line-height: 1.45; color: {TINTA_2}; margin-top: 1.4rem; padding-top: .8rem; border-top: 1px solid {REGLA}; max-width: 62rem; }}
[data-testid="stImage"] img {{ border-radius: 4px; }}
[data-baseweb="tag"] {{ background-color: {TINTA} !important; }}
[data-baseweb="tag"] span {{ color: {BLANCO} !important; }}
.stRadio label p {{ font-size: .98rem; }}
""")
