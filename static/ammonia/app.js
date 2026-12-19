/* Passaic River Water Watch: ammonia page map.
   The sampled pipes and their readings come from the page itself, which
   build.py writes from data/ammonia-2026.json. The other outfalls load
   live from NJDEP in the visitor's browser. */
(function () {
  'use strict';

  var MS4_URL = 'https://mapsdep.nj.gov/arcgis/rest/services/Applications/MS4_Map/MapServer/5/query';
  var BOX = [-74.135, 40.818, -74.108, 40.842];   // both banks, about half a mile around the pipes

  var css = getComputedStyle(document.documentElement);
  var tok = function (n) { return css.getPropertyValue(n).trim(); };
  var SEQ = ['--seq0', '--seq1', '--seq2', '--seq3', '--seq4'].map(tok);
  var PAPER = tok('--paper');
  var $ = function (id) { return document.getElementById(id); };
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var dShort = function (iso) { return +iso.slice(8, 10) + ' ' + MONTHS[+iso.slice(5, 7) - 1]; };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  // same steps as the grid: 0 is the lightest shade, 6 ppm and over the darkest
  function shade(v) { return v > 0 ? Math.min(4, Math.ceil(v / 6 * 4)) : 0; }

  var data = JSON.parse($('amData').textContent);
  var sampled = {};
  data.outfalls.forEach(function (o) { sampled[o.outfall_id] = true; });

  var map = L.map('map', { scrollWheelZoom: false });
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; OpenStreetMap contributors' }).addTo(map);
  var others = L.layerGroup().addTo(map);

  var bounds = [];
  // outfalls are listed north to south; a pipe within 40 m of the one above it takes its label on the left
  data.outfalls.forEach(function (o, i) {
    var prev = data.outfalls[i - 1];
    var close = prev && Math.abs(prev.lat - o.lat) * 111000 < 40 && Math.abs(prev.lon - o.lon) * 84000 < 40;
    var rs = data.readings.filter(function (r) { return r.short_id === o.short_id; })
      .sort(function (a, b) { return a.date < b.date ? -1 : 1; });
    var last = rs.length ? rs[rs.length - 1] : null;
    var fill = last ? SEQ[shade(last.ammonia_ppm)] : PAPER;
    var html = '<b>' + esc(o.short_id) + ', ' + esc(o.site_label) + '</b><br>NJDEP outfall ' + esc(o.outfall_id) +
      '<br>' + esc(o.material) + ' pipe, ' + esc(o.municipality) + '<br>' +
      rs.map(function (r) { return dShort(r.date) + ', ' + esc(r.time) + ': ' + r.ammonia_ppm + ' ' + esc(data.unit); }).join('<br>');
    L.marker([o.lat, o.lon], { icon: L.divIcon({ className: '', iconSize: [16, 16],
      html: '<div class="stn-mark" style="width:16px;height:16px;background:' + fill + '"></div>' }) })
      .bindPopup(html)
      .bindTooltip(esc(o.short_id), { permanent: true, direction: close ? 'left' : 'right', offset: [close ? -8 : 8, 0], className: 'am-label' })
      .addTo(map);
    bounds.push([o.lat, o.lon]);
  });
  map.fitBounds(bounds, { padding: [60, 60], maxZoom: 17 });

  var chip = document.createElement('span');
  chip.textContent = 'Other stormwater outfalls: loading';
  $('status').appendChild(chip);

  var q = '?f=geojson&where=1%3D1&geometry=' + BOX.join(',') + '&geometryType=esriGeometryEnvelope&inSR=4326&outSR=4326' +
    '&spatialRel=esriSpatialRelIntersects&returnGeometry=true&outFields=OUTFALL_ID,MUNICIPALITY,ROADNAME,OUTFALLTYPE,PIPEMATERIAL';
  fetch(MS4_URL + q).then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then(function (j) {
    if (!j.features) throw new Error('no features');
    var n = 0;
    j.features.forEach(function (f) {
      var p = f.properties || {}, c = f.geometry && f.geometry.coordinates;
      if (!c || sampled[p.OUTFALL_ID]) return;
      var id = String(p.OUTFALL_ID || '').replace(/^.*O00/, '');
      L.circleMarker([c[1], c[0]], { radius: 4, color: PAPER, weight: 1, fillColor: tok('--ms4'), fillOpacity: 1 })
        .bindPopup('<b>Stormwater outfall ' + esc(id) + '</b><br>' + esc(p.MUNICIPALITY || '') +
          (p.ROADNAME ? ', ' + esc(p.ROADNAME) : '') + (p.PIPEMATERIAL ? '<br>' + esc(p.PIPEMATERIAL) + ' pipe' : '') + '<br>Not sampled')
        .addTo(others);
      n++;
    });
    chip.textContent = 'Other stormwater outfalls: ' + n + ' mapped by NJDEP nearby';
  }).catch(function () {
    chip.textContent = 'Other stormwater outfalls: could not load from NJDEP';
    chip.classList.add('err');
  });
})();
