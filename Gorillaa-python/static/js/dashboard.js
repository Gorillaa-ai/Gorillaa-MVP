document.addEventListener('DOMContentLoaded', function() {
    loadDashboard();
    
    // Chat functionality
    const chatForm = document.getElementById('chat-form');
    const chatInput = document.getElementById('chat-input');
    const chatMessages = document.getElementById('chat-messages');
    const sendButton = document.getElementById('send-button');
    const loadingModal = new bootstrap.Modal(document.getElementById('loadingModal'));
    
    chatForm.addEventListener('submit', async function(e) {
        e.preventDefault();
        
        const message = chatInput.value.trim();
        if (!message) return;
        
        // Add user message to chat
        addMessageToChat('user', message);
        
        // Clear input and show loading
        chatInput.value = '';
        setLoading(true);
        
        try {
            const response = await fetch('/api/chat', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ message: message })
            });
            
            const data = await response.json();
            
            if (response.ok && data.success) {
                addMessageToChat('assistant', data.response);
                
                // Refresh dashboard if the action might have changed data
                if (shouldRefreshDashboard(message)) {
                    setTimeout(loadDashboard, 1000);
                }
            } else {
                addMessageToChat('assistant', `Error: ${data.error || 'Failed to process your request'}`);
            }
        } catch (error) {
            addMessageToChat('assistant', 'Sorry, I encountered a network error. Please try again.');
        } finally {
            setLoading(false);
        }
    });
    
    function addMessageToChat(role, content) {
        const messageDiv = document.createElement('div');
        messageDiv.className = `alert ${role === 'user' ? 'alert-primary' : 'alert-light'} m-3`;
        
        const icon = role === 'user' ? 'user' : 'bot';
        const label = role === 'user' ? 'You' : 'AI Assistant';
        
        messageDiv.innerHTML = `
            <i data-feather="${icon}"></i>
            <strong>${label}:</strong> ${formatMessage(content)}
        `;
        
        chatMessages.appendChild(messageDiv);
        
        // Re-render feather icons and scroll to bottom
        feather.replace();
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }
    
    function formatMessage(content) {
        // Convert markdown-like formatting to HTML
        return content
            .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
            .replace(/\*(.*?)\*/g, '<em>$1</em>')
            .replace(/\n/g, '<br>')
            .replace(/•/g, '&bull;');
    }
    
    function setLoading(loading) {
        sendButton.disabled = loading;
        chatInput.disabled = loading;
        
        if (loading) {
            loadingModal.show();
            sendButton.innerHTML = '<span class="spinner-border spinner-border-sm"></span>';
        } else {
            loadingModal.hide();
            sendButton.innerHTML = '<i data-feather="send"></i>';
            feather.replace();
        }
    }
    
    function shouldRefreshDashboard(message) {
        const keywords = ['create', 'add', 'send', 'schedule', 'campaign', 'contact', 'list', 'template'];
        return keywords.some(keyword => message.toLowerCase().includes(keyword));
    }
});

function showChatModal() {
    const modal = new bootstrap.Modal(document.getElementById('chatModal'));
    modal.show();
}

async function loadDashboard() {
    try {
        const response = await fetch('/dashboard-data');
        const data = await response.json();
        
        // Update statistics
        document.getElementById('total-campaigns').textContent = data.total_campaigns || 0;
        document.getElementById('total-templates').textContent = data.total_templates || 0;
        document.getElementById('total-contacts').textContent = data.total_contacts || 0;
        document.getElementById('total-lists').textContent = data.total_contact_lists || 0;
        
        // Update recent campaigns
        const recentCampaignsContainer = document.getElementById('recent-campaigns');
        if (data.recent_campaigns && data.recent_campaigns.length > 0) {
            recentCampaignsContainer.innerHTML = data.recent_campaigns.map(campaign => `
                <div class="d-flex justify-content-between align-items-center py-2 border-bottom">
                    <div>
                        <strong>${campaign.name}</strong>
                        <br>
                        <small class="text-muted">
                            Status: <span class="badge bg-${getStatusColor(campaign.status)}">${campaign.status}</span>
                            | Sent: ${campaign.sent_count} emails
                        </small>
                    </div>
                    <small class="text-muted">
                        ${new Date(campaign.created_at).toLocaleDateString()}
                    </small>
                </div>
            `).join('');
        } else {
            recentCampaignsContainer.innerHTML = `
                <div class="text-center py-4 text-muted">
                    <i data-feather="inbox" style="width: 48px; height: 48px;" class="mb-2"></i>
                    <p>No campaigns yet. Create your first campaign using the AI assistant or quick actions!</p>
                </div>
            `;
        }
        
        feather.replace();
    } catch (error) {
        console.error('Error loading dashboard:', error);
    }
}

function getStatusColor(status) {
    const colors = {
        'draft': 'secondary',
        'sending': 'primary',
        'sent': 'success',
        'failed': 'danger'
    };
    return colors[status] || 'secondary';
}