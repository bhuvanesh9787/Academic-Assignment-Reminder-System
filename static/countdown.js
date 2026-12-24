function startCountdown() {
  const timers = document.querySelectorAll(".countdown[data-deadline]");

  timers.forEach((timer) => {
    const rawDeadline = timer.getAttribute("data-deadline");
    const deadlineMs = new Date(rawDeadline).getTime();
    if (Number.isNaN(deadlineMs)) {
      timer.textContent = "Deadline unavailable";
      return;
    }

    let intervalId = null;

    function updateCountdown() {
      const diff = deadlineMs - Date.now();

      if (diff <= 0) {
        timer.innerHTML =
          '<span class="badge bg-danger"><i class="bi bi-exclamation-octagon-fill me-1"></i>Overdue</span>';
        const card = timer.closest("[data-assignment-card]");
        if (card) {
          card.classList.add("border-danger");
        }
        if (intervalId !== null) {
          clearInterval(intervalId);
        }
        return;
      }

      const days = Math.floor(diff / (1000 * 60 * 60 * 24));
      const hours = Math.floor((diff % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60));
      const minutes = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
      const seconds = Math.floor((diff % (1000 * 60)) / 1000);

      const parts = [];
      if (days > 0) parts.push(`${days}d`);
      parts.push(`${hours}h`, `${minutes}m`, `${seconds}s`);

      const urgentClass = diff < 3600 * 1000 ? "text-warning" : "";
      timer.innerHTML = `<span class="${urgentClass}"><i class="bi bi-clock me-1"></i>${parts.join(" ")} left</span>`;
    }

    updateCountdown();
    intervalId = window.setInterval(updateCountdown, 1000);
  });
}

document.addEventListener("DOMContentLoaded", startCountdown);
