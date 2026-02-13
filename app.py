import streamlit as st
import os
from openai import OpenAI
from dotenv import load_dotenv

# --- 0. INISIALISASI & KEAMANAN ---
# Load environment variables dari file .env
load_dotenv()

# Ambil API Key dari environment (Server-side only)
API_KEY = os.getenv("OPENAI_API_KEY")
SUMOPOD_BASE_URL = "https://ai.sumopod.com/v1"

# Setup Halaman
st.set_page_config(page_title="SumoPod Code Agent", layout="wide", page_icon="🔒")

# Cek Keamanan: Jika API Key tidak ada di .env, hentikan aplikasi
if not API_KEY:
    st.error("⛔ **ERROR FATAL: API Key tidak ditemukan!**")
    st.warning("Buat file bernama `.env` di folder ini dan isi dengan: `OPENAI_API_KEY=sk-xxxx...`")
    st.stop() # Matikan aplikasi agar tidak bisa dijalankan tanpa key

# --- 1. DATABASE MODEL (Sesuai Screenshot Anda) ---
MODELS_DB = {
    # --- GRATIS (BytePlus / Azure) ---
    "azure_ai/kimi-k2.5": {
        "provider": "azure_ai",
        "input_price": 0.00,
        "output_price": 0.00,
        "context": "262,144",
        "desc": "Free Tier - High Context"
    },
    "deepseek-v3-2-251201": {
        "provider": "byteplus",
        "input_price": 0.00,
        "output_price": 0.00,
        "context": "128,000",
        "desc": "Free Tier - DeepSeek V3"
    },
    "glm-4-7-251222": {
        "provider": "byteplus",
        "input_price": 0.00,
        "output_price": 0.00,
        "context": "256,000",
        "desc": "Free Tier - GLM 4"
    },
    "glm-5": {
        "provider": "byteplus",
        "input_price": 0.00,
        "output_price": 0.00,
        "context": "256,000",
        "desc": "Free Tier - GLM 5"
    },
    "kimi-k2-250905": {
        "provider": "byteplus",
        "input_price": 0.00,
        "output_price": 0.00,
        "context": "256,000",
        "desc": "Free Tier - Kimi K2"
    },

    # --- BERBAYAR (Google Gemini) ---
    "gemini/gemini-2.0-flash": {
        "provider": "google",
        "input_price": 0.10,
        "output_price": 0.40,
        "context": "1,048,576",
        "desc": "Standard Flash"
    },
    "gemini/gemini-2.0-flash-lite": {
        "provider": "google",
        "input_price": 0.07,
        "output_price": 0.30,
        "context": "1,048,576",
        "desc": "Lite Version"
    },
    "gemini/gemini-2.5-flash": {
        "provider": "google",
        "input_price": 0.30,
        "output_price": 2.50,
        "context": "1,048,576",
        "desc": "Newer Flash Version"
    },
    "gemini/gemini-2.5-flash-lite": {
        "provider": "google",
        "input_price": 0.10,
        "output_price": 0.40,
        "context": "1,048,576",
        "desc": "Newer Lite Version"
    },
    "gemini/gemini-2.5-pro": {
        "provider": "google",
        "input_price": 1.25,
        "output_price": 10.00,
        "context": "1,048,576",
        "desc": "Pro Version (Reasoning)"
    },

    # --- BERBAYAR MAHAL (Anthropic) ---
    "claude-sonnet-4": {
        "provider": "anthropic",
        "input_price": 3.00,
        "output_price": 15.00,
        "context": "200,000",
        "desc": "Claude Sonnet 4"
    },
    "claude-sonnet-4-5": {
        "provider": "anthropic",
        "input_price": 3.00,
        "output_price": 15.00,
        "context": "200,000",
        "desc": "Claude Sonnet 4.5"
    }
}

# --- 2. FUNGSI SCANNING CODE ---
def scan_directory(directory, allowed_exts):
    code_context = ""
    file_list = []
    ignore_dirs = {'.git', 'node_modules', 'venv', '__pycache__', '.idea', '.vscode', 'dist', 'build'}
    
    progress_bar = st.progress(0, text="Scanning codebase...")
    all_files = []
    
    for root, dirs, files in os.walk(directory):
        dirs[:] = [d for d in dirs if d not in ignore_dirs]
        for file in files:
            if any(file.endswith(ext) for ext in allowed_exts):
                all_files.append(os.path.join(root, file))
    
    total = len(all_files)
    if total == 0:
        progress_bar.empty()
        return "", []

    for i, file_path in enumerate(all_files):
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
                rel_path = os.path.relpath(file_path, directory)
                code_context += f"\n\n--- FILE: {rel_path} ---\n{content}\n"
                file_list.append(rel_path)
        except Exception:
            pass
        progress_bar.progress((i + 1) / total)
    
    progress_bar.empty()
    return code_context, file_list

# --- 3. UI SIDEBAR (TANPA INPUT API KEY) ---
with st.sidebar:
    st.title("🎛️ SumoPod Config")
    
    # Indikator Status API Key (Hanya Read-Only)
    st.success("🔒 API Key Terdeteksi Aman (.env)")
    
    st.divider()
    
    # Dropdown Model
    st.subheader("🤖 Pilih Model")
    model_options = list(MODELS_DB.keys())
    # Default ke Deepseek (Gratis) jika ada, atau item pertama
    default_idx = 1 if len(model_options) > 1 else 0
    selected_id = st.selectbox("Model Tersedia", model_options, index=default_idx) 
    
    model = MODELS_DB[selected_id]
    
    # Info Model
    st.markdown(f"**Provider:** `{model['provider'].upper()}`")
    st.markdown(f"**Context:** `{model['context']}`")
    
    col1, col2 = st.columns(2)
    col1.metric("Input ($/1M)", f"${model['input_price']}")
    col2.metric("Output ($/1M)", f"${model['output_price']}")
    
    if model['input_price'] == 0:
        st.success("✅ Model GRATIS")
    
    st.divider()
    
    # Scanner Folder
    st.subheader("📂 Codebase Target")
    scan_path = st.text_input("Path Folder Project", value="./")
    extensions = st.multiselect("File Extensions", ['.py', '.js', '.ts', '.html', '.css', '.json', '.php', '.java', '.sql'], default=['.py', '.js', '.html'])
    
    if st.button("🔄 Scan Codebase"):
        if not scan_path:
            st.warning("Path tidak boleh kosong")
        else:
            context, files = scan_directory(scan_path, extensions)
            st.session_state['code_context'] = context
            st.session_state['file_list'] = files
            st.session_state['file_count'] = len(files)
            st.toast(f"Berhasil scan {len(files)} file!", icon="✅")

    if 'file_list' in st.session_state and st.session_state['file_list']:
        with st.expander(f"Lihat {st.session_state['file_count']} File"):
            st.write(st.session_state['file_list'])

# --- 4. CHAT INTERFACE ---
st.header("⚡ Local AI Developer")
st.caption(f"Connected to: **{selected_id}** via Secure Env")

if "messages" not in st.session_state:
    st.session_state["messages"] = [{"role": "assistant", "content": "Halo! Sistem aman terkoneksi. Silakan tanya tentang kode Anda."}]

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

if prompt := st.chat_input("Contoh: 'Buatkan dokumentasi untuk file app.py'"):
    
    # Tidak perlu cek API Key di sini lagi karena sudah dicek di awal (Fail-fast)

    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    code_context = st.session_state.get('code_context', '')
    if not code_context:
        st.warning("⚠️ Belum ada file yang di-scan.")

    sys_prompt = f"""
    You are an expert Senior Software Engineer.
    The user is asking questions about their local codebase.
    
    --- CODEBASE CONTEXT START ---
    {code_context[:100000]} 
    --- CODEBASE CONTEXT END ---
    
    Instructions:
    1. Answer based strictly on the provided code context.
    2. Provide clean, secure, and production-ready code.
    3. Use Markdown for code blocks.
    """

    with st.chat_message("assistant"):
        streambox = st.empty()
        full_res = ""
        
        try:
            # Menggunakan API_KEY yang diambil dari .env di baris awal
            client = OpenAI(api_key=API_KEY, base_url=SUMOPOD_BASE_URL)
            
            stream = client.chat.completions.create(
                model=selected_id,
                messages=[
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": prompt}
                ],
                stream=True,
                temperature=0.7
            )
            
            for chunk in stream:
                if chunk.choices[0].delta.content:
                    full_res += chunk.choices[0].delta.content
                    streambox.markdown(full_res + "▌")
            
            streambox.markdown(full_res)
            st.session_state.messages.append({"role": "assistant", "content": full_res})
            
        except Exception as e:
            st.error(f"Error Koneksi: {e}")