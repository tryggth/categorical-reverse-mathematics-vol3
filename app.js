(async () => {
  const res = await fetch('data/network.json');
  const d = await res.json();
  const el = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  el('pdf-tbody').innerHTML = d.pdfs.map(p => `<tr><td><a href="${esc(p.href)}"><strong>${esc(p.label)}</strong></a></td><td>${esc(p.filename)}</td><td>${p.size_kb} KB</td><td>${esc(p.description)}</td></tr>`).join('');
  el('nodes-tbody').innerHTML = d.nodes.filter(n => n.is_core).map(n => `<tr><td><code>${esc(n.id)}</code></td><td>${esc(n.title)}</td><td>${esc(n.cohort)}</td><td><span class="badge b-${esc(n.stratum)}">${esc(n.stratum)}</span></td><td><span class="badge b-${esc(n.taint_status)}">${esc(n.taint_status)}</span></td><td><code>${esc((n.inhabitation_decls||[]).join(', ')||'—')}</code></td><td><code>${esc(n.spec_hash.slice(0,8))}</code></td></tr>`).join('');
  el('plan-tbody').innerHTML = d.work_items.map(w => `<tr><td>${w.seq_order}</td><td><code>${esc(w.slice_code)}</code></td><td>${esc(w.title)}</td><td><span class="badge b-${esc(w.status)}">${esc(w.status)}</span></td><td>${w.verified_deliverables}/${w.total_deliverables}</td><td>${esc(w.summary)}</td></tr>`).join('');
  el('guard-tbody').innerHTML = d.guardrails.map(g => `<tr><td><code>${esc(g.id)}</code></td><td><strong>${esc(g.title)}</strong></td><td>${esc(g.statement)}</td></tr>`).join('');
  const grids = (d.transversal_tomography && d.transversal_tomography.grids) || [];
  el('grid-wrap').innerHTML = grids.map(g => {
    const po = g.probes.map(p => p.id);
    const hdr = `<tr><th>Doctrine</th>${po.map(p => `<th>${esc(p)}</th>`).join('')}</tr>`;
    const rows = g.touchstones.map(t => { const sat = new Set(t.sat || []); return `<tr><td><strong>${esc(t.label)}</strong></td>${po.map(p => `<td>${sat.has(p)?'1':'0'}</td>`).join('')}</tr>`; }).join('');
    return `<p><strong>${esc(g.title)}</strong> — <code>unseparated_pairs=${g.unseparated_pairs}</code></p><table><thead>${hdr}</thead><tbody>${rows}</tbody></table>`;
  }).join('');
})();
