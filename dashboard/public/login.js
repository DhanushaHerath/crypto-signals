const form = document.getElementById("form");
const pin = document.getElementById("pin");
const message = document.getElementById("message");

form.onsubmit = async (event) => {
  event.preventDefault();
  message.textContent = "";
  try {
    const response = await fetch("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pin: pin.value }),
    });
    if (response.ok) {
      location.replace("/");
      return;
    }
    const data = await response.json().catch(() => ({}));
    message.textContent = data.error || `Login failed (${response.status})`;
  } catch {
    message.textContent = "Could not reach the server.";
  }
  pin.value = "";
  pin.focus();
};
