const messagesElement = document.getElementById("messages");
const form = document.getElementById("chat-form");
const input = document.getElementById("message-input");
const sendButton = document.getElementById("send-button");
const statusElement = document.getElementById("status");

function renderMessages(messages) {
    messagesElement.replaceChildren();

    if (messages.length === 0) {
        const empty = document.createElement("p");
        empty.className = "empty-message";
        empty.textContent = "Send a message to start chatting.";
        messagesElement.appendChild(empty);
        return;
    }

    for (const message of messages) {
        const element = document.createElement("div");
        element.className = `message ${message.role}`;
        element.textContent = message.content;
        messagesElement.appendChild(element);
    }

    messagesElement.scrollTop = messagesElement.scrollHeight;
}

async function loadMessages() {
    const response = await fetch(window.CHAT_ENDPOINTS.messages);

    if (!response.ok) {
        throw new Error("Could not load conversation history.");
    }

    const data = await response.json();
    renderMessages(data.messages);
}

form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const message = input.value.trim();

    if (!message) {
        return;
    }

    sendButton.disabled = true;
    sendButton.textContent = "Thinking...";
    statusElement.textContent = "";

    try {
        const response = await fetch(window.CHAT_ENDPOINTS.chat, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({ message })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Something went wrong.");
        }

        input.value = "";
        await loadMessages();
    } catch (error) {
        statusElement.textContent = error.message;
    } finally {
        sendButton.disabled = false;
        sendButton.textContent = "Send";
        input.focus();
    }
});

loadMessages().catch((error) => {
    statusElement.textContent = error.message;
});
