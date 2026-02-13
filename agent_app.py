import streamlit as st
import os
import re
from openai import OpenAI
from dotenv import load_dotenv

# --- 0. SETUP & KEAMANAN ---
load_dotenv()
API_KEY = os.getenv("OPENAI_API_KEY") # Pastikan nama variabel ENV sesuai dengan yang di file .env Anda
SUMOPOD_BASE_URL = "https://ai.sumopod.com/v1"

st.set_page_config(page_title="Local AI Agent (Read/Write)", layout="wide", page_icon="🤖")

if not API_KEY:
    st.error("⛔ API Key tidak ditemukan di .env")
    st.stop()

# --- 1. CONFIG MODEL ---
MODELS_DB = {
    "deepseek-v3-2-251201": {"provider": "byteplus", "context": "128k", "desc": "Free Tier - DeepSeek"},
    "azure_ai/kimi-k2.5": {"provider": "azure", "context": "262k", "desc": "Free Tier - High Context"},
    "gemini/gemini-2.0-flash": {"provider": "google", "context": "1M", "desc": "Fast & Cheap"},
    "claude-sonnet-4": {"provider": "anthropic", "context": "200k", "desc": "Smartest"}
}

# --- 2. FUNGSI FILE SYSTEM (BACA & TULIS) ---
def scan_directory(directory, allowed_exts):
    code_context = ""
    file_list = []
    ignore_dirs = {'.git', 'node_modules', 'venv', '__pycache__', '.idea', '.vscode', 'dist', 'build'}
    
    for root, dirs, files in os.walk(directory):
        dirs[:] = [d for d in dirs if d not in ignore_dirs]
        for file in files:
            if any(file.endswith(ext) for ext in allowed_exts):
                path = os.path.join(root, file)
                try:
                    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                        rel_path = os.path.relpath(path, directory)
                        code_context += f"\n--- FILE: {rel_path} ---\n{f.read()}\n"
                        file_list.append(rel_path)
                except: pass
    return code_context, file_list

def save_file_to_disk(filepath, content):
    """Fungsi untuk menulis file fisik ke disk"""
    try:
        # Pastikan folder tujuannya ada
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
        return True, f"Berhasil menyimpan: {filepath}"
    except Exception as e:
        return False, f"Gagal menyimpan: {e}"

# --- 3. PARSER RESPONSE AI ---
def parse_ai_response(text):
    """Mencari pola ```filename ... ``` atau tag khusus"""
    # Pola Regex: Mencari blok kode dengan header ### WRITE: namafile
    # Format AI yang diminta: 
    # ### WRITE: path/to/file.py
    # ```python
    # code here
    # ```
    
    changes = []
    
    # Regex sederhana untuk menangkap intent pembuatan file
    # Pola: ### WRITE: [namafile] ...isi... ### END WRITE
    pattern = r"### WRITE: (.*?)\n(.*?)### END WRITE"
    matches = re.findall(pattern, text, re.DOTALL)
    
    for filename, content in matches:
        # Bersihkan markdown code block jika ada (```python ... ```)
        clean_content = re.sub(r"^```\w*\n", "", content.strip()) # Hapus pembuka ```python
        clean_content = re.sub(r"\n```$", "", clean_content)      # Hapus penutup ```
        changes.append({"file": filename.strip(), "content": clean_content})
        
    return changes

# --- 4. UI SIDEBAR ---
with st.sidebar:
    st.title("🛠️ Agent Controller")
    selected_id = st.selectbox("Model", list(MODELS_DB.keys()), index=0)
    
    st.divider()
    scan_path = st.text_input("Work Directory", value="./")
    if st.button("🔄 Scan Workspace"):
        ctx, files = scan_directory(scan_path, ['.py', '.js', '.html', '.css', '.md', '.json', '.txt'])
        st.session_state['context'] = ctx
        st.session_state['files'] = files
        st.toast(f"Memuat {len(files)} file ke memori AI.")

# --- 5. MAIN INTERFACE ---
st.header("🤖 AI Software Engineer Agent")
st.caption("Agent ini bisa membaca DAN menulis file di komputer Anda.")

if "messages" not in st.session_state:
    st.session_state["messages"] = []

# Tampilkan Chat History
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        # Jika pesan ini punya lampiran perubahan file, tampilkan statusnya
        if "file_changes" in msg:
            for change in msg["file_changes"]:
                with st.expander(f"📝 Draft File: {change['file']}"):
                    st.code(change['content'])
                    st.info("File ini digenerate oleh AI.")

# --- INPUT USER ---
if prompt := st.chat_input("Perintah (misal: 'Buatkan file kalkulator.py')"):
    
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Context setup
    context_data = st.session_state.get('context', '')
    
    # SYSTEM PROMPT CANGGIH (AGENT MODE)
    system_prompt = f"""
    You are an AI Software Engineer Agent. You have READ and WRITE access to the user's local directory.
    
    CURRENT CODEBASE CONTEXT:
    {context_data[:80000]}
    
    INSTRUCTIONS:
    1. If the user asks to CREATE or EDIT a file, you MUST use the following format exactly:
    
    ### WRITE: path/to/filename.ext
    ```language
    Put the full code content here
    ```
    ### END WRITE
    
    2. You can write multiple files in one response.
    3. If editing, rewrite the FULL file content (do not use diffs).
    4. Explain your plan briefly before providing the code blocks.
    """

    with st.chat_message("assistant"):
        placeholder = st.empty()
        full_response = ""
        
        try:
            client = OpenAI(api_key=API_KEY, base_url=SUMOPOD_BASE_URL)
            stream = client.chat.completions.create(
                model=selected_id,
                messages=[{"role": "system", "content": system_prompt}] + [m for m in st.session_state.messages if "file_changes" not in m], # Kirim history chat saja
                stream=True
            )
            
            for chunk in stream:
                if chunk.choices[0].delta.content:
                    full_response += chunk.choices[0].delta.content
                    placeholder.markdown(full_response + "▌")
            
            placeholder.markdown(full_response)
            
            # --- PARSING & ACTION ---
            # Cek apakah AI ingin nulis file
            detected_changes = parse_ai_response(full_response)
            
            msg_data = {"role": "assistant", "content": full_response}
            if detected_changes:
                msg_data["file_changes"] = detected_changes
            
            st.session_state.messages.append(msg_data)
            
            # Jika ada perubahan, paksa rerun agar tombol muncul di bawah
            if detected_changes:
                st.rerun()
                
        except Exception as e:
            st.error(f"Error: {e}")

# --- 6. AREA EKSEKUSI (ACTION BUTTONS) ---
# Bagian ini mengecek pesan terakhir, jika ada 'draft file', tampilkan tombol Save
if st.session_state.messages:
    last_msg = st.session_state.messages[-1]
    if last_msg["role"] == "assistant" and "file_changes" in last_msg:
        
        st.divider()
        st.subheader("⚠️ Tindakan Diperlukan: Review Kode")
        
        for i, change in enumerate(last_msg["file_changes"]):
            col1, col2 = st.columns([3, 1])
            with col1:
                st.markdown(f"**Target File:** `{change['file']}`")
            with col2:
                # Tombol Aksi
                btn_key = f"save_{len(st.session_state.messages)}_{i}"
                if st.button(f"💾 Simpan {os.path.basename(change['file'])}", key=btn_key):
                    # Eksekusi tulis ke disk
                    full_path = os.path.join(scan_path, change['file'])
                    success, msg = save_file_to_disk(full_path, change['content'])
                    
                    if success:
                        st.toast(msg, icon="✅")
                        st.success(f"File `{change['file']}` berhasil disimpan ke disk!")
                        # Update context agar AI tahu file sudah ada
                        new_ctx, _ = scan_directory(scan_path, ['.py', '.js', '.html'])
                        st.session_state['context'] = new_ctx
                    else:
                        st.error(msg)
            
            with st.expander("Lihat Isi Kode"):
                st.code(change['content'], language='python')