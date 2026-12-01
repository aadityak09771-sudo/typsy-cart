
const contactForm = document.getElementById("contact-form");
const formStatus = document.getElementById("form-status");

contactForm.addEventListener("submit", function (event) {
    event.preventDefault();

    if (!contactForm.reportValidity()) return;

    const data = new FormData(contactForm);

    const subject = `Tipsy Cart enquiry: ${data.get("subject")}`;
    const body = [
        `Name: ${data.get("name")}`,
        `Email: ${data.get("email")}`,
        `Topic: ${data.get("subject")}`,
        "",
        "Message:",
        data.get("message")
    ].join("\n");

    const mailto = `mailto:hello@tipsycart.in?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;

    formStatus.textContent =
        "Opening your default email app addressed to hello@tipsycart.in. Please send the email from your mail client.";

    window.location.href = mailto;
});
