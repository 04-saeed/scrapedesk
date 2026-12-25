'use strict';

// Only pass a fresh draft to the editor. No saved headers follow a change of origin.
let connectorDraft = null;
const connectors = [
  {
    name: 'OpenStreetMap · nearby libraries',
    note: 'Library nodes within 500 m. One batch of up to 25. Credit © OpenStreetMap contributors and observe ODbL when sharing.',
    inputs: [['Latitude', '51.5074'], ['Longitude', '-0.1278']],
    build(lat, lon) {
      if (![lat, lon].every(x => /^-?\d{1,3}(\.\d{1,8})?$/.test(x)) ||
          Math.abs(Number(lat)) > 90 || Math.abs(Number(lon)) > 180)
        throw new Error('Use decimal latitude within ±90 and longitude within ±180.');
      return {
        start_url: 'https://overpass-api.de/api/interpreter',
        api_params: { data: '[out:json][timeout:15];node["amenity"="library"](around:500,' + lat + ',' + lon + ');out 25;' },
        api_item_path: 'elements', columns: { node_id: 'id', library: 'tags.name', latitude: 'lat', longitude: 'lon' },
      };
    },
  },
  {
    name: 'Wikipedia · article search',
    note: 'English Wikipedia titles and page IDs. Set USER_AGENT with your contact details before use. Check attribution and licensing before reuse.',
    inputs: [['Search terms', 'Solar energy']],
    build: term => ({
      start_url: 'https://en.wikipedia.org/w/api.php',
      api_params: { action: 'query', list: 'search', srsearch: term, srlimit: '10', format: 'json' },
      api_item_path: 'query.search', columns: { title: 'title', page_id: 'pageid' },
      api_pagination: 'cursor_path', api_page_param: 'sroffset', api_cursor_path: 'continue.sroffset',
    }),
  },
  {
    name: 'GitHub · public repositories',
    note: 'List public repositories for a GitHub account. Optional bearer token in the editor. Observe API quotas and repository licenses.',
    inputs: [['GitHub username', 'octocat']],
    build(user) {
      if (!/^[a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?$/i.test(user)) throw new Error('Enter a GitHub username without a URL.');
      return {
        start_url: 'https://api.github.com/users/' + user + '/repos',
        api_params: { per_page: '20' }, api_pagination: 'link_header',
        columns: { repository: 'full_name', website: 'html_url', stars: 'stargazers_count' },
      };
    },
  },
  {
    name: 'USGS · earthquakes today',
    note: 'Rolling 24-hour US government GeoJSON feed. One snapshot. Credit USGS and check event revisions before publication.',
    inputs: [],
    build: () => ({
      start_url: 'https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson',
      api_item_path: 'features', columns: { event_id: 'id', magnitude: 'properties.mag', place: 'properties.place' },
    }),
  },
  {
    name: 'Generic REST',
    note: 'Use an authorized JSON endpoint. Add keys only in the authentication editor. Check pricing and export rights first.',
    inputs: [['HTTPS endpoint', '']],
    build(address) {
      const url = new URL(address);
      if (url.protocol !== 'https:' || url.username || url.password || url.search || url.hash)
        throw new Error('Use an HTTPS address without credentials, parameters or fragments.');
      return { start_url: url.href, columns: { title: 'title' } };
    },
  },
];

async function connectorsPage() {
  const cards = connectors.map(source => {
    const controls = source.inputs.map(([, value]) => h('input', { required: true, maxlength: 500, value }));
    const error = h('p', { role: 'alert', class: 'bad' });
    return h('form', { class: 'sheet step-body', onsubmit(event) {
      event.preventDefault();
      try {
        const values = controls.map(node => node.value.trim());
        if (values.some(value => !value)) throw new Error('Fill in each field.');
        const { columns, ...settings } = source.build(...values);
        connectorDraft = { name: source.name, mode: 'api', max_pages: 1, delay: 3, ...settings,
          api_fields: Object.entries(columns).map(([name, path]) => ({ name, path })) };
        location.hash = '#/new';
      } catch (e) { error.textContent = e.message; }
    } }, h('h2', { text: source.name }), h('p', { text: source.note }),
    controls.map((node, i) => h('label', { class: 'labeled' }, h('span', { text: source.inputs[i][0] }), node)),
    error, h('button', { class: 'btn primary', type: 'submit', text: 'Review in editor' }));
  });
  view.replaceChildren(h('h1', { text: 'API connectors' }),
    h('p', { text: 'Start with one page. Review limits and permissions before sending. Opening the editor makes no provider request.' }),
    h('div', { class: 'grid' }, cards));
}
