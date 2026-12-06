"""Anomaly detection: flags irregularities with location, size, confidence and ranked probable causes."""
from core import *
import metrology as M, anomaly
from plugins import design


def run(a, v, m, p):
    cfg = M.settings(p)
    pr = p.get('process') or {}
    proc = dict(base=float(pr.get('base', 120)), step=float(pr.get('step', .05)), kv=float(pr.get('kv', 10)), layers=p.get('dose_layers') or [])
    if not (0 < proc['base'] < 1e5 and 0 <= proc['step'] <= 1 and 0 < proc['kv'] <= 200):
        fail('Process settings out of range.')
    d = dx = None
    if p.get('polys') and m['pixel']:
        q = dict(p, _ctx={})
        d = design.run(a, v, m, q)
        dx = q['_ctx']
        if p.get('ambiguous'):
            d['ambiguous'] = True
        ctx = dx
    else:
        ctx = M.analyse(a, v, m, cfg)
    ctx['raw'] = v
    flags, refs, notes = anomaly.detect(ctx, m, cfg, proc, d, dx)
    stats = [result(k, sum(1 for f in flags if f['type'] == k), 'flags') for k in dict.fromkeys(f['type'] for f in flags)]
    return result('Anomalies flagged', len(flags), 'flags', kind='anomalies', flags=flags, refs=refs, notes=notes, stats=stats, with_design=bool(d),
                  method='Rule-based screening of the segmented image' + (' and of its deviation from the aligned design' if d else '') +
                         '. Confidence is how far the measured signal exceeds its detection threshold, mapped to 0–1; it is not a calibrated probability. '
                         'Cause likelihoods are prior weights adjusted by the evidence listed for each cause and normalised per flag; causes without image evidence are marked as guesses.')
