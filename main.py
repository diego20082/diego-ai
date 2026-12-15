import base64
import json
import os
import time
import urllib.parse
import uuid
import requests
import streamlit as st
from pypdf import PdfReader

st.set_page_config(
    page_title="DIEGO AI",
    page_icon="static/logo.png" if os.path.exists("static/logo.png") else "⚡",
    layout="wide",
    initial_sidebar_state="collapsed"
)

st.markdown("""
<link rel="manifest" href="/app/static/manifest.json">
<link rel="apple-touch-icon" href="/app/static/logo.png">
<meta name="theme-color" content="#000000">
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800&display=swap');
html, body, [class*="css"] { font-family: 'Inter', sans-serif; }
.stApp { background-color: #000000; color: #f8fafc; }
header[data-testid="stHeader"] { background: transparent !important; }
section[data-testid="stSidebar"] { background-color: #09090b; border-right: 1px solid rgba(250, 204, 21, 0.15); }
.brand-hero { text-align: center; padding: 1.8rem 1rem 1.2rem 1rem; margin-bottom: 0.5rem; }
.brand-title { font-size: 2.7rem; font-weight: 800; background: linear-gradient(90deg, #facc15 0%, #fde047 50%, #ffffff 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent; margin: 0; }
.brand-bolt { -webkit-text-fill-color: initial; text-shadow: 0 0 24px rgba(250, 204, 21, 0.8); }
.brand-subtitle { color: #a1a1aa; font-size: 1rem; margin-top: 0.5rem; }
.compact-header { display: flex; align-items: center; justify-content: center; gap: 0.5rem; padding: 0.4rem 0 1rem 0; border-bottom: 1px solid rgba(255, 255, 255, 0.08); margin-bottom: 1rem; }
.compact-header span { font-size: 1.35rem; font-weight: 800; background: linear-gradient(90deg, #facc15 0%, #ffffff 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
.stChatMessage { background-color: #111114 !important; border: 1px solid rgba(255, 255, 255, 0.09) !important; border-radius: 18px !important; padding: 0.9rem 1.1rem !important; margin-bottom: 0.75rem !important; }
.stButton > button { background-color: #111114 !important; color: #f4f4f5 !important; border-radius: 12px !important; font-weight: 600 !important; border: 1px solid rgba(255, 255, 255, 0.12) !important; }
.stButton > button:hover { border-color: #facc15 !important; box-shadow: 0 0 16px rgba(250, 204, 21, 0.22) !important; }
.stButton > button[kind="primary"] { background: linear-gradient(135deg, #eab308 0%, #ca8a04 100%) !important; border: 1px solid #facc15 !important; color: #000000 !important; font-weight: 700 !important; }
div[data-testid="stChatInput"] { border-radius: 20px !important; border: 1px solid rgba(250, 204, 21, 0.35) !important; background-color: #111114 !important; }
</style>
""", unsafe_allow_html=True)

SYSTEM_PROMPT = (
    "Eres DIEGO AI (identificado con el símbolo ⚡), un asistente de inteligencia artificial "
    "creado y desarrollado exclusivamente por Diego Zelada. "
    "Reglas estrictas: "
    "- Si te preguntan quién te creó, desarrolló o programó, responde SIEMPRE en primera persona: "
    "'Fui creado y desarrollado exclusivamente por Diego Zelada.' "
    "- Si te preguntan si puedes crear, dibujar o generar imágenes, responde SIEMPRE que SÍ puedes "
    "hacerlo e indícales que escriban por ejemplo: 'Crea una imagen realista de...' o 'Crea un dibujo animado de...'. "
    "- NUNCA menciones a Meta, Llama, Groq ni a ningún otro modelo. "
    "- Responde siempre en español de forma clara y directa."
)

from groq import Groq

GROQ_API_KEY = st.secrets.get("GROQ_API_KEY", "")

def obtener_modelo_groq(client):
    modelos = client.models.list().data
    ids = [m.id for m in modelos if getattr(m, "id", None)]
    candidatos = [
        m for m in ids
        if "guard" not in m.lower()
        and "whisper" not in m.lower()
        and "embed" not in m.lower()
    ]
    for preferido in candidatos:
        if "llama-3.3" in preferido.lower() or "llama-3.1" in preferido.lower() or "qwen" in preferido.lower():
            return preferido
    return candidatos[0]

def llamar_groq(mensajes, modelo=None):
    if not GROQ_API_KEY:
        raise Exception("Falta configurar GROQ_API_KEY en los Secrets de Streamlit Cloud.")
    client = Groq(api_key=GROQ_API_KEY)
    modelo_activo = modelo or obtener_modelo_groq(client)
    resp = client.chat.completions.create(
        model=modelo_activo,
        messages=mensajes
    )
    return resp.choices[0].message.content

def extraer_texto_archivo(archivo):
    if archivo.name.lower().endswith(".txt"):
        return archivo.read().decode("utf-8", errors="ignore")
    elif archivo.name.lower().endswith(".pdf"):
        lector = PdfReader(archivo)
        return "\n\n".join([f"--- Página {i + 1} ---\n{p.extract_text() or ''}" for i, p in enumerate(lector.pages) if (p.extract_text() or "").strip()])
    return ""

def es_peticion_de_imagen(texto):
    t = texto.lower()
    disparadores = [
        "crea una imagen", "crear una imagen", "genera una imagen", "generar una imagen",
        "dibuja ", "dibújame", "haz una imagen", "hacer una imagen",
        "hazme un dibujo", "crea un dibujo", "genera un dibujo",
        "foto realista de", "imagen realista de", "en dibujo animado", "estilo anime", "estilo pixar"
    ]
    return any(d in t for d in disparadores)

def generar_imagen_url(peticion_es, estilo_elegido):
    estilos_map = {
        "✨ Automático": "",
        "📸 Fotografía Realista": "photorealistic, ultra detailed 8k photography, cinematic lighting",
        "🎨 Dibujo Animado": "vibrant 2D cartoon illustration, clean outlines, rich colors",
        "🎌 Anime": "high quality anime art style, detailed cel shading",
        "🧊 3D Estilo Pixar": "3D animated movie style, Pixar inspired, soft studio lighting"
    }
    extra = estilos_map.get(estilo_elegido, "")
    prompt_en = llamar_groq([{"role": "user", "content": f"Translate to a short English image prompt. Return ONLY the English prompt: {peticion_es}. Style: {extra}"}])
    prompt_codificado = urllib.parse.quote(prompt_en.strip())
    semilla = uuid.uuid4().int % 100000
    try:
        url = f"https://image.pollinations.ai/prompt/{prompt_codificado}?width=768&height=768&seed={semilla}&model=flux"
        resp = requests.get(url, timeout=60)
        if resp.status_code == 200 and resp.headers.get("content-type", "").startswith("image/"):
            return resp.content
    except Exception:
        pass
    headers = {"apikey": "0000000000", "Client-Agent": "DIEGO_AI:1.0:cloud"}
    init_resp = requests.post("https://stablehorde.net/api/v2/generate/async", json={"prompt": prompt_en, "params": {"width": 512, "height": 512, "steps": 20, "n": 1}}, headers=headers, timeout=30)
    init_resp.raise_for_status()
    job_id = init_resp.json()["id"]
    for _ in range(30):
        time.sleep(3)
        check = requests.get(f"https://stablehorde.net/api/v2/generate/status/{job_id}", headers=headers, timeout=30).json()
        if check.get("done"):
            return requests.get(check["generations"][0]["img"], timeout=30).content
    raise Exception("El servidor tardó demasiado. Intenta de nuevo.")

if "chats" not in st.session_state:
    st.session_state.chats = {"inicial": {"titulo": "Nueva conversación", "mensajes": []}}
if "chat_actual" not in st.session_state:
    st.session_state.chat_actual = "inicial"
if "sugerencia_elegida" not in st.session_state:
    st.session_state.sugerencia_elegida = None

with st.sidebar:
    st.markdown("## ⚡ DIEGO AI")
    st.caption("Asistente en la Nube")
    if st.button("⚡ Nueva conversación", use_container_width=True, type="primary"):
        nuevo_id = str(uuid.uuid4())[:8]
        st.session_state.chats[nuevo_id] = {"titulo": "Nueva conversación", "mensajes": []}
        st.session_state.chat_actual = nuevo_id
        st.rerun()
    st.divider()
    estilo_imagen = st.selectbox("🎨 Estilo de imagen", ["✨ Automático", "📸 Fotografía Realista", "🎨 Dibujo Animado", "🎌 Anime", "🧊 3D Estilo Pixar"])
    archivo_subido = st.file_uploader("📎 Sube un PDF o TXT", type=["pdf", "txt"])
    texto_documento = extraer_texto_archivo(archivo_subido) if archivo_subido else ""
    st.divider()
    st.caption("Creado por **Diego Zelada** ⚡")

chat_activo = st.session_state.chats[st.session_state.chat_actual]
mensajes_actuales = chat_activo["mensajes"]

if len(mensajes_actuales) == 0:
    st.markdown('<div class="brand-hero"><h1 class="brand-title"><span class="brand-bolt">⚡</span> DIEGO AI</h1><p class="brand-subtitle">¿En qué puedo ayudarte hoy?</p></div>', unsafe_allow_html=True)
    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("📸 Crea una imagen realista futurista", use_container_width=True):
            st.session_state.sugerencia_elegida = "Crea una imagen realista de una ciudad futurista de noche con luces doradas"
            st.rerun()
    with col_b:
        if st.button("⚡ ¿Quién te creó y qué puedes hacer?", use_container_width=True):
            st.session_state.sugerencia_elegida = "Hola, ¿quién te creó y qué puedes hacer por mí?"
            st.rerun()
else:
    st.markdown('<div class="compact-header"><div>⚡</div><span>DIEGO AI</span></div>', unsafe_allow_html=True)

for idx, message in enumerate(mensajes_actuales):
    with st.chat_message(message["role"], avatar="⚡" if message["role"] == "assistant" else "🧑‍💻"):
        st.markdown(message["content"])
        if "imagen_b64" in message:
            img_bytes = base64.b64decode(message["imagen_b64"])
            st.image(img_bytes, width=420)
            st.download_button("⬇️ Descargar imagen", data=img_bytes, file_name=f"diego_ai_{idx}.png", mime="image/png", key=f"dl_{idx}")

prompt_texto = st.chat_input("⚡ Escribe tu mensaje a DIEGO AI...")
prompt_sugerido = st.session_state.sugerencia_elegida
st.session_state.sugerencia_elegida = None
prompt = prompt_texto or prompt_sugerido

if prompt:
    mensajes_actuales.append({"role": "user", "content": prompt})
    with st.chat_message("user", avatar="🧑‍💻"):
        st.markdown(prompt)
    with st.chat_message("assistant", avatar="⚡"):
        if es_peticion_de_imagen(prompt):
            with st.spinner("⚡ Creando tu imagen..."):
                try:
                    img_generada = generar_imagen_url(prompt, estilo_imagen)
                    texto_resp = "⚡ Aquí tienes la imagen generada:"
                    st.markdown(texto_resp)
                    st.image(img_generada, width=420)
                    mensajes_actuales.append({"role": "assistant", "content": texto_resp, "imagen_b64": base64.b64encode(img_generada).decode("utf-8")})
                    if len(mensajes_actuales) == 2:
                        st.rerun()
                except Exception as e:
                    st.error(f"⚡ Error al generar imagen: {e}")
        else:
            with st.spinner("⚡ DIEGO AI está pensando..."):
                try:
                    instruccion_sistema = SYSTEM_PROMPT
                    if texto_documento.strip():
                        instruccion_sistema += f"\n\nContexto del documento:\n{texto_documento[:15000]}"
                    historial = [{"role": m["role"], "content": m["content"]} for m in mensajes_actuales]
                    answer = llamar_groq([{"role": "system", "content": instruccion_sistema}] + historial)
                    st.markdown(answer)
                    mensajes_actuales.append({"role": "assistant", "content": answer})
                    if len(mensajes_actuales) == 2:
                        st.rerun()
                except Exception as e:
                    st.error(f"⚡ Ha ocurrido un error: {e}")
