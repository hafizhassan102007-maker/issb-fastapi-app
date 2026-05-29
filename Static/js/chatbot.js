document.addEventListener('DOMContentLoaded', () => {
    const widget = document.createElement('div');
    widget.className = 'chatbot-widget';
    widget.innerHTML = `
        <div id="chatbot-btn" class="chatbot-button"><i class="fas fa-robot"></i></div>
        <div id="chatbot-window" class="chatbot-window" style="display: none;">
            <div class="chatbot-header"><span>ISSB Assistant</span><span id="close-chat" style="cursor:pointer">&times;</span></div>
            <div id="chatbot-msgs" class="chatbot-messages"></div>
            <div class="chatbot-input-area">
                <input type="text" id="chatbot-input" placeholder="Type a message...">
                <button id="chatbot-send" style="background:#16a34a; color:white; border:none; padding:5px 10px; border-radius:4px; cursor:pointer">Send</button>
            </div>
        </div>
    `;
    document.body.appendChild(widget);

    const btn = document.getElementById('chatbot-btn');
    const windowEl = document.getElementById('chatbot-window');
    const closeBtn = document.getElementById('close-chat');
    const input = document.getElementById('chatbot-input');
    const sendBtn = document.getElementById('chatbot-send');
    const msgs = document.getElementById('chatbot-msgs');

    btn.onclick = () => windowEl.style.display = windowEl.style.display === 'none' ? 'flex' : 'none';
    closeBtn.onclick = () => windowEl.style.display = 'none';

    const addMessage = (text, type) => {
        const div = document.createElement('div');
        div.className = `message ${type}-msg`;
        div.textContent = text;
        msgs.appendChild(div);
        msgs.scrollTop = msgs.scrollHeight;
    };

    const sendMessage = async () => {
        const text = input.value.trim();
        if (!text) return;
        
        addMessage(text, 'user');
        input.value = '';
        sendBtn.disabled = true;
        sendBtn.style.opacity = '0.5';

        // Add a temporary loading message
        const loadingDiv = document.createElement('div');
        loadingDiv.className = 'message bot-msg';
        loadingDiv.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Assistant is thinking...';
        msgs.appendChild(loadingDiv);
        msgs.scrollTop = msgs.scrollHeight;

        try {
            const res = await fetch('/api/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message: text })
            });
            
            // Remove the loading indicator
            if (loadingDiv.parentNode) loadingDiv.parentNode.removeChild(loadingDiv);

            const data = await res.json();
            if (res.ok && data.response) {
                addMessage(data.response, 'bot');
            } else {
                const errorMsg = data.error || "Could not reach AI.";
                addMessage(`Error: ${errorMsg}`, 'bot');
            }
        } catch (e) {
            if (loadingDiv.parentNode) loadingDiv.parentNode.removeChild(loadingDiv);
            addMessage("Network error.", 'bot');
        } finally {
            sendBtn.disabled = false;
            sendBtn.style.opacity = '1';
        }
    };

    sendBtn.onclick = sendMessage;
    input.onkeypress = (e) => { if(e.key === 'Enter') sendMessage(); };
});