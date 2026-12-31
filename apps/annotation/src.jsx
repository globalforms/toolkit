import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { EditableBox } from './EditableBox';
import './style.css';

async function readResponse(response) {
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}

async function validate(json) {
  return readResponse(await fetch('/api/validate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: json,
  }));
}

function labelsByRegion(fields) {
  const labels = new Map();
  for (const field of Object.values(fields)) {
    for (const region of field.regions) labels.set(region, field.label);
    for (const [option, region] of Object.entries(field.options)) {
      labels.set(region, `${field.label} · ${option}`);
    }
  }
  return labels;
}

function App() {
  const [page, setPage] = useState(null);
  const [spec, setSpec] = useState(null);
  const [selected, setSelected] = useState(null);
  const [zoom, setZoom] = useState(100);
  const [evidenceVisible, setEvidenceVisible] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    fetch('/api/incident').then(readResponse).then(({ page, spec }) => {
      setPage(page);
      setSpec(spec);
    }).catch(error => setError(error.message));
  }, []);

  function updateBox(id, { x, y, width, height }) {
    setSpec(current => ({
      ...current,
      regions: {
        ...current.regions,
        [id]: { ...current.regions[id], bbox: [x, y, width, height] },
      },
    }));
    setNotice('');
  }

  async function runFileAction(action) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await action();
    } catch (error) {
      setError(error.message);
    } finally {
      setBusy(false);
    }
  }

  function importSpec(event) {
    const file = event.target.files[0];
    event.target.value = '';
    if (!file) return;
    void runFileAction(async () => {
      const imported = await validate(await file.text());
      setSpec(imported);
      setSelected(null);
      setNotice('FormSpec opened.');
    });
  }

  function exportSpec() {
    void runFileAction(async () => {
      const validated = await validate(JSON.stringify(spec));
      const blob = new Blob([JSON.stringify(validated, null, 2) + '\n'], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'incident-candidate.json';
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      setNotice('FormSpec exported.');
    });
  }

  const labels = spec && labelsByRegion(spec.fields);
  return <main>
    <header>
      <h1>Incident annotation</h1>
      {spec && <span>{spec.schemaVersion} · Page {page.number}</span>}
    </header>
    {error && <p role="alert">{error}</p>}
    {spec ? <>
      <div className="toolbar">
        <label>Open FormSpec <input type="file" accept=".json,application/json" onChange={importSpec} disabled={busy}/></label>
        <button onClick={exportSpec} disabled={busy}>Export FormSpec</button>
        <label>Zoom <select value={zoom} onChange={event => setZoom(Number(event.target.value))}>
          {[75, 100, 150, 200].map(level => <option key={level} value={level}>{level}%</option>)}
        </select></label>
        <label><input type="checkbox" checked={evidenceVisible} onChange={event => setEvidenceVisible(event.target.checked)}/> Show evidence</label>
        <span role="status">{notice}</span>
      </div>
      <p>Select an answer region to move or resize it. Dashed boxes mark source evidence.</p>
      <div className="workspace">
        <div className="viewport">
          <div className="source-page" style={{ width: `${page.width * zoom / 100}px`, aspectRatio: page.width / page.height }}>
            <img src="/incident-page.png" alt="Full incident form, page 1" draggable={false}/>
            <div className="overlay" aria-label="Source evidence" hidden={!evidenceVisible}>
              {Object.entries(spec.evidence).map(([id, { bbox: [x, y, width, height] }]) =>
                <div key={id} className="evidence" style={{
                  left: `${x / page.width * 100}%`,
                  top: `${y / page.height * 100}%`,
                  width: `${width / page.width * 100}%`,
                  height: `${height / page.height * 100}%`,
                }}/>
              )}
            </div>
            <div className="overlay" aria-label="Answer regions">
              {Object.entries(spec.regions).map(([id, { bbox: [x, y, width, height] }]) =>
                <EditableBox key={id} region={{ label: labels.get(id) ?? id, bbox: { x, y, width, height } }}
                  page={page} rotation={0} active={selected === id} status=""
                  select={() => setSelected(id)} change={bbox => updateBox(id, bbox)}/>
              )}
            </div>
          </div>
        </div>
        <aside aria-label="Region list">
          <h2>Answer regions</h2>
          {Object.keys(spec.regions).map(id => <button key={id} type="button" aria-pressed={selected === id}
            onClick={() => setSelected(id)}>{labels.get(id) ?? id}</button>)}
          {selected && <p>{spec.regions[selected].bbox.map(value => value.toFixed(2)).join(', ')} pt</p>}
        </aside>
      </div>
    </> : !error && <p role="status">Loading incident fixture…</p>}
  </main>;
}

createRoot(document.getElementById('root')).render(<App/>);
