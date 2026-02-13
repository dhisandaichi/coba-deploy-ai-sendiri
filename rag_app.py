import streamlit as st
import os
import pandas as pd
from pypdf import PdfReader
from openai import OpenAI
from dotenv import load_dotenv

# --- 0. SETUP & KEAMANAN ---
load_dotenv()
API_KEY = os.getenv("OPENAI_API_KEY") 
SUMOPOD_BASE_URL = "https://ai.sumopod.com/v1"

st.set_page_config(page_title="Mini RAG (Free Models)", layout="wide", page_icon="📚")

if not API_KEY:
    st.error("⛔ API Key tidak ditemukan di .env")
    st.stop()

# --- 1. MODEL DATABASE (SESUAI SCREENSHOT) ---
MODELS_DB = {
    "azure_ai/kimi-k2.5": {
        "provider": "azure_ai", 
        "context": "262,144", 
        "desc": "Free Tier - Context Besar"
    },
    "deepseek-v3-2-251201": {
        "provider": "byteplus", 
        "context": "128,000", 
        "desc": "Free Tier - DeepSeek V3"
    },
    "glm-4-7-251222": {
        "provider": "byteplus", 
        "context": "256,000", 
        "desc": "Free Tier - GLM 4"
    },
    "kimi-k2-250905": {
        "provider": "byteplus", 
        "context": "256,000", 
        "desc": "Free Tier - Kimi K2"
    }
}

# --- 2. FUNGSI PEMBACA DOKUMEN ---

def read_pdf(file_path):
    """Ekstrak teks dari PDF per halaman"""
    try:
        reader = PdfReader(file_path)
        text = f"\n--- INFO PDF: {len(reader.pages)} Halaman ---\n"
        for i, page in enumerate(reader.pages):
            content = page.extract_text()
            if content:
                text += f"\n[Halaman {i+1}]\n{content}"
        return text
    except Exception as e:
        return f"[Error baca PDF: {e}]"

def read_csv(file_path):
    """Baca CSV jadi format Markdown Table"""
    try:
        df = pd.read_csv(file_path)
        # Ambil maksimal 100 baris agar tidak over-limit
        if len(df) > 100:
            preview = df.head(100).to_markdown(index=False)
            preview += f"\n\n...(Data dipotong, total {len(df)} baris)..."
            return preview
        return df.to_markdown(index=False)
    except Exception as e:
        return f"[Error baca CSV: {e}]"

def scan_directory(directory, allowed_exts):
    code_context = ""
    file_list = []
    ignore_dirs = {'.git', 'node_modules', 'venv', '__pycache__', '.vscode'}
    
    # UI Progress
    progress_bar = st.progress(0, text="Sedang membaca dokumen...")
    all_files = []
    
    # Collecting files
    for root, dirs, files in os.walk(directory):
        dirs[:] = [d for d in dirs if d not in ignore_dirs]
        for file in files:
            if any(file.endswith(ext) for ext in allowed_exts):
                all_files.append(os.path.join(root, file))
    
    total = len(all_files)
    if total == 0:
        progress_bar.empty()
        return "", []

    # Reading files
    for i, path in enumerate(all_files):
        rel_path = os.path.relpath(path, directory)
        ext = os.path.splitext(path)[1].lower()
        content = ""
        
        try:
            if ext == '.pdf':
                content = read_pdf(path)
            elif ext == '.csv':
                content = read_csv(path)
            else:
                # Text/Code file
                with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
            
            code_context += f"\n\n{'='*30}\nFILE: {rel_path} (Tipe: {ext})\n{'='*30}\n{content}\n"
            file_list.append(rel_path)
            
        except Exception:
            pass # Skip file bermasalah
            
        progress_bar.progress((i + 1) / total)
    
    progress_bar.empty()
    return code_context, file_list

# --- 3. SIDEBAR UI ---
with st.sidebar:
    st.title("📚 Dokumen & Data Chat")
    
    # Pilihan Model (Sesuai Screenshot)
    st.subheader("🤖 Pilih Model (Gratis)")
    selected_id = st.selectbox("Daftar Model", list(MODELS_DB.keys()))
    model_info = MODELS_DB[selected_id]
    
    st.info(f"**Provider:** {model_info['provider']}\n\n**Context:** {model_info['context']}")
    
    st.divider()
    
    # Scanner
    st.subheader("📂 Sumber Data")
    scan_path = st.text_input("Path Folder", value="./")
    
    col1, col2 = st.columns(2)
    with col1:
        use_pdf = st.checkbox("PDF", value=True)
        use_csv = st.checkbox("CSV/Excel", value=True)
    with col2:
        use_code = st.checkbox("Code (.py/.js)", value=True)
        use_txt = st.checkbox("Text (.md/.txt)", value=True)
        
    # Tentukan ekstensi berdasarkan checkbox
    extensions = []
    if use_pdf: extensions.append('.pdf')
    if use_csv: extensions.append('.csv')
    if use_code: extensions.extend(['.py', '.js', '.html', '.json', '.sql'])
    if use_txt: extensions.extend(['.txt', '.md'])

    if st.button("🔄 Scan Folder"):
        if not extensions:
            st.warning("Pilih minimal satu tipe file.")
        else:
            ctx, files = scan_directory(scan_path, extensions)
            st.session_state['rag_context'] = ctx
            st.session_state['rag_files'] = files
            st.toast(f"Berhasil membaca {len(files)} dokumen!")

    if 'rag_files' in st.session_state and st.session_state['rag_files']:
        with st.expander(f"Lihat {len(st.session_state['rag_files'])} File"):
            st.write(st.session_state['rag_files'])

# --- 4. MAIN CHAT AREA ---
st.header("🧠 Analisis Dokumen Lokal")
st.caption(f"Menggunakan Model: **{selected_id}**")

if "rag_messages" not in st.session_state:
    st.session_state["rag_messages"] = [{"role": "assistant", "content": "Halo! Silakan scan folder berisi PDF, CSV, atau Kode Anda."}]

for msg in st.session_state.rag_messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

if prompt := st.chat_input("Tanya tentang data CSV atau isi PDF..."):
    
    # User Message
    st.session_state.rag_messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Ambil Context
    context_data = st.session_state.get('rag_context', '')
    if not context_data:
        st.warning("⚠️ Konteks kosong. AI menjawab berdasarkan pengetahuan umum saja.")

    # System Prompt Khusus Analisis Data
    system_prompt = f"""
    Anda adalah Asisten Analis Data & Dokumen Cerdas.
    Tugas Anda adalah menjawab pertanyaan user berdasarkan FILE yang disediakan di bawah ini.
    
    --- MULAI KONTEKS FILE ---
    {context_data[:200000]} 
    --- AKHIR KONTEKS FILE ---
    (Catatan: Jika konteks terlalu panjang, bagian akhir mungkin terpotong)

    INSTRUKSI:
    1. Jika user bertanya tentang CSV, analisalah data tabelnya (misal: hitung total, rata-rata, tren).
    2. Jika user bertanya tentang PDF, kutip bagian yang relevan.
    3. Jawablah dengan bahasa Indonesia yang jelas dan profesional.
    """

    # AI Response Stream
    with st.chat_message("assistant"):
        placeholder = st.empty()
        full_response = ""
        
        try:
            client = OpenAI(api_key=API_KEY, base_url=SUMOPOD_BASE_URL)
            
            stream = client.chat.completions.create(
                model=selected_id,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt}
                ],
                stream=True,
                temperature=0.3 # Rendah agar lebih faktual baca data
            )
            
            for chunk in stream:
                if chunk.choices[0].delta.content:
                    full_response += chunk.choices[0].delta.content
                    placeholder.markdown(full_response + "▌")
            
            placeholder.markdown(full_response)
            st.session_state.rag_messages.append({"role": "assistant", "content": full_response})
            
        except Exception as e:
            st.error(f"Terjadi Kesalahan: {e}")