"""
模拟面试页面 v3.0 - 面试题生成 + AI语音面试 + 模拟面试
"""
import streamlit as st
import requests
import json

from models.schemas import InterviewRequest
from services.interview_service import interview_service
from config import API_CONFIG

MODEL_NAME_MAP = {
    "DeepSeek 深度求索": "deepseek",
    "通义千问 (Qwen)": "qwen",
    "豆包 (Doubao)": "doubao",
    "Kimi 月之暗面": "kimi",
}


def render_interview_page():
    st.title("💬 面试准备与AI语音模拟")
    st.caption("智能面试题生成 · AI语音面试 · 模拟面试")

    tab1, tab2, tab3 = st.tabs([
        "🎯 生成面试题", "🎤 AI语音面试", "🎭 模拟面试"
    ])

    with tab1:
        render_questions_tab()
    with tab2:
        render_voice_interview_tab()
    with tab3:
        render_simulation_tab()


def render_questions_tab():
    st.subheader("🎯 智能面试题生成")

    col1, col2 = st.columns(2)
    with col1:
        position = st.text_input("面试岗位", placeholder="如: 产品经理", key="iq_position")
        company = st.text_input("目标公司(可选)", placeholder="如: 字节跳动", key="iq_company")
    with col2:
        interview_type = st.selectbox("面试类型", options=["技术面", "HR面", "群面", "行为面试"], key="iq_type")
        difficulty = st.selectbox("难度级别", options=["初级", "中等", "高级"], index=1, key="iq_difficulty")

    question_count = st.slider("题目数量", min_value=3, max_value=20, value=5, key="iq_count")

    # 使用面试模块配置的模型
    model_pref = st.selectbox(
        "模型偏好",
        options=["模块默认", "deepseek", "qwen", "doubao", "kimi"],
        index=0,
        key="iq_model",
        help="可在设置页面配置面试模块的默认模型",
    )

    if st.button("🎯 生成面试题", type="primary", use_container_width=True):
        if not position.strip():
            st.error("请填写面试岗位")
            return

        with st.spinner(f"正在生成{interview_type}面试题..."):
            req = InterviewRequest(
                position=position,
                company=company,
                interview_type=interview_type,
                difficulty=difficulty,
                question_count=question_count,
                model_preference=None if model_pref == "模块默认" else MODEL_NAME_MAP.get(model_pref, model_pref),
            )
            response = interview_service.generate_questions(req)

        st.divider()
        st.subheader(f"📋 {position} - {interview_type}面试题")
        st.caption(f"模型: {response.model_used} | 耗时: {response.response_time_ms:.0f}ms")
        st.markdown(response.answer)

        if response.suggestions:
            with st.expander("💡 更多建议"):
                for sug in response.suggestions:
                    st.caption(f"- {sug}")


def render_voice_interview_tab():
    st.subheader("🎤 AI语音面试")
    st.caption("浏览器内录音 → WebSocket → STT语音识别 → LLM面试官 → TTS语音合成 → 浏览器播放")

    col1, col2 = st.columns(2)
    with col1:
        voice_position = st.text_input("面试岗位", placeholder="如: 前端开发工程师", key="voice_position")
    with col2:
        voice_type = st.selectbox(
            "面试类型",
            options=["技术面", "HR面", "群面"],
            key="voice_type",
        )

    ws_port = API_CONFIG["fastapi_port"]
    # Escape Python values for safe embedding in JS string literal
    pos_escaped = voice_position.replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ")
    type_escaped = voice_type.replace("\\", "\\\\").replace("'", "\\'")

    voice_component_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        background: #0f172a;
        color: #e2e8f0;
        padding: 16px;
        overflow-y: auto;
    }}
    .voice-panel {{
        max-width: 720px;
        margin: 0 auto;
        display: flex;
        flex-direction: column;
        gap: 12px;
    }}
    .status-bar {{
        display: flex;
        align-items: center;
        gap: 8px;
        padding: 8px 14px;
        border-radius: 10px;
        background: #1e293b;
        font-size: 13px;
    }}
    .status-dot {{
        width: 10px;
        height: 10px;
        border-radius: 50%;
        flex-shrink: 0;
    }}
    .status-dot.disconnected {{ background: #64748b; }}
    .status-dot.connected {{ background: #22c55e; }}
    .status-dot.recording {{ background: #ef4444; animation: pulse 0.8s infinite; }}
    .status-dot.processing {{ background: #f59e0b; animation: pulse 0.8s infinite; }}
    @keyframes pulse {{
        0%, 100% {{ opacity: 1; }}
        50% {{ opacity: 0.3; }}
    }}
    .controls {{
        display: flex;
        gap: 10px;
        flex-wrap: wrap;
    }}
    .btn {{
        padding: 10px 20px;
        border: none;
        border-radius: 8px;
        font-size: 14px;
        font-weight: 600;
        cursor: pointer;
        transition: all 0.15s;
        display: flex;
        align-items: center;
        gap: 6px;
    }}
    .btn:disabled {{
        opacity: 0.4;
        cursor: not-allowed;
    }}
    .btn-connect {{ background: #3b82f6; color: #fff; }}
    .btn-connect:hover:not(:disabled) {{ background: #2563eb; }}
    .btn-record {{
        background: #ef4444;
        color: #fff;
        min-width: 130px;
        justify-content: center;
    }}
    .btn-record:hover:not(:disabled) {{ background: #dc2626; }}
    .btn-record.active {{
        animation: pulse-btn 1.2s infinite;
    }}
    @keyframes pulse-btn {{
        0%, 100% {{ box-shadow: 0 0 0 0 rgba(239,68,68,0.5); }}
        50% {{ box-shadow: 0 0 0 12px rgba(239,68,68,0); }}
    }}
    .btn-end {{ background: #475569; color: #e2e8f0; }}
    .btn-end:hover:not(:disabled) {{ background: #334155; }}
    .transcript-area {{
        background: #1e293b;
        border-radius: 10px;
        padding: 12px;
        max-height: 320px;
        overflow-y: auto;
        font-size: 13px;
        line-height: 1.6;
    }}
    .msg {{
        margin-bottom: 10px;
        padding: 8px 12px;
        border-radius: 8px;
        animation: fadeIn 0.3s;
    }}
    @keyframes fadeIn {{ from {{ opacity: 0; transform: translateY(6px); }} to {{ opacity: 1; transform: translateY(0); }} }}
    .msg.interviewer {{ background: #1a2740; border-left: 3px solid #3b82f6; }}
    .msg.candidate {{ background: #271a30; border-left: 3px solid #a855f7; }}
    .msg.system {{ background: #1a2e1a; border-left: 3px solid #22c55e; font-size: 12px; }}
    .msg .role {{ font-weight: 700; font-size: 11px; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 2px; }}
    .msg.interviewer .role {{ color: #60a5fa; }}
    .msg.candidate .role {{ color: #c084fc; }}
    .msg.system .role {{ color: #4ade80; }}
    .msg .text {{ color: #cbd5e1; }}
    .audio-indicator {{
        display: none;
        align-items: center;
        gap: 6px;
        padding: 6px 12px;
        background: #1e293b;
        border-radius: 8px;
        font-size: 12px;
        color: #f59e0b;
    }}
    .audio-indicator.visible {{ display: flex; }}
    .audio-indicator .bars {{
        display: flex;
        gap: 2px;
        align-items: flex-end;
        height: 16px;
    }}
    .audio-indicator .bars span {{
        width: 3px;
        background: #f59e0b;
        border-radius: 2px;
        animation: bounce 0.6s infinite alternate;
    }}
    .audio-indicator .bars span:nth-child(2) {{ animation-delay: 0.1s; }}
    .audio-indicator .bars span:nth-child(3) {{ animation-delay: 0.2s; }}
    .audio-indicator .bars span:nth-child(4) {{ animation-delay: 0.3s; }}
    @keyframes bounce {{ from {{ height: 6px; }} to {{ height: 16px; }} }}
    .empty-hint {{
        color: #64748b;
        text-align: center;
        padding: 30px;
        font-size: 13px;
    }}
    .error-toast {{
        background: #7f1d1d;
        color: #fca5a5;
        padding: 8px 14px;
        border-radius: 8px;
        font-size: 12px;
        display: none;
    }}
    .error-toast.show {{ display: block; }}
    </style>
    </head>
    <body>
    <div class="voice-panel">
        <div class="status-bar">
            <div class="status-dot disconnected" id="statusDot"></div>
            <span id="statusText">未连接</span>
            <span style="flex:1;"></span>
            <span id="turnInfo" style="font-size:11px;color:#64748b;"></span>
        </div>

        <div class="controls">
            <button class="btn btn-connect" id="btnConnect" onclick="connectAndInit()">
                &#9654; 开始面试
            </button>
            <button class="btn btn-record" id="btnRecord" onclick="toggleRecording()" disabled>
                &#127908; 按住录音
            </button>
            <button class="btn btn-end" id="btnEnd" onclick="endInterview()" disabled>
                &#9632; 结束面试
            </button>
        </div>

        <div class="audio-indicator" id="audioIndicator">
            <div class="bars"><span></span><span></span><span></span><span></span></div>
            <span id="audioLabel">AI正在回复...</span>
        </div>

        <div class="error-toast" id="errorToast"></div>

        <div class="transcript-area" id="transcript">
            <div class="empty-hint">
                请在上方填写面试岗位和类型，<br>点击「开始面试」与AI面试官对话
            </div>
        </div>
    </div>

    <script>
    const WS_URL = `ws://localhost:{ws_port}/ws/voice-interview/${{crypto.randomUUID()}}`;
    const POSITION = '{pos_escaped}';
    const INTERVIEW_TYPE = '{type_escaped}';

    let ws = null;
    let audioContext = null;
    let stream = null;
    let processor = null;
    let pcmChunks = [];
    let isRecording = false;
    let connected = false;
    let turn = 0;

    const btnConnect = document.getElementById('btnConnect');
    const btnRecord = document.getElementById('btnRecord');
    const btnEnd = document.getElementById('btnEnd');
    const statusDot = document.getElementById('statusDot');
    const statusText = document.getElementById('statusText');
    const turnInfo = document.getElementById('turnInfo');
    const transcript = document.getElementById('transcript');
    const errorToast = document.getElementById('errorToast');
    const audioIndicator = document.getElementById('audioIndicator');
    const audioLabel = document.getElementById('audioLabel');

    function setStatus(state) {{
        statusDot.className = 'status-dot ' + state;
        const labels = {{
            disconnected: '未连接',
            connected: '已连接',
            recording: '录音中...',
            processing: 'AI思考中...'
        }};
        statusText.textContent = labels[state] || state;
    }}

    function showError(msg) {{
        errorToast.textContent = msg;
        errorToast.className = 'error-toast show';
        setTimeout(() => {{ errorToast.className = 'error-toast'; }}, 5000);
    }}

    function addMessage(role, text) {{
        if (transcript.querySelector('.empty-hint')) {{
            transcript.innerHTML = '';
        }}
        const div = document.createElement('div');
        div.className = 'msg ' + role;
        const roleLabels = {{ interviewer: '面试官', candidate: '你', system: '系统' }};
        div.innerHTML = '<div class="role">' + (roleLabels[role] || role) + '</div><div class="text">' + escapeHtml(text) + '</div>';
        transcript.appendChild(div);
        transcript.scrollTop = transcript.scrollHeight;
    }}

    function updateCandidateMsg(text) {{
        // Replace last candidate placeholder with actual text
        const msgs = transcript.querySelectorAll('.msg.candidate');
        if (msgs.length > 0) {{
            const last = msgs[msgs.length - 1];
            last.querySelector('.text').textContent = text;
        }}
    }}

    function escapeHtml(s) {{
        const d = document.createElement('div');
        d.textContent = s;
        return d.innerHTML;
    }}

    function enableRecord() {{
        if (!connected || isRecording) return;
        btnRecord.disabled = false;
        btnRecord.textContent = '\\1F3A4 按住录音';
        btnRecord.classList.remove('active');
    }}

    function connectAndInit() {{
        if (connected || (ws && ws.readyState === WebSocket.CONNECTING)) return;
        if (!POSITION.trim()) {{
            showError('请先在上方填写面试岗位');
            return;
        }}

        btnConnect.disabled = true;
        btnConnect.textContent = '连接中...';

        try {{
            ws = new WebSocket(WS_URL);

            ws.onopen = () => {{
                connected = true;
                setStatus('connected');
                btnConnect.textContent = '已连接';
                btnConnect.style.background = '#166534';
                btnRecord.disabled = false;
                btnEnd.disabled = false;

                ws.send(JSON.stringify({{
                    type: 'init',
                    position: POSITION,
                    interview_type: INTERVIEW_TYPE
                }}));
            }};

            ws.onmessage = (event) => {{
                const msg = JSON.parse(event.data);

                if (msg.type === 'opening') {{
                    addMessage('interviewer', msg.text);
                    if (msg.audio) playAudioBase64(msg.audio);
                    setStatus('connected');
                    enableRecord();
                }}
                else if (msg.type === 'response') {{
                    if (msg.user_text) updateCandidateMsg(msg.user_text);
                    addMessage('interviewer', msg.text);
                    turn = msg.turn || turn;
                    turnInfo.textContent = '第' + turn + '轮';
                    if (msg.audio) playAudioBase64(msg.audio);
                    setStatus('connected');
                    enableRecord();
                }}
                else if (msg.type === 'interview_end') {{
                    addMessage('system', msg.summary ? '面试回顾:\\n' + msg.summary : '面试已结束');
                    cleanup();
                    setStatus('disconnected');
                    btnConnect.textContent = '重新开始';
                    btnConnect.disabled = false;
                    btnConnect.style.background = '#3b82f6';
                    btnRecord.disabled = true;
                    btnEnd.disabled = true;
                    connected = false;
                }}
                else if (msg.type === 'error') {{
                    showError(msg.message);
                    setStatus('connected');
                    enableRecord();
                }}
                else if (msg.type === 'heartbeat' || msg.type === 'pong') {{
                    // ignore
                }}
            }};

            ws.onclose = () => {{
                if (connected) addMessage('system', '连接已断开');
                cleanup();
                setStatus('disconnected');
                btnConnect.textContent = '重新开始';
                btnConnect.disabled = false;
                btnConnect.style.background = '#3b82f6';
                btnRecord.disabled = true;
                btnEnd.disabled = true;
                connected = false;
            }};

            ws.onerror = () => {{
                showError('WebSocket连接失败，请确认服务已启动(端口{ws_port})');
                btnConnect.disabled = false;
                btnConnect.textContent = '开始面试';
                setStatus('disconnected');
            }};

        }} catch (e) {{
            showError('连接异常: ' + e.message);
            btnConnect.disabled = false;
            btnConnect.textContent = '开始面试';
        }}
    }}

    function playAudioBase64(b64) {{
        try {{
            const binary = atob(b64);
            const len = binary.length;
            const bytes = new Uint8Array(len);
            for (let i = 0; i < len; i++) {{
                bytes[i] = binary.charCodeAt(i);
            }}

            let wavData;
            // Check if already WAV (starts with RIFF)
            if (len > 4 && bytes[0] === 0x52 && bytes[1] === 0x49 && bytes[2] === 0x46 && bytes[3] === 0x46) {{
                wavData = bytes.buffer;
            }} else {{
                wavData = createWAV(bytes.buffer, 16000);
            }}

            const blob = new Blob([wavData], {{ type: 'audio/wav' }});
            const url = URL.createObjectURL(blob);
            const audio = new Audio(url);

            audioIndicator.classList.add('visible');
            audioLabel.textContent = 'AI正在说话...';

            audio.onended = () => {{
                audioIndicator.classList.remove('visible');
                URL.revokeObjectURL(url);
            }};
            audio.onerror = () => {{
                audioIndicator.classList.remove('visible');
                URL.revokeObjectURL(url);
            }};

            audio.play().catch(() => {{
                audioIndicator.classList.remove('visible');
            }});
        }} catch (e) {{
            audioIndicator.classList.remove('visible');
        }}
    }}

    function createWAV(pcmBuffer, sampleRate) {{
        const numChannels = 1;
        const bitsPerSample = 16;
        const byteRate = sampleRate * numChannels * bitsPerSample / 8;
        const blockAlign = numChannels * bitsPerSample / 8;
        const dataSize = pcmBuffer.byteLength;
        const buffer = new ArrayBuffer(44 + dataSize);
        const view = new DataView(buffer);

        function writeStr(offset, str) {{
            for (let i = 0; i < str.length; i++) {{
                view.setUint8(offset + i, str.charCodeAt(i));
            }}
        }}

        writeStr(0, 'RIFF');
        view.setUint32(4, 36 + dataSize, true);
        writeStr(8, 'WAVE');
        writeStr(12, 'fmt ');
        view.setUint32(16, 16, true);
        view.setUint16(20, 1, true);
        view.setUint16(22, numChannels, true);
        view.setUint32(24, sampleRate, true);
        view.setUint32(28, byteRate, true);
        view.setUint16(32, blockAlign, true);
        view.setUint16(34, bitsPerSample, true);
        writeStr(36, 'data');
        view.setUint32(40, dataSize, true);

        new Uint8Array(buffer, 44, dataSize).set(new Uint8Array(pcmBuffer));
        return buffer;
    }}

    async function startMic() {{
        if (stream) return true;
        try {{
            stream = await navigator.mediaDevices.getUserMedia({{
                audio: {{
                    sampleRate: {{ ideal: 16000 }},
                    channelCount: {{ ideal: 1 }},
                    echoCancellation: true,
                    noiseSuppression: true
                }}
            }});
            audioContext = new (window.AudioContext || window.webkitAudioContext)({{ sampleRate: 16000 }});
            const source = audioContext.createMediaStreamSource(stream);
            processor = audioContext.createScriptProcessor(4096, 1, 1);

            processor.onaudioprocess = (e) => {{
                if (!isRecording) return;
                const input = e.inputBuffer.getChannelData(0);
                const int16 = new Int16Array(input.length);
                for (let i = 0; i < input.length; i++) {{
                    int16[i] = Math.max(-32768, Math.min(32767, Math.round(input[i] * 32767)));
                }}
                pcmChunks.push(int16);
            }};

            source.connect(processor);
            processor.connect(audioContext.destination);
            return true;
        }} catch (e) {{
            showError('无法访问麦克风: ' + e.message);
            return false;
        }}
    }}

    function stopMic() {{
        if (processor) {{
            processor.disconnect();
            processor = null;
        }}
        if (stream) {{
            stream.getTracks().forEach(t => t.stop());
            stream = null;
        }}
        if (audioContext) {{
            audioContext.close();
            audioContext = null;
        }}
    }}

    async function toggleRecording() {{
        if (!connected) return;

        if (isRecording) {{
            // Stop recording and send audio
            isRecording = false;
            btnRecord.textContent = '处理中...';
            btnRecord.classList.remove('active');
            btnRecord.disabled = true;
            setStatus('processing');

            // Concatenate all PCM chunks
            let totalLen = 0;
            for (const chunk of pcmChunks) totalLen += chunk.length;
            const combined = new Int16Array(totalLen);
            let offset = 0;
            for (const chunk of pcmChunks) {{
                combined.set(chunk, offset);
                offset += chunk.length;
            }}
            pcmChunks = [];

            // Convert Int16 PCM to base64
            const uint8 = new Uint8Array(combined.buffer);
            let binaryStr = '';
            for (let i = 0; i < uint8.length; i++) {{
                binaryStr += String.fromCharCode(uint8[i]);
            }}
            const base64 = btoa(binaryStr);

            if (ws && ws.readyState === WebSocket.OPEN) {{
                ws.send(JSON.stringify({{ type: 'audio', data: base64 }}));
            }}
        }} else {{
            // Start recording
            const ok = await startMic();
            if (!ok) return;

            isRecording = true;
            pcmChunks = [];
            setStatus('recording');
            btnRecord.textContent = '松开结束录音';
            btnRecord.classList.add('active');
            addMessage('candidate', '(录音中...)');
        }}
    }}

    function endInterview() {{
        if (ws && ws.readyState === WebSocket.OPEN) {{
            ws.send(JSON.stringify({{ type: 'end' }}));
        }}
    }}

    function cleanup() {{
        isRecording = false;
        stopMic();
        if (ws) {{
            try {{ ws.close(); }} catch(e) {{}}
            ws = null;
        }}
        btnRecord.classList.remove('active');
        btnRecord.textContent = '\\1F3A4 按住录音';
        audioIndicator.classList.remove('visible');
    }}
    </script>
    </body>
    </html>
    """

    st.components.v1.html(voice_component_html, height=520, scrolling=False)

    st.caption(f"WebSocket: ws://localhost:{ws_port}/ws/voice-interview/{{session_id}} | 首次使用需授权麦克风权限")


def render_simulation_tab():
    st.subheader("🎭 模拟面试")

    col1, col2 = st.columns(2)
    with col1:
        sim_position = st.text_input("岗位", placeholder="如: 前端开发", key="sim_position")
    with col2:
        sim_type = st.selectbox("面试类型", options=["技术面", "HR面", "群面"], key="sim_type")

    if st.button("🎭 开始模拟", type="primary", use_container_width=True):
        if not sim_position.strip():
            st.error("请填写岗位")
            return
        with st.spinner("准备模拟面试..."):
            response = interview_service.simulate_interview(sim_position, sim_type)
        st.divider()
        st.subheader("🎭 面试模拟")
        st.caption(f"模型: {response.model_used}")
        st.markdown(response.answer)


