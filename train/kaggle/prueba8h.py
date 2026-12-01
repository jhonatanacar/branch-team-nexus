# ---- TEAM NEXUS · prueba larga (~8 h) de reproducibilidad, sin envíos a Kaggle.
# run_prueba8h.sh pega este archivo DESPUÉS de train/modelo.py (por eso usa Net, predict, etc. sin importarlos).
# Parte A (~50 min): validación temporal (val = 16–30 jun) guardando el score de CADA época de cada semilla, para
#   medir con las mismas corridas el score con épocas fijas (como el notebook) y con la mejor época por semilla
#   (como pipeline.py, que dio el 0.393 de v4). Si la diferencia sale ~0.007, queda explicado el 0.3861 vs 0.3930.
# Parte B (resto, hasta PRESUPUESTO_H): entrenamiento final de v4 con todo train repetido varias veces:
#   corrida 0 = semillas 0–4 (las mismas de v4 y del notebook) → ruido de la GPU entre corridas iguales;
#   corridas 1.. = semillas 5–9, 10–14, … → ruido por semillas. Guarda la predicción del test de cada corrida.
#   Mañana: si la predicción de los pesos v4 (models/) queda tan cerca del CSV del notebook como dos corridas
#   entre sí, el notebook reproduce v4 sin gastar un envío.
import glob, json, os, time
import numpy as np, pandas as pd, torch, torch.nn.functional as F

T0 = time.time()
MAX_CORRIDAS = 99
PRESUPUESTO_H = 7.6   # no empieza una corrida nueva si no termina antes de esto (Kaggle corta a las 12 h)
SEEDS = [0, 1, 2, 3, 4]
CONFIGS = {"Gg": {"w": 160, "enc": 2, "wd": 0.001, "anchor": "gfs"}, "Igr": {"w": 128, "enc": 1, "wd": 0.0001, "anchor": "gfs", "rep": 3}, "Hg": {"w": 192, "enc": 2, "wd": 0.001, "anchor": "gfs"}, "I": {"w": 128, "enc": 1, "wd": 0.0001}, "Ggr": {"w": 160, "enc": 2, "wd": 0.001, "anchor": "gfs", "rep": 3}}
EPOCHS = {"Gg": 15, "Igr": 14, "Hg": 12, "I": 21, "Ggr": 12}
LR, BS, EPOCHS_PLAN = 2e-3, 32, 25
# referencias para comparar en el log
REF_NOTEBOOK_V2 = {"Gg": 0.3799, "Igr": 0.3707, "Hg": 0.3753, "I": 0.3622, "Ggr": 0.3736, "ensamble": 0.3861}
REF_PIPELINE_V4 = {"Gg": 0.3865, "Igr": 0.3791, "Hg": 0.3841, "I": 0.3648, "Ggr": 0.3804, "ensamble": 0.3930}
if os.environ.get('PRUEBA_HUMO') == '1':   # solo para probar el código en local (CPU, minutos)
    CONFIGS = {k: CONFIGS[k] for k in ('Igr', 'I')}; SEEDS = [0]; EPOCHS = {'Igr': 2, 'I': 2}; EPOCHS_PLAN = 3
    PRESUPUESTO_H, MAX_CORRIDAS = 99, 2
OUT = '/kaggle/working' if os.path.isdir('/kaggle/working') else os.environ.get('OUT', '.')
os.makedirs(f'{OUT}/models', exist_ok=True)
horas = lambda: (time.time() - T0) / 3600
log = lambda *a: print(f'[{horas():5.2f} h]', *a, flush=True)

dev = 'cuda' if torch.cuda.is_available() else 'cpu'
log('dispositivo:', dev, '· torch', torch.__version__)


def find(name):
    hits = glob.glob(f'/kaggle/input/**/{name}', recursive=True) + glob.glob(f'../data/{name}') + glob.glob(f'data/{name}')
    assert hits, f'No encuentro {name}'
    return hits[0]


tr, te, st = np.load(find('train.npz')), np.load(find('test.npz')), dict(np.load(find('static.npz')))
Xtr, Ytr, ttr = tr['X'], tr['Y'], tr['times'].astype(str)
Xte, tte = te['X'], te['times'].astype(str)
Wtr, Wte = windows(Xtr, ttr), windows(Xte, tte)
log('train', Xtr.shape, '· test', Xte.shape)


def train_one(cfg, seed, idx, stats, epochs, al_final_de_epoca=None):
    """Igual que el notebook (train/submission_notebook.ipynb); el gancho por época solo predice (no toca el RNG)."""
    torch.manual_seed(seed); np.random.seed(seed)
    anc = cfg.get('anchor', 'clim'); m = Net(stats, cfg['w'], cfg['enc'], anc, cfg.get('dec', 1)).to(dev)
    idx = np.concatenate([idx] + [idx[ttr[idx] >= '2024060100']] * (cfg.get('rep', 1) - 1))
    opt = torch.optim.AdamW(m.parameters(), lr=LR, weight_decay=cfg['wd'])
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=LR, total_steps=EPOCHS_PLAN * int(np.ceil(len(idx) / BS)))
    tt = lambda v: torch.tensor(v, dtype=torch.float32, device=dev)
    Btr, ASD = base(stats, Xtr, ttr, anc), tt(anom_sd(stats, anc))
    for ep in range(epochs):
        m.train(); np.random.shuffle(idx)
        for s in range(0, len(idx), BS):
            b = idx[s:s + BS]
            x = tt((Wtr[b] - stats['mu_x']) / stats['sd_x']); h = torch.tensor(hour(ttr[b]), device=dev).float()
            loss = F.mse_loss(m(x, h), tt(Ytr[b] - Btr[b]) / ASD)
            opt.zero_grad(); loss.backward(); opt.step(); sched.step()
        if al_final_de_epoca: al_final_de_epoca(ep + 1, m)
    return m.eval()


# ---------------- Parte A: validación, score por época
val = ttr >= '2024061600'; trn, vi = np.where(~val)[0], np.where(val)[0]
st_trn = make_stats(Xtr[~val], Ytr[~val], ttr[~val], st)
clim_rmse = np.sqrt(((st_trn['clim'][hour(ttr[vi])] - Ytr[vi]) ** 2).mean((0, 1, 2)))
rmse = lambda P: np.sqrt(((P - Ytr[vi]) ** 2).mean((0, 1, 2)))
score = lambda P: float(1 - (rmse(P) / clim_rmse).mean())
resA, fijas_cfg, mejores_cfg = {}, [], []
for c in CONFIGS:
    fijas, mejores, eps, curvas = [], [], [], []
    for s in SEEDS:
        hist = []
        train_one(CONFIGS[c], s, trn, st_trn, EPOCHS_PLAN, lambda ep, m: hist.append(predict([[m]], st_trn, Wtr[vi], ttr[vi])))
        sc = [score(p) for p in hist]; b = int(np.argmax(sc))
        fijas.append(hist[EPOCHS[c] - 1]); mejores.append(hist[b]); eps.append(b + 1); curvas.append([round(v, 4) for v in sc])
        del hist
    pf, pm = np.mean(fijas, 0), np.mean(mejores, 0)
    fijas_cfg.append(pf); mejores_cfg.append(pm)
    resA[c] = dict(fija=round(score(pf), 4), mejor=round(score(pm), 4), epocas_mejor=eps, epoca_fija=EPOCHS[c], curvas=curvas)
    log(f'RESULTADO A config {c}: épocas fijas {score(pf):.4f} (notebook v2 {REF_NOTEBOOK_V2[c]}) · '
        f'mejor época por semilla {score(pm):.4f} (pipeline v4 {REF_PIPELINE_V4[c]}) · mejores épocas {eps}')
ef, em = score(np.mean(fijas_cfg, 0)), score(np.mean(mejores_cfg, 0))
resA['ensamble'] = dict(fija=round(ef, 4), mejor=round(em, 4))
log(f'RESULTADO A ensamble: épocas fijas {ef:.4f} (notebook v2 0.3861) · mejor época {em:.4f} (pipeline v4 0.3930) · '
    f'diferencia {em - ef:+.4f}')
json.dump(resA, open(f'{OUT}/resultado_A.json', 'w'), indent=1)
del fijas_cfg, mejores_cfg

# ---------------- Parte B: entrenamiento final repetido
st_all = make_stats(Xtr, Ytr, ttr, st)
np.savez(f'{OUT}/models/stats.npz', **st_all)
sample = pd.read_csv(find('sample_submission.csv'))
parts = sample['id'].str.split('_', expand=True)
ti = parts[0].map({k: i for i, k in enumerate(tte)}).values.astype(int)
rr, cc = parts[1].astype(int).values, parts[2].astype(int).values


def escribir_csv(P, path):
    sub = pd.DataFrame({'id': sample['id']})
    for k, v in enumerate(VARS): sub[v] = P[ti, rr, cc, k].round(3)
    assert len(sub) == len(sample) and not sub[VARS].isna().any().any()
    assert 200 < sub['T'].min() and sub['T'].max() < 320 and sub['RH'].between(0, 100).all()
    sub.to_csv(path, index=False)


dist = lambda A, B: np.sqrt(((A - B) ** 2).mean((0, 1, 2)))   # RMSE por variable entre dos predicciones del test
preds, durs, r = [], [], 0
log(f'Parte B: empieza (presupuesto {PRESUPUESTO_H} h)')
while True:
    est = np.median(durs) / 3600 if durs else 0
    if r >= MAX_CORRIDAS or (r > 0 and horas() + est > PRESUPUESTO_H): break
    seeds = [len(SEEDS) * r + k for k in range(len(SEEDS))]; t1 = time.time(); grupos = []
    for c in CONFIGS:
        g = []
        for s in seeds:
            m = train_one(CONFIGS[c], s, np.arange(len(Xtr)), st_all, EPOCHS[c]); g.append(m)
            if r == 0: torch.save(m.state_dict(), f'{OUT}/models/{c}_s{s}.pt')
        grupos.append(g)
    P = predict(grupos, st_all, Wte, tte); np.save(f'{OUT}/pred_r{r}.npy', P.astype(np.float32)); preds.append(P)
    if r == 0:
        escribir_csv(P, f'{OUT}/submission_r0.csv')
        json.dump(dict(configs=CONFIGS, seeds=seeds, epochs=EPOCHS), open(f'{OUT}/models/config.json', 'w'), indent=1)
    durs.append(time.time() - t1)
    d0 = dist(P, preds[0]).round(4) if r else None
    log(f'RESULTADO B corrida {r}: semillas {seeds} · {durs[-1] / 60:.0f} min' + (f' · RMSE vs corrida 0 {dict(zip(VARS, d0))}' if r else ''))
    del grupos; torch.cuda.empty_cache(); r += 1

# ---------------- Resumen
n = len(preds); resB = dict(corridas=n, minutos=[round(d / 60, 1) for d in durs])
if n > 1:
    pares = [dist(preds[i], preds[j]) for i in range(n) for j in range(i + 1, n)]
    resB['rmse_entre_corridas_media'] = dict(zip(VARS, np.mean(pares, 0).round(4).tolist()))
    resB['rmse_entre_corridas_max'] = dict(zip(VARS, np.max(pares, 0).round(4).tolist()))
    prom = np.mean(preds, 0); prom[..., 0] = prom[..., 0].clip(0, 100)
    escribir_csv(prom, f'{OUT}/submission_promedio.csv')
    resB['rmse_vs_promedio'] = [dict(zip(VARS, dist(p, prom).round(4).tolist())) for p in preds]
    log('RESULTADO B ruido entre corridas (RMSE medio por variable):', resB['rmse_entre_corridas_media'])
json.dump(dict(A=resA, B=resB, horas=round(horas(), 2)), open(f'{OUT}/resumen_prueba8h.json', 'w'), indent=1)
log(f'RESULTADO fin: {n} corridas finales en {horas():.2f} h')
