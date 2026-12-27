// Browser edition engine. Python (Pyodide) runs in this worker and holds the unmodified Nanoveris Studio server.
// The page sends requests as messages and gets the answers back, so no image leaves the visitor's computer.
const PYODIDE = '__PYODIDE_URL__';
// Downloaded in this order so the loading bar can move; sizes in MB are only used to scale that bar.
const GROUPS = [
  [['numpy'], 3],
  [['scipy'], 13],
  [['opencv-python'], 10],
  [['scikit-image', 'pillow'], 13],
  [['scikit-learn'], 5],
  [['h5py', 'fastapi', 'pyparsing', 'fonttools', 'charset-normalizer'], 5],
];
const RUNTIME_MB = 13;
const TOTAL_MB = RUNTIME_MB + GROUPS.reduce((s, g) => s + g[1], 0);

let py = null;
let callPy = null;
let chain = Promise.resolve();
const say = (m, transfer) => self.postMessage(m, transfer || []);

// A browser compiles each library on another thread and must then wake this worker. WebKit's Linux build sometimes does
// not (seen in one start out of three or four), and the start then waits until something else happens to wake the
// worker, which took from 20 seconds to more than four minutes. A timer that does nothing wakes it five times a second.
// It runs only while the engine is starting or answering, so an idle tab stays idle.
let pulse = 0, inFlight = 0;
function working(on) {
  inFlight = Math.max(0, inFlight + (on ? 1 : -1));
  if (inFlight && !pulse) pulse = setInterval(() => {}, 200);
  else if (!inFlight && pulse) { clearInterval(pulse); pulse = 0; }
}

async function boot(engine) {
  const began = Date.now();
  let done = 0;
  const stage = (text) => say({ type: 'progress', text, fraction: 0.7 * done / TOTAL_MB });
  stage('Downloading the Python runtime');
  let loadPyodide;
  try {
    ({ loadPyodide } = await import(PYODIDE + 'pyodide.mjs'));
  } catch (e) {
    // Reported apart from other failures so the page can try another way of starting this worker.
    say({ type: 'failed', stage: 'runtime', text: String((e && e.message) || e) });
    return;
  }
  // networkx lists matplotlib as a dependency but nothing here draws with it: skip its 9 MB.
  const lock = await (await fetch(PYODIDE + 'pyodide-lock.json')).json();
  if (lock.packages && lock.packages.networkx) lock.packages.networkx.depends = lock.packages.networkx.depends.filter((n) => n !== 'matplotlib' && n !== 'setuptools');
  py = await loadPyodide({ indexURL: PYODIDE, lockFileContents: JSON.stringify(lock), packageBaseUrl: PYODIDE });
  done += RUNTIME_MB;
  for (const [names, mb] of GROUPS) {
    stage('Downloading numerical libraries: ' + names[0]);
    await py.loadPackage(names, { messageCallback: () => {}, errorCallback: (m) => say({ type: 'log', text: String(m) }) });
    done += mb;
  }
  const downloaded = Date.now();
  say({ type: 'progress', text: 'Unpacking Nanoveris Studio', fraction: 0.71 });
  py.unpackArchive(engine, 'zip', { extractDir: '/app' });
  const libraries = py.runPython('import site\nsite.getsitepackages()[0]');
  for (const name of py.FS.readdir('/app/wheels')) {
    if (!name.endsWith('.whl')) continue;
    py.unpackArchive(py.FS.readFile('/app/wheels/' + name), 'wheel', { extractDir: libraries });
    py.FS.unlink('/app/wheels/' + name);
  }
  // Importing the libraries is the slow part of starting, so it is done in steps the loading bar can show.
  const steps = [
    ['Starting numerical libraries', 0.74, 'import numpy, scipy.ndimage, scipy.signal, scipy.optimize'],
    ['Starting image libraries', 0.80, 'import cv2, tifffile, skimage.measure, skimage.segmentation, skimage.filters'],
    ['Starting learning and file libraries', 0.87, 'import sklearn.ensemble, sklearn.decomposition, h5py, ezdxf, reportlab.platypus'],
    ['Starting the measurement tools', 0.93, 'import sys\nsys.path.insert(0, "/app")\nimport bridge'],
  ];
  for (const [text, fraction, code] of steps) {
    say({ type: 'progress', text, fraction });
    await new Promise((r) => setTimeout(r, 0));          // let the message leave before Python blocks this thread
    py.runPython(code);
  }
  const info = JSON.parse(py.runPython('import json\njson.dumps(bridge.start("/app/backend", "/data"))'));
  callPy = py.runPython('bridge.call');
  info.download_s = (downloaded - began) / 1000;
  info.start_s = (Date.now() - downloaded) / 1000;
  say({ type: 'ready', info });
}

async function call(m) {
  const headers = py.toPy(m.headers || {});
  const body = m.body ? py.toPy(new Uint8Array(m.body)) : undefined;
  let out;
  try {
    out = await callPy(m.method, m.path, m.query || '', headers, body === undefined ? null : body);
    const [status, answer, bytes] = out.toJs({ dict_converter: Object.fromEntries });
    const buffer = bytes.buffer.byteLength === bytes.byteLength ? bytes.buffer : bytes.slice().buffer;
    say({ type: 'reply', id: m.id, status, headers: answer, body: buffer }, [buffer]);
  } catch (e) {
    const text = new TextEncoder().encode(JSON.stringify({ detail: 'The analysis engine stopped on this request: ' + String((e && e.message) || e).split('\n').filter(Boolean).slice(-1)[0] }));
    say({ type: 'reply', id: m.id, status: 500, headers: { 'content-type': 'application/json' }, body: text.buffer }, [text.buffer]);
  } finally {
    if (out && out.destroy) out.destroy();
    if (headers && headers.destroy) headers.destroy();
    if (body && body.destroy) body.destroy();
  }
}

self.onmessage = (ev) => {
  const m = ev.data;
  if (m.type === 'boot') {
    working(true);
    boot(m.engine).catch((e) => say({ type: 'failed', text: String((e && e.message) || e) })).then(() => working(false));
  } else if (m.type === 'call') {
    working(true);
    chain = chain.then(() => call(m)).then(() => working(false), () => working(false));   // one request at a time: Python has a single thread
  }
};

// Tells the page this script was allowed to run; it then sends the engine files.
say({ type: 'hello' });
