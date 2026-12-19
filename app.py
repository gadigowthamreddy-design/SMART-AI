
import os
import sqlite3
import tempfile
import hashlib
from io import BytesIO

import streamlit as st
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pypdf import PdfReader
from PIL import Image
import pyttsx3


# ==========================================
# 1. APP CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="SMART AI",
    page_icon="🤖",
    layout="centered"
)

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = "gemini-3.5-flash-lite"
DB_NAME = "smart_ai.db"

st.title("🤖 SMART AI")
st.caption("Your Personal AI Assistant ⚡")

if not API_KEY:
    st.error("Gemini API key not found. Check your .env file.")
    st.stop()

client = genai.Client(api_key=API_KEY)


# ==========================================
# 2. DATABASE
# ==========================================

def get_connection():
    return sqlite3.connect(DB_NAME)


def setup_database():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS chat_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER,
            role TEXT,
            content TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()


def create_chat():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        "INSERT INTO chat_sessions (title) VALUES (?)",
        ("New Chat",)
    )

    chat_id = cursor.lastrowid

    conn.commit()
    conn.close()

    return chat_id


def get_chats():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, title
        FROM chat_sessions
        ORDER BY id DESC
    """)

    chats = cursor.fetchall()
    conn.close()

    return chats


def get_messages(chat_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT role, content
        FROM messages
        WHERE chat_id = ?
        ORDER BY id
    """, (chat_id,))

    messages = cursor.fetchall()
    conn.close()

    return messages


def save_message(chat_id, role, content):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO messages (chat_id, role, content)
        VALUES (?, ?, ?)
    """, (chat_id, role, content))

    conn.commit()
    conn.close()


def update_chat_title(chat_id, title):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE chat_sessions
        SET title = ?
        WHERE id = ?
    """, (title[:40], chat_id))

    conn.commit()
    conn.close()


setup_database()


# ==========================================
# 3. SESSION STATE
# ==========================================

if "current_chat_id" not in st.session_state:
    chats = get_chats()

    if chats:
        st.session_state.current_chat_id = chats[0][0]
    else:
        st.session_state.current_chat_id = create_chat()

if "voice_enabled" not in st.session_state:
    st.session_state.voice_enabled = False

if "last_voice_id" not in st.session_state:
    st.session_state.last_voice_id = None


# ==========================================
# 4. VOICE OUTPUT FUNCTION
# ==========================================

def speak_text(text):

    audio_path = None

    try:
        with tempfile.NamedTemporaryFile(
            suffix=".wav",
            delete=False
        ) as audio_file:
            audio_path = audio_file.name

        engine = pyttsx3.init()
        engine.setProperty("rate", 175)

        engine.save_to_file(text, audio_path)
        engine.runAndWait()
        engine.stop()

        with open(audio_path, "rb") as file:
            audio_data = file.read()

        return audio_data

    finally:
        if audio_path and os.path.exists(audio_path):
            os.remove(audio_path)


# ==========================================
# 5. SIDEBAR
# ==========================================

with st.sidebar:

    st.title("🤖 SMART AI")

    if st.button("＋ New Chat", use_container_width=True):
        st.session_state.current_chat_id = create_chat()
        st.rerun()

    st.divider()

    st.subheader("Chat History")

    chats = get_chats()

    if chats:

        chat_titles = {
            chat_id: title
            for chat_id, title in chats
        }

        chat_ids = list(chat_titles.keys())

        current_index = (
            chat_ids.index(st.session_state.current_chat_id)
            if st.session_state.current_chat_id in chat_ids
            else 0
        )

        selected_chat = st.selectbox(
            "Previous conversations",
            options=chat_ids,
            format_func=lambda x: chat_titles[x],
            index=current_index,
            label_visibility="collapsed"
        )

        if selected_chat != st.session_state.current_chat_id:
            st.session_state.current_chat_id = selected_chat
            st.rerun()

    st.divider()

    st.session_state.voice_enabled = st.toggle(
        "🔊 Voice Assistant",
        value=st.session_state.voice_enabled
    )

    st.caption("Powered by Google Gemini")


# ==========================================
# 6. DISPLAY CHAT HISTORY
# ==========================================

chat_id = st.session_state.current_chat_id

old_messages = get_messages(chat_id)

for role, content in old_messages:

    with st.chat_message(role):
        st.markdown(content)


# ==========================================
# 7. VOICE DICTATION
# ==========================================

st.audio_input(
    "🎤 Record your question",
    sample_rate=16000,
    key="voice_input"
)

voice_recording = st.session_state.get("voice_input")


# ==========================================
# 8. CHAT INPUT WITH FILE ATTACHMENTS
# ==========================================

user_input = st.chat_input(
    "Ask SMART AI...",
    accept_file="multiple",
    file_type=["pdf", "png", "jpg", "jpeg"]
)


# ==========================================
# 9. GET QUESTION FROM TYPING OR VOICE
# ==========================================

prompt = ""
uploaded_files = []

if user_input:

    prompt = user_input.text.strip()
    uploaded_files = user_input.files

elif voice_recording is not None:

    audio_bytes = voice_recording.getvalue()

    audio_id = hashlib.sha256(audio_bytes).hexdigest()

    if audio_id != st.session_state.last_voice_id:

        st.session_state.last_voice_id = audio_id

        try:
            with st.spinner("🎤 SMART AI is listening..."):

                transcription = client.models.generate_content(
                    model=MODEL,
                    contents=[
                        "Transcribe the spoken words accurately. "
                        "Return only the words spoken.",
                        types.Part.from_bytes(
                            data=audio_bytes,
                            mime_type=voice_recording.type or "audio/wav"
                        )
                    ]
                )

            prompt = (transcription.text or "").strip()

            if prompt:
                st.success("You said: " + prompt)
            else:
                st.warning("I could not understand the recording.")

        except Exception as e:
            st.error(f"Voice recognition error: {e}")


# ==========================================
# 10. PROCESS QUESTION
# ==========================================

if prompt or uploaded_files:

    if not prompt:
        prompt = "Please explain the uploaded file."

    # Save user message
    previous_messages = get_messages(chat_id)

    save_message(chat_id, "user", prompt)

    with st.chat_message("user"):

        st.markdown(prompt)

        for file in uploaded_files:
            st.caption("📎 " + file.name)

    # Update chat title for the first question
    if len(previous_messages) == 0:
        update_chat_title(chat_id, prompt)

    # Prepare conversation history
    history = "\n".join(
        f"{role}: {content}"
        for role, content in previous_messages
    )

    contents = [
        f"""
        You are SMART AI, a helpful personal AI assistant.

        Answer in simple English.
        Explain difficult topics step by step.
        Give examples when useful.
        Use uploaded files when relevant.

        PREVIOUS CONVERSATION:
        {history}

        CURRENT QUESTION:
        {prompt}
        """
    ]

    # ======================================
    # 11. READ PDF AND IMAGES
    # ======================================

    try:

        for file in uploaded_files:

            file_name = file.name.lower()

            if file_name.endswith(".pdf"):

                reader = PdfReader(
                    BytesIO(file.getvalue())
                )

                pdf_text = "\n".join(
                    page.extract_text() or ""
                    for page in reader.pages
                )

                if pdf_text.strip():
                    contents.append(
                        f"PDF DOCUMENT: {file.name}\n"
                        f"DOCUMENT CONTENT:\n"
                        f"{pdf_text[:12000]}"
                    )
                else:
                    st.warning(
                        f"No selectable text found in {file.name}. "
                        "Scanned PDFs may need OCR."
                    )

            elif file_name.endswith(
                (".png", ".jpg", ".jpeg")
            ):

                picture = Image.open(
                    BytesIO(file.getvalue())
                )

                contents.append(picture)

        # ==================================
        # 12. GEMINI STREAMING RESPONSE
        # ==================================

        with st.chat_message("assistant"):

            with st.spinner("SMART AI is thinking..."):

                stream = client.models.generate_content_stream(
                    model=MODEL,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        thinking_config=types.ThinkingConfig(
                            thinking_level="MINIMAL"
                        ),
                        max_output_tokens=512
                    )
                )

                def generate_text():

                    for chunk in stream:

                        if chunk.text:
                            yield chunk.text

                answer = st.write_stream(generate_text())

            # Save AI response
            save_message(
                chat_id,
                "assistant",
                answer
            )

            # ==================================
            # 13. VOICE ASSISTANT
            # ==================================

            if st.session_state.voice_enabled:

                try:

                    with st.spinner("🔊 Preparing voice..."):

                        speech = speak_text(answer)

                    st.audio(
                        speech,
                        format="audio/wav"
                    )

                except Exception as e:

                    st.warning(
                        f"Voice output error: {e}"
                    )

    except Exception as e:

        st.error(f"SMART AI error: {e}")
