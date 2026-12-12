document.addEventListener("DOMContentLoaded", function () {
  var menuToggle = document.getElementById("menuToggle");
  var sidebar = document.getElementById("sidebar");
  if (menuToggle && sidebar) {
    menuToggle.addEventListener("click", function () {
      sidebar.classList.toggle("sidebar-open");
    });
    document.addEventListener("click", function (event) {
      if (sidebar.classList.contains("sidebar-open") &&
          !sidebar.contains(event.target) && !menuToggle.contains(event.target)) {
        sidebar.classList.remove("sidebar-open");
      }
    });
  }

  document.querySelectorAll(".flash-close").forEach(function (button) {
    button.addEventListener("click", function () {
      button.closest(".flash").remove();
    });
  });

  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });

  var chartCanvas = document.getElementById("applicationChart");
  var chartDataElement = document.getElementById("chart-data");
  if (chartCanvas && chartDataElement) {
    var chart = JSON.parse(chartDataElement.textContent);
    var context = chartCanvas.getContext("2d");
    var values = chart.values;
    var colors = ["#f3bb76", "#43b994", "#ee7e8d"];
    var total = values.reduce(function (sum, value) { return sum + value; }, 0);
    var start = -Math.PI / 2;
    context.lineWidth = 19;
    context.lineCap = "round";
    if (!total) {
      context.beginPath();
      context.arc(95, 95, 69, 0, Math.PI * 2);
      context.strokeStyle = "#edf0f5";
      context.stroke();
    } else {
      values.forEach(function (value, index) {
        if (!value) return;
        var end = start + (value / total) * Math.PI * 2;
        context.beginPath();
        context.arc(95, 95, 69, start + 0.035, end - 0.035);
        context.strokeStyle = colors[index];
        context.stroke();
        start = end;
      });
    }
  }
});
