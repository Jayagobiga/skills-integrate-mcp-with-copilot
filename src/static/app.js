document.addEventListener("DOMContentLoaded", () => {
  const activitiesList = document.getElementById("activities-list");
  const activitySelect = document.getElementById("activity");
  const signupForm = document.getElementById("signup-form");
  const signupContainer = document.getElementById("signup-container");
  const messageDiv = document.getElementById("message");
  const accountToggle = document.getElementById("account-toggle");
  const accountOptions = document.getElementById("account-options");
  const loginOpenButton = document.getElementById("login-open-button");
  const logoutButton = document.getElementById("logout-button");
  const loginDialog = document.getElementById("login-dialog");
  const loginForm = document.getElementById("login-form");
  const loginError = document.getElementById("login-error");
  let isTeacher = false;

  function showMessage(text, className) {
    messageDiv.textContent = text;
    messageDiv.className = className;
    messageDiv.classList.remove("hidden");
    setTimeout(() => messageDiv.classList.add("hidden"), 5000);
  }

  function updateAccountControls() {
    signupContainer.hidden = !isTeacher;
    loginOpenButton.classList.toggle("hidden", isTeacher);
    logoutButton.classList.toggle("hidden", !isTeacher);
  }

  function appendTextElement(parent, tagName, text) {
    const element = document.createElement(tagName);
    element.textContent = text;
    parent.appendChild(element);
    return element;
  }

  function renderActivities(activities) {
    activitiesList.replaceChildren();
    activitySelect.replaceChildren(new Option("-- Select an activity --", ""));

    Object.entries(activities).forEach(([name, details]) => {
      const activityCard = document.createElement("div");
      activityCard.className = "activity-card";
      appendTextElement(activityCard, "h4", name);
      appendTextElement(activityCard, "p", details.description);
      const schedule = appendTextElement(activityCard, "p", "");
      const scheduleLabel = document.createElement("strong");
      scheduleLabel.textContent = "Schedule: ";
      schedule.append(scheduleLabel, document.createTextNode(details.schedule));

      const spotsLeft = details.max_participants - details.participants.length;
      const availability = appendTextElement(activityCard, "p", "");
      const availabilityLabel = document.createElement("strong");
      availabilityLabel.textContent = "Availability: ";
      availability.append(
        availabilityLabel,
        document.createTextNode(`${spotsLeft} spots left`)
      );

      const participantsContainer = document.createElement("div");
      participantsContainer.className = "participants-container";
      const participantsSection = document.createElement("div");
      participantsSection.className = "participants-section";
      appendTextElement(participantsSection, "h5", "Participants:");

      if (details.participants.length > 0) {
        const participantsList = document.createElement("ul");
        participantsList.className = "participants-list";
        details.participants.forEach((email) => {
          const participant = document.createElement("li");
          const participantEmail = document.createElement("span");
          participantEmail.className = "participant-email";
          participantEmail.textContent = email;
          participant.appendChild(participantEmail);

          if (isTeacher) {
            const deleteButton = document.createElement("button");
            deleteButton.className = "delete-btn";
            deleteButton.type = "button";
            deleteButton.textContent = "Remove";
            deleteButton.dataset.activity = name;
            deleteButton.dataset.email = email;
            deleteButton.addEventListener("click", handleUnregister);
            participant.appendChild(deleteButton);
          }

          participantsList.appendChild(participant);
        });
        participantsSection.appendChild(participantsList);
      } else {
        appendTextElement(participantsSection, "p", "No participants yet");
      }

      participantsContainer.appendChild(participantsSection);
      activityCard.appendChild(participantsContainer);
      activitiesList.appendChild(activityCard);

      activitySelect.add(new Option(name, name));
    });
  }

  async function fetchActivities() {
    const response = await fetch("/activities");
    if (!response.ok) {
      throw new Error("Failed to load activities");
    }
    renderActivities(await response.json());
  }

  async function refreshAuthSession() {
    const response = await fetch("/auth/session");
    if (!response.ok) {
      throw new Error("Failed to check teacher login");
    }
    const session = await response.json();
    isTeacher = session.authenticated;
    updateAccountControls();
  }

  async function initialize() {
    try {
      await refreshAuthSession();
      await fetchActivities();
    } catch (error) {
      activitiesList.textContent =
        "Failed to load activities. Please try again later.";
      console.error("Error initializing the app:", error);
    }
  }

  async function handleUnregister(event) {
    const button = event.currentTarget;
    const activity = button.dataset.activity;
    const email = button.dataset.email;

    try {
      const response = await fetch(
        `/activities/${encodeURIComponent(
          activity
        )}/unregister?email=${encodeURIComponent(email)}`,
        { method: "DELETE" }
      );
      const result = await response.json();

      if (!response.ok) {
        showMessage(result.detail || "An error occurred", "error");
        if (response.status === 401) {
          await initialize();
        }
        return;
      }

      showMessage(result.message, "success");
      await fetchActivities();
    } catch (error) {
      showMessage("Failed to unregister. Please try again.", "error");
      console.error("Error unregistering:", error);
    }
  }

  signupForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const email = document.getElementById("email").value;
    const activity = activitySelect.value;

    try {
      const response = await fetch(
        `/activities/${encodeURIComponent(
          activity
        )}/signup?email=${encodeURIComponent(email)}`,
        { method: "POST" }
      );
      const result = await response.json();

      if (!response.ok) {
        showMessage(result.detail || "An error occurred", "error");
        if (response.status === 401) {
          await initialize();
        }
        return;
      }

      showMessage(result.message, "success");
      signupForm.reset();
      await fetchActivities();
    } catch (error) {
      showMessage("Failed to sign up. Please try again.", "error");
      console.error("Error signing up:", error);
    }
  });

  accountToggle.addEventListener("click", () => {
    const isExpanded = accountToggle.getAttribute("aria-expanded") === "true";
    accountToggle.setAttribute("aria-expanded", String(!isExpanded));
    accountOptions.classList.toggle("hidden", isExpanded);
  });

  loginOpenButton.addEventListener("click", () => {
    accountOptions.classList.add("hidden");
    accountToggle.setAttribute("aria-expanded", "false");
    loginError.classList.add("hidden");
    loginDialog.showModal();
  });

  document.getElementById("login-cancel-button").addEventListener("click", () => {
    loginDialog.close();
  });

  loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    loginError.classList.add("hidden");

    try {
      const response = await fetch("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: document.getElementById("teacher-username").value,
          password: document.getElementById("teacher-password").value,
        }),
      });
      const result = await response.json();

      if (!response.ok) {
        loginError.textContent = result.detail || "Unable to log in";
        loginError.classList.remove("hidden");
        return;
      }

      loginForm.reset();
      loginDialog.close();
      await initialize();
    } catch (error) {
      loginError.textContent = "Failed to log in. Please try again.";
      loginError.classList.remove("hidden");
      console.error("Error logging in:", error);
    }
  });

  logoutButton.addEventListener("click", async () => {
    try {
      const response = await fetch("/auth/logout", { method: "POST" });
      if (!response.ok) {
        throw new Error("Failed to log out");
      }
      isTeacher = false;
      updateAccountControls();
      accountOptions.classList.add("hidden");
      accountToggle.setAttribute("aria-expanded", "false");
      await fetchActivities();
      showMessage("Logged out", "success");
    } catch (error) {
      showMessage("Failed to log out. Please try again.", "error");
      console.error("Error logging out:", error);
    }
  });

  initialize();
});
