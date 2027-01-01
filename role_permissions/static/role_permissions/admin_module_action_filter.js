(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    var moduleSelect = document.getElementById("id_module");
    var actionSelect = document.getElementById("id_action");
    if (!moduleSelect || !actionSelect) {
      return;
    }

    var rawMap = actionSelect.getAttribute("data-action-module-map");
    if (!rawMap) {
      return;
    }

    var actionModuleMap;
    try {
      actionModuleMap = JSON.parse(rawMap);
    } catch (e) {
      return;
    }

    var allOptions = Array.prototype.slice.call(actionSelect.options).map(function (opt) {
      return { value: opt.value, text: opt.text };
    });

    function filterActions() {
      var selectedModule = moduleSelect.value;
      var currentAction = actionSelect.value;
      actionSelect.innerHTML = "";

      allOptions.forEach(function (optData) {
        if (!optData.value || !selectedModule || actionModuleMap[optData.value] === selectedModule) {
          var option = document.createElement("option");
          option.value = optData.value;
          option.text = optData.text;
          if (optData.value === currentAction) {
            option.selected = true;
          }
          actionSelect.appendChild(option);
        }
      });
    }

    moduleSelect.addEventListener("change", filterActions);
    if (moduleSelect.value) {
      filterActions();
    }
  });
})();
