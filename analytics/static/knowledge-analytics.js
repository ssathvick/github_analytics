(() => {
  'use strict';
  const root = document.querySelector('[data-analytics-library]');
  if (!root || !root.dataset.csrf || !root.dataset.endpoint) return;
  const endpoint = new URL(root.dataset.endpoint, location.origin);
  if (endpoint.origin !== location.origin) return;

  async function send(article, event, helpful) {
    const body = new URLSearchParams({
      csrf: root.dataset.csrf, event_id: crypto.randomUUID(), event_name: event,
      article_id: article.dataset.articleId, version: article.dataset.version,
    });
    if (helpful !== undefined) body.set('helpful', helpful);
    let response;
    for (let attempt = 0; attempt < 2; attempt++) {
      try {
        response = await fetch(endpoint, {method: 'POST', body, credentials: 'same-origin'});
        break;
      } catch (error) {
        if (attempt === 1) throw error;
      }
    }
    if (!response.ok) throw new Error('Usage could not be recorded.');
    return response.json();
  }

  for (const article of root.querySelectorAll('[data-article-id][data-version]')) {
    let opened = false;
    function recordOpen() {
      if (opened) return;
      opened = true;
      send(article, 'guide_opened').catch(() => { opened = false; });
    }
    if (article.matches('details')) {
      article.addEventListener('toggle', () => { if (article.open) recordOpen(); });
      if (article.open) recordOpen();
    } else {
      recordOpen();
    }
    const buttons = Array.from(article.querySelectorAll('[data-helpful]'));
    for (const button of buttons) {
      button.addEventListener('click', async () => {
        for (const control of buttons) control.disabled = true;
        const status = article.querySelector('[data-feedback-status]');
        try {
          const result = await send(article, 'feedback_submitted', button.dataset.helpful);
          if (status) status.textContent = result.accepted ? 'Thank you. Feedback recorded.' : 'Feedback was already recorded for this version today.';
        } catch (error) {
          if (status) status.textContent = error.message;
          for (const control of buttons) control.disabled = false;
        }
      });
    }
  }
})();
