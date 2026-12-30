const badge = document.getElementById("status");
const names = { sqlite: "SQLite", mongodb: "MongoDB" };

fetch("/api/v1/status")
  .then((response) => response.json())
  .then(({ status, database }) => {
    badge.dataset.state = status;
    badge.textContent = status === "ok" ? `En línea · ${names[database]}` : `${names[database]} no responde`;
  })
  .catch(() => {
    badge.dataset.state = "error";
    badge.textContent = "La API no responde";
  });
