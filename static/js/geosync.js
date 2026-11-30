/**
 * GeoSync Frontend Utilities
 */
document.addEventListener('DOMContentLoaded', () => {
  const sidebarToggle = document.getElementById('gsSidebarToggle');
  const sidebar = document.getElementById('gsSidebar');

  if (sidebarToggle && sidebar) {
    sidebarToggle.addEventListener('click', () => {
      sidebar.classList.toggle('show');
    });
  }

  // Enable Bootstrap tooltips if present
  if (typeof bootstrap !== 'undefined') {
    const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
    tooltipTriggerList.map((el) => new bootstrap.Tooltip(el));
  }
});
