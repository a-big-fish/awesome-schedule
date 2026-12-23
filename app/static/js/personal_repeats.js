(() => {
  function init() {
    document.querySelectorAll('[data-repeat-enabled]').forEach(toggle => {
      // A cached shell serialises data-* markers from the live DOM but never its listeners,
      // so remember initialisation on the node itself.
      if (toggle.__repeatBound) return;
      toggle.__repeatBound = true;
      const fieldset = toggle.closest('fieldset');
      const days = fieldset.querySelector('.personal-repeat-days');
      const form = toggle.closest('form');
      const weekend = form.querySelector('.personal-weekend-option');
      const quickDates = form.querySelector('[data-quick-dates]');
      const update = () => {
        days.hidden = !toggle.checked;
        days.querySelectorAll('input').forEach(input => {input.disabled = !toggle.checked;});
        if (weekend) weekend.hidden = toggle.checked;
        // Repeat tasks keep both dates on the series start day, so date-range shortcuts do not apply.
        if (quickDates) quickDates.hidden = toggle.checked;
      };
      toggle.addEventListener('change', update); update();
    });
  }
  document.addEventListener('DOMContentLoaded', init);
  document.addEventListener('personal:navigated', init);
document.addEventListener('personal:event-dialog-rendered', init);
})();
