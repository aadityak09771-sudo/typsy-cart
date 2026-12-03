const contactForm = document.getElementById("contact-form");
const formStatus = document.getElementById("form-status");
const submitBtn = document.getElementById("contact-submit-btn");

if (contactForm) {
    contactForm.addEventListener("submit", async function (event) {
        event.preventDefault();

        if (!contactForm.reportValidity()) return;

        const data = new FormData(contactForm);
        const csrfInput = contactForm.querySelector('input[name="csrfmiddlewaretoken"]');
        const csrfToken = csrfInput ? csrfInput.value : "";

        formStatus.className = "";
        formStatus.textContent = "Sending your message to TipsyCart support...";
        if (submitBtn) {
            submitBtn.disabled = true;
        }

        try {
            const response = await fetch(contactForm.getAttribute("action") || "/contact/", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": csrfToken,
                    "X-Requested-With": "XMLHttpRequest",
                },
                body: JSON.stringify({
                    name: data.get("name"),
                    email: data.get("email"),
                    subject: data.get("subject"),
                    message: data.get("message"),
                    website: data.get("website") || "",
                }),
            });

            const result = await response.json();
            if (response.ok && result.success) {
                formStatus.className = "is-success";
                formStatus.textContent = result.message || "Your message has been sent to our support team.";
                contactForm.reset();
            } else {
                formStatus.className = "is-error";
                formStatus.textContent = result.error || "Unable to send your message right now. Please try again.";
            }
        } catch (err) {
            formStatus.className = "is-error";
            formStatus.textContent = "Network error while sending your message. Please try again.";
        } finally {
            if (submitBtn) {
                submitBtn.disabled = false;
            }
        }
    });
}
