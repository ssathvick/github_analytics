// Destination links are supplied by the receiving gateway. The underlying
// portal still checks the signed-in user's permission to open a record.
const payload = document.getElementById('dashboard-data');
const links = payload ? JSON.parse(payload.textContent).dashboard_links || {} : {};
const defaults = {
  overview: '/registration/workspace',
  intake: '/registration/',
  review: '/registration/workspace',
  knowledge: '/registration/knowledge',
  'knowledge:editorial_status': '/registration/knowledge/admin',
};
export function markRecords(href) {
  const url = new URL(href, window.location.origin);
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password) {
    return '/registration/analytics?view=details';
  }
  url.searchParams.set('_nsipa_records', '1');
  return url.href;
}
export function recordsUrl(service, metric='', category='', personal=false) {
  if (personal && service === 'beneficiary'
      && ['my_registration_status', 'my_application_status'].includes(metric)) {
    return markRecords('/registration/');
  }
  if (personal && service === 'beneficiary') {
    return markRecords(links['beneficiary:self_service'] || '/registration/');
  }
  const key = service + ':' + metric;
  const target = links[key + ':' + category] || links[key] || links[service] || defaults[key] || defaults[service];
  return target ? markRecords(target) : '/registration/analytics?view=details';
}
