
import os
import hashlib
import json
from io import BytesIO

import streamlit as st
import streamlit.components.v1 as components

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pypdf import PdfReader
from PIL import Image


# ==========================================
# 1. APP CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="SMART AI",
    page_icon="🤖",
    layout="centered"
)

load_dotenv()

try:
    API_KEY = st.secrets["GEMINI_API_KEY"]
except Exception:
    API_KEY = os.getenv("GEMINI_API_KEY")

MODEL = "gemini-3.5-flash-lite"

st.title("🤖 SMART AI")
st.caption("Your Personal AI Assistant ⚡")

if not API_KEY:
    st.error(
        "Gemini API key not found. "
        "Please configure your .env file or Streamlit Secrets."
    )
    st.stop()

client = genai.Client(api_key=API_KEY)


# ==========================================
# 2. SESSION STATE
# ==========================================

if "messages" not in st.session_state:
    st.session_state.messages = []

if "voice_enabled" not in st.session_state:
    st.session_state.voice_enabled = False

if "last_voice_id" not in st.session_state:
    st.session_state.last_voice_id = None


# ==========================================
# 3. BROWSER VOICE ASSISTANT
# ==========================================

def speak_text(text):

    safe_text = json.dumps(text).replace("<", "\\u003c")

    html_code = f"""
    <div style="font-family:Arial,sans-serif;">
        <button
            onclick="speakAnswer()"
            style="
                background:#2563eb;
                color:white;
                border:0;
                padding:10px 18px;
                border-radius:10px;
                cursor:pointer;
                font-size:15px;
            ">
            🔊 Listen to Answer
        </button>

        <button
            onclick="speechSynthesis.cancel()"
            style="
                background:#64748b;
                color:white;
                border:0;
                padding:10px 18px;
                border-radius:10px;
                cursor:pointer;
                font-size:15px;
                margin-left:8px;
            ">
            ⏹ Stop
        </button>
    </div>

    <script>
        const answerText = {safe_text};

        function speakAnswer() {{
            if (!("speechSynthesis" in window)) {{
                alert("Speech is not supported by this browser.");
                return;
            }}

            speechSynthesis.cancel();

            const message = new SpeechSynthesisUtterance(answerText);
            message.lang = "en-IN";
            message.rate = 1;

            speechSynthesis.speak(message);
        }}
    </script>
    """

    components.html(html_code, height=65)


# ==========================================
# 4. SIDEBAR
# ==========================================

with st.sidebar:

    st.title("🤖 SMART AI")

    if st.button("＋ New Chat", use_container_width=True):

        st.session_state.messages = []
        st.session_state.last_voice_id = None

        st.rerun()

    st.divider()

    st.subheader("Chat History")

    if st.session_state.messages:

        for index, message in enumerate(
            st.session_state.messages
        ):

            if message["role"] == "user":

                st.caption(
                    f"💬 {message['content'][:35]}"
                )

    else:
        st.caption("Your conversations will appear here.")

    st.divider()

    st.session_state.voice_enabled = st.toggle(
        "🔊 Voice Assistant",
        value=st.session_state.voice_enabled
    )

    st.caption("Powered by Google Gemini")


# ==========================================
# 5. DISPLAY OLD MESSAGES
# ==========================================

for message in st.session_state.messages:

    with st.chat_message(message["role"]):

        st.markdown(message["content"])


# ==========================================
# 6. VOICE DICTATION
# ==========================================

st.write("🎤 **Speak your question**")

voice_recording = st.audio_input(
    "Record your question",
    sample_rate=16000,
    key="voice_input"
)


# ==========================================
# 7. CHAT INPUT AND FILE ATTACHMENTS
# ==========================================

user_input = st.chat_input(
    "Ask SMART AI...",
    accept_file="multiple",
    file_type=["pdf", "png", "jpg", "jpeg"]
)


# ==========================================
# 8. GET USER QUESTION
# ==========================================

prompt = ""
uploaded_files = []

if user_input:

    prompt = (user_input.text or "").strip()
    uploaded_files = user_input.files

elif voice_recording is not None:

    audio_bytes = voice_recording.getvalue()

    audio_id = hashlib.sha256(
        audio_bytes
    ).hexdigest()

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
                            mime_type=(
                                voice_recording.type or "audio/wav"
                            )
                        )
                    ]
                )

            prompt = (
                transcription.text or ""
            ).strip()

            if prompt:
                st.success("You said: " + prompt)

            else:
                st.warning(
                    "I could not understand your recording."
                )

        except Exception as error:

            st.error(
                f"Voice recognition error: {error}"
            )


# ==========================================
# 9. PROCESS USER QUESTION
# ==========================================

if prompt or uploaded_files:

    if not prompt:
        prompt = "Please explain the uploaded file."

    # Save user message in this browser session
    st.session_state.messages.append({
        "role": "user",
        "content": prompt
    })

    with st.chat_message("user"):

        st.markdown(prompt)

        for file in uploaded_files:
            st.caption("📎 " + file.name)

    # Prepare previous conversation
    history = []

    for message in st.session_state.messages[:-1]:

        history.append(
            f"{message['role']}: {message['content']}"
        )

    history_text = "\n".join(history)

    # Prepare Gemini instructions
    contents = [
        f"""
You are SMART AI, a helpful personal AI assistant.

Your instructions:

1. Answer in simple English.
2. Explain difficult topics step by step.
3. Give examples whenever useful.
4. Be friendly and professional.
5. Answer questions about uploaded PDFs and images.
6. If the user asks for code, provide correct and understandable code.
7. Do not claim to have information that you do not have.

PREVIOUS CONVERSATION:

{history_text}

CURRENT QUESTION:

{prompt}
"""
    ]


    # ======================================
    # 10. READ UPLOADED FILES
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
                        f"""
PDF DOCUMENT: {file.name}

DOCUMENT CONTENT:

{pdf_text[:12000]}
"""
                    )

                else:

                    st.warning(
                        f"No selectable text found in {file.name}. "
                        "Scanned PDFs may require OCR."
                    )

            elif file_name.endswith(
                (".png", ".jpg", ".jpeg")
            ):

                picture = Image.open(
                    BytesIO(file.getvalue())
                ).convert("RGB")

                contents.append(picture)


        # ==================================
        # 11. GEMINI RESPONSE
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
                        max_output_tokens=1024
                    )
                )

                def generate_text():

                    for chunk in stream:

                        if chunk.text:
                            yield chunk.text

                answer = st.write_stream(
                    generate_text()
                )

            if not answer:
                answer = "Sorry, I could not generate a response."

            # Save assistant response in this session
            st.session_state.messages.append({
                "role": "assistant",
                "content": answer
            })

            # ==================================
            # 12. VOICE OUTPUT
            # ==================================

            if st.session_state.voice_enabled:

                speak_text(answer)

    except Exception as error:

        st.error(
            f"SMART AI error: {error}"
        )

        st.info(
            "Please check your internet connection, "
            "Gemini API key and uploaded file."
        )
