import os
import re
import streamlit as st
import streamlit.components.v1 as components
from google import genai
from google.genai import types

# ---------------------------------------------------------------------------
# 0. AUTHENTICATION & ENVIRONMENT CLEANUP
# ---------------------------------------------------------------------------
# Strip conflicting Vertex AI or OAuth environment variables that cause 401 
# errors when using standard AI Studio API keys (including new AQ. keys).
os.environ.pop("GOOGLE_GENAI_USE_VERTEXAI", None)
os.environ.pop("GOOGLE_APPLICATION_CREDENTIALS", None)

# ---------------------------------------------------------------------------
# 1. PAGE CONFIGURATION & MINIMALIST STYLING
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="AI Coding Studio",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for modern typography, sleek rounded corners, and minimal clutter
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    }
    
    code, pre, .stCode {
        font-family: 'JetBrains Mono', monospace !important;
    }

    /* Hide noisy default Streamlit headers and footers */
    #MainMenu, footer, header {
        visibility: hidden;
    }

    /* Clean up sidebar borders */
    section[data-testid="stSidebar"] {
        border-right: 1px solid rgba(128, 128, 128, 0.2);
    }

    /* Smooth rounded styling for buttons and inputs */
    .stTextInput input, .stSelectbox select, .stButton button, .stChatInput textarea {
        border-radius: 8px !important;
    }

    /* Remove heavy borders around tabs */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 6px 6px 0px 0px;
        padding-top: 8px;
        padding-bottom: 8px;
    }
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# 2. SESSION STATE INITIALIZATION
# ---------------------------------------------------------------------------
if "messages" not in st.session_state:
    st.session_state.messages = []

if "latest_code_blocks" not in st.session_state:
    st.session_state.latest_code_blocks = {"html": "", "css": "", "js": ""}

# ---------------------------------------------------------------------------
# 3. SIDEBAR: MODEL CONFIGURATION
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("### ⚡ AI Studio Settings")
    st.caption("Configure your model and API credentials.")
    
    api_key = st.text_input(
        "Gemini API Key",
        type="password",
        value=os.environ.get("GEMINI_API_KEY", ""),
        help="Enter your AI Studio API key (starts with AIza or AQ.)."
    )
    
    # Set the entered key into the environment so the SDK finds it reliably
    if api_key:
        os.environ["GEMINI_API_KEY"] = api_key.strip()
    
    model_choice = st.selectbox(
        "Model Architecture",
        options=[
            "gemini-3.5-flash",       # High speed & generous free-tier quota
            "gemini-3.1-pro-preview", # Advanced reasoning & complex software architecture
            "gemini-2.5-pro",         # Stable long-context reasoning
            "gemini-3.1-flash-lite"   # High-speed budget model
        ],
        index=0,
        help="Select gemini-3.5-flash for speed and generous rate limits, or 3.1-pro-preview for deep coding logic."
    )
    
    temperature = st.slider(
        "Temperature",
        min_value=0.0,
        max_value=1.0,
        value=0.2,
        step=0.05,
        help="Lower values yield more deterministic, syntactically rigid code."
    )
    
    st.divider()
    if st.button("🗑️ Clear Conversation", use_container_width=True):
        st.session_state.messages = []
        st.session_state.latest_code_blocks = {"html": "", "css": "", "js": ""}
        st.rerun()

# ---------------------------------------------------------------------------
# 4. UTILITY FUNCTIONS: CODE PARSING & SANDBOX PREVIEW
# ---------------------------------------------------------------------------
def extract_code_blocks(text: str) -> dict:
    """Parses markdown for HTML, CSS, and JS code blocks."""
    blocks = {"html": "", "css": "", "js": ""}
    
    html_match = re.search(r'```html\n(.*?)```', text, re.DOTALL | re.IGNORECASE)
    css_match = re.search(r'```css\n(.*?)```', text, re.DOTALL | re.IGNORECASE)
    js_match = re.search(r'```(?:js|javascript)\n(.*?)```', text, re.DOTALL | re.IGNORECASE)
    
    if html_match: blocks["html"] = html_match.group(1).strip()
    if css_match: blocks["css"] = css_match.group(1).strip()
    if js_match: blocks["js"] = js_match.group(1).strip()
    
    return blocks

def render_live_preview(html: str, css: str, js: str, height: int = 500):
    """Compiles isolated code blocks into a secure sandbox iframe."""
    if not html and not js:
        st.info("No renderable HTML or JavaScript code blocks detected in the latest response.")
        return

    compiled_doc = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <style>
            body {{
                margin: 0;
                padding: 16px;
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                background-color: #ffffff;
                color: #111111;
            }}
            {css}
        </style>
        <!-- Standard Game / UI CDN libraries available by default -->
        <script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
        <script src="https://cdn.jsdelivr.net/npm/phaser@3.55.2/dist/phaser.min.js"></script>
    </head>
    <body>
        {html}
        <script>
            try {{
                {js}
            }} catch (err) {{
                document.body.innerHTML += '<div style="color: #D8000C; background-color: #FFBABA; padding: 12px; margin-top: 16px; border-radius: 6px; font-family: monospace; font-size: 13px;"><b>Runtime Sandbox Error:</b> ' + err.message + '</div>';
            }}
        </script>
    </body>
    </html>
    """
    components.html(compiled_doc, height=height, scrolling=True)

# ---------------------------------------------------------------------------
# 5. MAIN STUDIO WORKSPACE (SPLIT LAYOUT)
# ---------------------------------------------------------------------------
col_chat, col_preview = st.columns([1, 1], gap="large")

# -- COLUMN 1: CHAT INTERFACE --
with col_chat:
    st.markdown("### 💬 Conversation")
    
    # Render historical messages
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            
    # Input trigger
    user_prompt = st.chat_input("Ask a coding question, write an algorithm, or build a web app...")
    
    if user_prompt:
        if not api_key:
            st.error("Please provide a valid Gemini API Key in the sidebar.")
            st.stop()
            
        # Append and display user input
        st.session_state.messages.append({"role": "user", "content": user_prompt})
        with st.chat_message("user"):
            st.markdown(user_prompt)
            
        # Generate streaming response from Google GenAI SDK
        with st.chat_message("assistant"):
            try:
                # Initialize client (picks up GEMINI_API_KEY cleanly from os.environ)
                client = genai.Client()
                
                # Convert session history to official SDK Content types
                formatted_contents = []
                for m in st.session_state.messages:
                    role = "user" if m["role"] == "user" else "model"
                    formatted_contents.append(
                        types.Content(
                            role=role,
                            parts=[types.Part.from_text(text=m["content"])]
                        )
                    )
                
                # Explicit instructions targeting full code replacements for live previews
                system_instruction = (
                    "You are an expert, production-grade AI coding assistant. "
                    "Provide clear, bug-free, and modular code. "
                    "When generating or fixing web applications, always separate your code clearly into syntax blocks "
                    "tagged explicitly as ```html, ```css, and ```javascript.\n\n"
                    "CRITICAL RULE: When fixing an error, rewriting, or modifying code based on user feedback, "
                    "ALWAYS return the FULL, complete updated code files. Do not output small fragments or partial snippets, "
                    "otherwise the user's preview system will break."
                )
                
                config = types.GenerateContentConfig(
                    temperature=temperature,
                    system_instruction=system_instruction
                )
                
                # Stream the response chunks directly to the UI
                response_stream = client.models.generate_content_stream(
                    model=model_choice,
                    contents=formatted_contents,
                    config=config
                )
                
                def stream_generator():
                    for chunk in response_stream:
                        if chunk.text:
                            yield chunk.text
                            
                full_response = st.write_stream(stream_generator())
                
                # Save response to history
                st.session_state.messages.append({"role": "assistant", "content": full_response})
                
                # Parse new blocks and merge into state cleanly instead of overwriting with blank strings
                new_blocks = extract_code_blocks(full_response)
                for key in ["html", "css", "js"]:
                    if new_blocks[key]:
                        st.session_state.latest_code_blocks[key] = new_blocks[key]
                
                # Force refresh to update the preview panel
                st.rerun()
                
            except Exception as e:
                st.error(f"API Inference Error: {str(e)}")

# -- COLUMN 2: LIVE PREVIEW & CODE INSPECTOR --
with col_preview:
    st.markdown("### 🖥️ Workspace Sandbox")
    
    # Check if history exists to load initial cache blocks if missing
    if st.session_state.messages and st.session_state.messages[-1]["role"] == "assistant":
        if not any(st.session_state.latest_code_blocks.values()):
            st.session_state.latest_code_blocks = extract_code_blocks(st.session_state.messages[-1]["content"])
            
    blocks = st.session_state.latest_code_blocks
    
    tab_browser, tab_code = st.tabs(["🌐 Live Browser Preview", "📁 File Inspector"])
    
    with tab_browser:
        st.caption("Auto-compiles generated HTML, CSS, and JS into an isolated sandbox.")
        render_live_preview(blocks["html"], blocks["css"], blocks["js"], height=550)
        
    with tab_code:
        st.caption("Extracted project files from the active response.")
        
        if blocks["html"]:
            with st.expander("index.html", expanded=True):
                st.code(blocks["html"], language="html")
        if blocks["css"]:
            with st.expander("style.css", expanded=False):
                st.code(blocks["css"], language="css")
        if blocks["js"]:
            with st.expander("script.js", expanded=False):
                st.code(blocks["js"], language="javascript")
        
        if not any(blocks.values()):
            st.info("No structured code blocks found to inspect.")