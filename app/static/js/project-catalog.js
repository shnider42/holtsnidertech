export const TYPE_LABELS = Object.freeze({games:'Games','catch-up':'Catch up',tools:'Tools',stories:'Stories & culture'});
export const SORTS = ['updated','newest','oldest','name','type'];
export const DEVICE_LABELS = Object.freeze({desktop:'Best on desktop',mobile:'Best on mobile',both:'Mobile & desktop'});
export function normalize(value) { return String(value ?? '').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase(); }
export function recordedDate(value) {
  if(typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const date = new Date(value+'T12:00:00Z');
  return !Number.isNaN(date.getTime()) && date.toISOString().slice(0,10)===value ? value : null;
}
export function selectProjects(projects, {query='',type='all',sort='updated',favoritesOnly=false,kind=''}={}, favorites=new Set()) {
  const tokens = normalize(query).trim().split(/\s+/).filter(Boolean);
  const selected = projects.filter(p => {
    if(type!=='all' && p.type!==type) return false;
    if(kind && p.subtype!==kind) return false;
    if(favoritesOnly && !favorites.has(p.id)) return false;
    const searchable=normalize([p.title,p.subtitle,p.description,p.updateSummary,p.id,p.type,TYPE_LABELS[p.type],p.subtype,p.url,...(p.aliases??[]),...(p.tags??[])].join(' '));
    return tokens.every(token=>searchable.includes(token));
  });
  const compare=(a,b)=>a < b ? -1 : a > b ? 1 : 0;
  const byName=(a,b)=>compare(normalize(a.title),normalize(b.title)) || compare(a.id,b.id);
  return selected.sort((a,b)=> {
    if(sort==='name') return byName(a,b);
    if(sort==='type') return compare(TYPE_LABELS[a.type],TYPE_LABELS[b.type]) || byName(a,b);
    if(sort==='updated') {
      const ua=recordedDate(a.updatedAt),ub=recordedDate(b.updatedAt);
      if(ua && ub) return compare(ub,ua) || byName(a,b);
      if(ua) return -1;
      if(ub) return 1;
    }
    const da=a.datePrecision==='unknown'?null:recordedDate(a.createdAt),db=b.datePrecision==='unknown'?null:recordedDate(b.createdAt);
    if(!da && !db) return byName(a,b);
    if(!da) return 1;
    if(!db) return -1;
    return (sort==='oldest'?compare(da,db):compare(db,da)) || byName(a,b);
  });
}
export function formatAddedDate(project) {
  if(!recordedDate(project.createdAt) || project.datePrecision==='unknown') return 'Date not recorded';
  const date=new Date(project.createdAt+'T12:00:00Z');
  if(Number.isNaN(date.getTime())) return 'Date not recorded';
  if(project.datePrecision==='month') return '~ '+new Intl.DateTimeFormat('en-US',{month:'short',year:'numeric',timeZone:'UTC'}).format(date);
  return new Intl.DateTimeFormat('en-US',{month:'short',day:'numeric',year:'numeric',timeZone:'UTC'}).format(date);
}
export function formatProjectDate(project) {
  if(recordedDate(project.updatedAt)) {
    return 'Updated '+formatAddedDate({createdAt:project.updatedAt,datePrecision:'day'});
  }
  const added = formatAddedDate(project);
  return added==='Date not recorded' ? added : 'Added '+added;
}
export function deviceLabel(project) {
  return DEVICE_LABELS[project.device?.best] || '';
}
export function projectLink(project) {
  const candidate=project.url || project.sourceUrl;
  if(!candidate) return null;
  try {const url=new URL(candidate);return url.protocol==='https:'?url.href:null;} catch{return null;}
}
export function validateCatalog(projects) {
  if(!Array.isArray(projects) || !projects.length) throw new Error('The project catalog is empty.');
  const ids=new Set();
  for(const p of projects) {
    if(!/^[a-z0-9-]+$/.test(p.id) || ids.has(p.id)) throw new Error('A project ID is missing or repeated.');
    ids.add(p.id);
    if(!p.title || !TYPE_LABELS[p.type] || !p.art) throw new Error('A project is missing its name, type, or artwork.');
    if(!projectLink(p)) throw new Error('A project has no valid HTTPS destination.');
    if(!['day','month','unknown'].includes(p.datePrecision)) throw new Error('A project has an invalid date precision.');
    if(p.datePrecision!=='unknown' && (!/^\d{4}-\d{2}-\d{2}$/.test(p.createdAt??'') || Number.isNaN(Date.parse(p.createdAt)))) throw new Error('A project has an invalid date.');
  }
  return projects;
}
