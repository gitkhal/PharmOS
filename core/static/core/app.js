'use strict';
document.addEventListener('click', function (event) {
    const confirmButton = event.target.closest('[data-confirm]');
    if (confirmButton && !window.confirm(confirmButton.dataset.confirm)) event.preventDefault();
    if (event.target.closest('[data-print]')) window.print();
});
const selectAll = document.querySelector('[data-select-all]');
const choices = Array.from(document.querySelectorAll('input[name="products"]:not(:disabled)'));
const counter = document.querySelector('[data-selection-count]');
function updateSelection() {
    const count = choices.filter(item => item.checked).length;
    if (counter) counter.textContent = count + ' product' + (count === 1 ? '' : 's') + ' selected';
    if (selectAll) {
        selectAll.checked = choices.length > 0 && count === choices.length;
        selectAll.indeterminate = count > 0 && count < choices.length;
    }
}
if (selectAll) selectAll.addEventListener('change', () => {
    choices.forEach(item => { item.checked = selectAll.checked; });
    updateSelection();
});
choices.forEach(item => item.addEventListener('change', updateSelection));
updateSelection();
const chatPanel = document.getElementById('chat-panel');
const chatOpen = document.getElementById('chat-open');
const chatForm = document.getElementById('chat-form');
if (chatPanel && chatOpen && chatForm) {
    const log = document.getElementById('chat-log');
    function toggleChat(open) {
        chatPanel.hidden = !open;
        chatOpen.setAttribute('aria-expanded', String(open));
        if (open) chatForm.elements.message.focus();
    }
    chatOpen.addEventListener('click', () => toggleChat(chatPanel.hidden));
    document.getElementById('chat-close').addEventListener('click', () => toggleChat(false));
    function bubble(text, type, link) {
        const p = document.createElement('p'); p.className = type; p.textContent = text;
        if (link && link.startsWith('/') && !link.startsWith('//')) {
            const a = document.createElement('a'); a.href = link; a.textContent = 'Open in PharmOS';
            p.appendChild(document.createElement('br')); p.appendChild(a);
        }
        log.appendChild(p); log.scrollTop = log.scrollHeight;
    }
    chatForm.addEventListener('submit', async event => {
        event.preventDefault();
        log.querySelectorAll('button').forEach(btn => { btn.disabled = true; });
        const data = new FormData(chatForm);
        const button = chatForm.querySelector('button');
        bubble(data.get('message'), 'chat-user');
        chatForm.elements.message.value = ''; button.disabled = true;
        try {
            const response = await fetch(chatForm.action, {method:'POST',body:data});
            if (!response.ok || response.redirected) throw new Error('Request failed');
            const reply = await response.json();
            bubble(reply.reply, 'chat-reply', reply.link);
            if (reply.confirm) {
                const confirm = document.createElement('button');
                confirm.className = 'btn primary sm'; confirm.textContent = 'Run action';
                confirm.addEventListener('click', () => {
                    confirm.disabled = true; chatForm.elements.message.value = 'confirm'; chatForm.requestSubmit();
                }, {once:true});
                log.lastElementChild.appendChild(document.createElement('br'));
                log.lastElementChild.appendChild(confirm);
            }
        } catch (error) { bubble('Could not connect. Check the server or sign in again.', 'chat-reply'); }
        finally { button.disabled = false; chatForm.elements.message.focus(); }
    });
}
