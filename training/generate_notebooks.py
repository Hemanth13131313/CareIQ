"""Generates 4 valid, zero-fabricated-output Colab/Kaggle Jupyter notebooks in training/notebooks/."""

from __future__ import annotations

import json
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent / "notebooks"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def md(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": text.splitlines(keepends=True)}


def code(src: str) -> dict:
    return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": src.splitlines(keepends=True)}


def save_nb(filename: str, cells: list[dict], title: str) -> None:
    nb = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.12"},
            "careiq_title": title,
        },
        "cells": cells,
    }
    p = OUT_DIR / filename
    p.write_text(json.dumps(nb, indent=2), encoding="utf-8")
    # Validate round-trip JSON
    parsed = json.loads(p.read_text(encoding="utf-8"))
    assert parsed["nbformat"] == 4 and len(parsed["cells"]) >= 4
    print(f"[OK] {p} ({len(parsed['cells'])} cells)")


def main() -> None:
    # 1. Track B — CTGAN Ablation (UCI id=45)
    save_nb(
        "01_track_b_ctgan_ablation_colab.ipynb",
        [
            md("# CareIQ Track B — Reproducible CTGAN Ablation (Google Colab / Kaggle)\n\n"
               "**Dataset:** Official UCI Heart Disease (`id=45`, `CC BY 4.0`, 4 hospital cohorts: `n=920` raw, `918` unique after dedup).  \n"
               "**Integrity Rule:** Split FIRST (Leave-One-Hospital-Out). Fit `CTGANSynthesizer` **strictly on training folds**. "
               "NEVER generate synthetic validation or test records.\n\n"
               "*Academic research ablation only — NOT clinically validated.*"),
            code("# Install pinned-compatible deps in Colab (CPU or GPU)\n!pip install -q ctgan==0.10.2 torch scikit-learn pandas numpy joblib ucimlrepo"),
            code("import io, zipfile, urllib.request\nimport numpy as np, pandas as pd\nfrom ctgan import CTGAN\nfrom sklearn.impute import SimpleImputer\nfrom sklearn.preprocessing import StandardScaler\nfrom sklearn.linear_model import LogisticRegression\nfrom sklearn.metrics import roc_auc_score, average_precision_score, f1_score, brier_score_loss\n\nFEATURES = ['age','sex','cp','trestbps','chol','fbs','restecg','thalach','exang','oldpeak','slope','ca','thal']\nURL = 'https://archive.ics.uci.edu/static/public/45/heart+disease.zip'\nraw = urllib.request.urlopen(URL).read()\nfiles = {'cleveland':'processed.cleveland.data','hungarian':'processed.hungarian.data','switzerland':'processed.switzerland.data','va_long_beach':'processed.va.data'}\nframes = []\nwith zipfile.ZipFile(io.BytesIO(raw)) as zf:\n    for h, fn in files.items():\n        df = pd.read_csv(io.BytesIO(zf.read(fn)), header=None, names=FEATURES+['target'], na_values=['?','-9'])\n        df['target'] = (df['target'] > 0).astype(int)\n        df['hospital'] = h\n        frames.append(df)\ndata = pd.concat(frames, ignore_index=True)\n# Clean physiologically impossible zeros (Switzerland 123/123 chol==0, VA 49 chol==0 & 1 trestbps==0)\ndata.loc[data['chol'] == 0, 'chol'] = np.nan\ndata.loc[data['trestbps'] == 0, 'trestbps'] = np.nan\ndata = data.drop_duplicates(subset=FEATURES).reset_index(drop=True)\nprint('Unique multi-cohort shape:', data.shape)"),
            code("# Leave-One-Hospital-Out (LOHO) comparison: none vs class_weight='balanced' vs train-only CTGAN\nresults = {k: [] for k in ['none', 'class_weight_balanced', 'ctgan_train_only']}\nfor held in files:\n    tr = data[data['hospital'] != held].copy()\n    te = data[data['hospital'] == held].copy()\n    imp = SimpleImputer(strategy='median')\n    Xtr = pd.DataFrame(imp.fit_transform(tr[FEATURES]), columns=FEATURES)\n    Xte = pd.DataFrame(imp.transform(te[FEATURES]), columns=FEATURES)\n    ytr, yte = tr['target'].values, te['target'].values\n\n    for mode in ['none', 'class_weight_balanced']:\n        sc = StandardScaler()\n        clf = LogisticRegression(C=0.5, max_iter=2000, class_weight=('balanced' if mode=='class_weight_balanced' else None), random_state=42)\n        clf.fit(sc.fit_transform(Xtr), ytr)\n        p = clf.predict_proba(sc.transform(Xte))[:, 1]\n        results[mode].append((held, roc_auc_score(yte, p), average_precision_score(yte, p), f1_score(yte, p>=0.5), brier_score_loss(yte, p)))\n\n    # Fit CTGAN strictly on training data to balance minority class ONLY\n    train_df = Xtr.copy(); train_df['target'] = ytr\n    ctgan = CTGAN(epochs=150, batch_size=100, verbose=False)\n    ctgan.set_random_state(42)\n    ctgan.fit(train_df, discrete_columns=['sex','cp','fbs','restecg','exang','slope','ca','thal','target'])\n    need = abs(int((ytr==1).sum() - (ytr==0).sum()))\n    min_cls = 0 if (ytr==0).sum() < (ytr==1).sum() else 1\n    syn = ctgan.sample(max(need * 3, 200))\n    syn_min = syn[syn['target'] == min_cls].head(need)\n    Xaug = pd.concat([Xtr, syn_min[FEATURES]], ignore_index=True)\n    yaug = np.concatenate([ytr, syn_min['target'].values])\n    sc = StandardScaler()\n    clf = LogisticRegression(C=0.5, max_iter=2000, random_state=42)\n    clf.fit(sc.fit_transform(Xaug), yaug)\n    p = clf.predict_proba(sc.transform(Xte))[:, 1]\n    results['ctgan_train_only'].append((held, roc_auc_score(yte, p), average_precision_score(yte, p), f1_score(yte, p>=0.5), brier_score_loss(yte, p)))\n\nfor k, rows in results.items():\n    print(k, 'mean AUC/PR/F1/Brier:', np.round(np.mean([[r[1],r[2],r[3],r[4]] for r in rows], axis=0), 4))"),
            md("## Export & Integration Note\nOnly promote a CTGAN-augmented artifact into CareIQ `models/` if mean LOHO AUC, F1, **and** Brier all beat the unaugmented `models/heart_disease_v2_multicohort.joblib` baseline. Otherwise report the negative result honestly."),
        ],
        "CareIQ Track B CTGAN Ablation",
    )

    # 2. Track A — DNA Regulatory Promoter Classification
    save_nb(
        "02_track_a_dna_promoter_kmer_cnn_colab.ipynb",
        [
            md("# CareIQ Track A — Regulatory DNA Sequence Classification (Colab / Kaggle)\n\n"
               "**Important Scientific Distinction:** `human_nontata_promoters` (`genomic_benchmarks`, Apache-2.0, `36,131` seqs, `251 bp`) "
               "classifies **regulatory promoter vs background DNA** — **NOT** pathogenic mutation diagnosis!\n"
               "**Leakage Control:** Deduplicate exact sequences **and reverse complements** across train/test before training."),
            code("!pip install -q genomic-benchmarks torch scikit-learn numpy pandas"),
            code("import numpy as np\nfrom collections import Counter\nfrom genomic_benchmarks.dataset_getters.pytorch_datasets import HumanNontataPromoters\nfrom sklearn.feature_extraction.text import TfidfVectorizer\nfrom sklearn.linear_model import LogisticRegression\nfrom sklearn.metrics import roc_auc_score, f1_score, average_precision_score\n\nRC = str.maketrans('ACGTN', 'TGCAN')\ndef revcomp(s: str) -> str:\n    return s.upper().translate(RC)[::-1]\n\ntrain_ds = HumanNontataPromoters(split='train', version=0)\ntest_ds = HumanNontataPromoters(split='test', version=0)\ntrain_seqs = [(str(s).upper(), int(y)) for s, y in train_ds]\ntest_seqs = [(str(s).upper(), int(y)) for s, y in test_ds]\n\n# Remove any exact or reverse-complement overlap from test\ntrain_canon = {min(s, revcomp(s)) for s, _ in train_seqs}\ntest_clean = [(s, y) for s, y in test_seqs if min(s, revcomp(s)) not in train_canon]\nprint(f'Train={len(train_seqs)}, Test raw={len(test_seqs)}, Test leak-free={len(test_clean)}')"),
            code("# Baseline 1: k-mer (k=4,5) TF-IDF + L2 LogisticRegression (CPU-feasible)\nXtr_txt = [' '.join(s[i:i+4] for i in range(len(s)-3)) for s, _ in train_seqs]\nytr = np.array([y for _, y in train_seqs])\nXte_txt = [' '.join(s[i:i+4] for i in range(len(s)-3)) for s, _ in test_clean]\nyte = np.array([y for _, y in test_clean])\n\nvec = TfidfVectorizer(max_features=2000, token_pattern=r'[ACGTN]{4}')\nclf = LogisticRegression(max_iter=1000, random_state=42)\nclf.fit(vec.fit_transform(Xtr_txt), ytr)\nprobs = clf.predict_proba(vec.transform(Xte_txt))[:, 1]\nprint('k-mer LogReg -> AUC:', round(roc_auc_score(yte, probs), 4), 'PR-AUC:', round(average_precision_score(yte, probs), 4), 'F1:', round(f1_score(yte, probs>=0.5), 4))"),
            code("# Candidate 2: Lightweight PyTorch 1D-CNN on one-hot DNA (251x4)\nimport torch, torch.nn as nn\nfrom torch.utils.data import TensorDataset, DataLoader\n\nMAP = {'A':0,'C':1,'G':2,'T':3}\ndef one_hot(seqs, L=251):\n    arr = np.zeros((len(seqs), 4, L), dtype=np.float32)\n    for idx, (s, _) in enumerate(seqs):\n        for pos, ch in enumerate(s[:L]):\n            if ch in MAP: arr[idx, MAP[ch], pos] = 1.0\n    return arr\n\ndevice = 'cuda' if torch.cuda.is_available() else 'cpu'\nXtr_t = torch.from_numpy(one_hot(train_seqs))\nytr_t = torch.from_numpy(ytr.astype(np.float32))\nXte_t = torch.from_numpy(one_hot(test_clean))\n\nmodel = nn.Sequential(\n    nn.Conv1d(4, 32, kernel_size=7, padding=3), nn.ReLU(), nn.MaxPool1d(2),\n    nn.Conv1d(32, 64, kernel_size=5, padding=2), nn.ReLU(), nn.AdaptiveMaxPool1d(1),\n    nn.Flatten(), nn.Dropout(0.3), nn.Linear(64, 1)\n).to(device)\nopt = torch.optim.AdamW(model.parameters(), lr=1e-3)\nloss_fn = nn.BCEWithLogitsLoss()\nloader = DataLoader(TensorDataset(Xtr_t, ytr_t), batch_size=128, shuffle=True)\nfor ep in range(8):\n    model.train()\n    for xb, yb in loader:\n        xb, yb = xb.to(device), yb.to(device)\n        opt.zero_grad(); loss = loss_fn(model(xb).squeeze(1), yb); loss.backward(); opt.step()\n    print(f'Epoch {ep+1} loss={loss.item():.4f}')\nmodel.eval()\nwith torch.no_grad():\n    p_cnn = torch.sigmoid(model(Xte_t.to(device)).squeeze(1)).cpu().numpy()\nprint('1D-CNN -> AUC:', round(roc_auc_score(yte, p_cnn), 4), 'F1:', round(f1_score(yte, p_cnn>=0.5), 4))\ntorch.save(model.state_dict(), 'dna_promoter_cnn_v1.pt')"),
            md("## Integration Note\nNever register this artifact as a pathogenic mutation detector. Label explicitly as *Regulatory Promoter Sequence Research Demo (`human_nontata_promoters`, Apache-2.0)*."),
        ],
        "CareIQ Track A DNA Promoter Research",
    )

    # 3. Track C — Breast Cancer Histopathology (BreaKHis)
    save_nb(
        "03_track_c_breast_histopathology_breakhis_colab.ipynb",
        [
            md("# CareIQ Track C — Breast Histopathology Classification (`BreaKHis`, Colab / Kaggle GPU)\n\n"
               "**Modality Integrity:** Matches original PDF p. 38 *Histopathological Computer Vision* (`BreaKHis`, 7,909 RGB PNG `700×460`, 82 patients). "
               "Do **NOT** substitute tabular UCI `id=17` or ultrasound `BreastMNIST`.\n"
               "**Leakage Rule:** **STRICT patient-ID-grouped split (`GroupShuffleSplit` on slide patient ID)** — never random patch splitting!"),
            code("!pip install -q torch torchvision scikit-learn pillow pandas numpy"),
            code("# Upload or mount your legitimately obtained BreaKHis_v1 archive (UFPR VRI / CC BY 4.0 mirror)\n# Expected layout: BreaKHis_v1/histology_slides/breast/{benign,malignant}/SOB/*/<patient_id>/<mag>/*.png\nimport re\nfrom pathlib import Path\nimport pandas as pd\nfrom sklearn.model_selection import GroupShuffleSplit\n\nDATA_ROOT = Path('/content/BreaKHis_v1/histology_slides/breast')  # adjust to your mounted path\nassert DATA_ROOT.exists(), 'Download BreaKHis legally from UFPR VRI before running.'\nrows = []\nfor png in DATA_ROOT.rglob('*.png'):\n    label = 1 if 'malignant' in png.parts else 0\n    # Patient ID embedded in filename e.g. SOB_M_DC-14-10926-40-001.png\n    m = re.search(r'SOB_[BM]_[A-Z]+-(\\d+-\\d+)', png.name)\n    pid = m.group(1) if m else png.parent.parent.name\n    rows.append({'path': str(png), 'label': label, 'patient_id': pid})\ndf = pd.DataFrame(rows)\ngss = GroupShuffleSplit(n_splits=1, test_size=0.30, random_state=42)\ntr_i, te_i = next(gss.split(df, df['label'], groups=df['patient_id']))\ntrain_df, test_df = df.iloc[tr_i].reset_index(drop=True), df.iloc[te_i].reset_index(drop=True)\nassert set(train_df['patient_id']).isdisjoint(set(test_df['patient_id'])), 'PATIENT LEAKAGE DETECTED'\nprint('Train imgs/patients:', len(train_df), train_df['patient_id'].nunique(), '| Test:', len(test_df), test_df['patient_id'].nunique())"),
            code("import torch, torch.nn as nn\nfrom torch.utils.data import Dataset, DataLoader\nfrom torchvision import models, transforms\nfrom PIL import Image\nfrom sklearn.metrics import roc_auc_score, f1_score, recall_score\n\nclass SlideDS(Dataset):\n    def __init__(self, frame, tfm): self.df, self.tfm = frame, tfm\n    def __len__(self): return len(self.df)\n    def __getitem__(self, i):\n        r = self.df.iloc[i]\n        return self.tfm(Image.open(r['path']).convert('RGB')), torch.tensor(r['label'], dtype=torch.float32), r['patient_id']\n\ntf_tr = transforms.Compose([transforms.Resize((224,224)), transforms.RandomHorizontalFlip(), transforms.ToTensor(), transforms.Normalize([0.485,0.456,0.406],[0.229,0.224,0.225])])\ntf_te = transforms.Compose([transforms.Resize((224,224)), transforms.ToTensor(), transforms.Normalize([0.485,0.456,0.406],[0.229,0.224,0.225])])\n\ndevice = 'cuda' if torch.cuda.is_available() else 'cpu'\nmodel = models.densenet121(weights=models.DenseNet121_Weights.DEFAULT)\nmodel.classifier = nn.Linear(model.classifier.in_features, 1)\nmodel.to(device)\nopt = torch.optim.AdamW(model.parameters(), lr=1e-4)\nloss_fn = nn.BCEWithLogitsLoss()\ntrain_ld = DataLoader(SlideDS(train_df, tf_tr), batch_size=32, shuffle=True, num_workers=2)\ntest_ld = DataLoader(SlideDS(test_df, tf_te), batch_size=32, shuffle=False, num_workers=2)\n\nfor ep in range(5):\n    model.train()\n    for x, y, _ in train_ld:\n        x, y = x.to(device), y.to(device)\n        opt.zero_grad(); loss = loss_fn(model(x).squeeze(1), y); loss.backward(); opt.step()\n    print(f'Epoch {ep+1} loss={loss.item():.4f}')\n\nmodel.eval(); probs, ys, pids = [], [], []\nwith torch.no_grad():\n    for x, y, pid in test_ld:\n        probs.extend(torch.sigmoid(model(x.to(device)).squeeze(1)).cpu().numpy())\n        ys.extend(y.numpy()); pids.extend(pid)\neval_df = pd.DataFrame({'patient_id': pids, 'y': ys, 'prob': probs})\npat_df = eval_df.groupby('patient_id').agg({'y':'max', 'prob':'mean'})\nprint('Patient-level AUC:', round(roc_auc_score(pat_df['y'], pat_df['prob']), 4), 'Sens:', round(recall_score(pat_df['y'], pat_df['prob']>=0.5), 4), 'F1:', round(f1_score(pat_df['y'], pat_df['prob']>=0.5), 4))\ntorch.save(model.state_dict(), 'breakhis_densenet121_patient_split.pt')"),
            md("## Export & Licensing Note\nRecord exact patient-split seed, magnification breakdown (40×/100×/200×/400×), and cite Spanhol et al. (UFPR BreaKHis). Never deploy for clinical pathology diagnosis."),
        ],
        "CareIQ Track C Breast Histopathology BreaKHis",
    )

    # 4. Track D — Alzheimer's Longitudinal (OASIS-2 DUA-gated)
    save_nb(
        "04_track_d_alzheimers_oasis2_longitudinal_colab.ipynb",
        [
            md("# CareIQ Track D — Longitudinal Alzheimer's Conversion/Progression (`OASIS-2`, DUA Required)\n\n"
               "**CRITICAL AUTHORIZATION GATE:** You **must** personally register and accept the **OASIS Data Use Agreement** "
               "at [oasisbrains.org](https://sites.wustl.edu/oasisbrains/) / NITRC before loading data. Do NOT bypass DUAs.\n"
               "**Scientific Boundary:** Uses longitudinal `OASIS-2` (`150` subjects, `373` sessions, `14` converters). "
               "Cross-sectional `OASIS-1` cannot model progression."),
            code("!pip install -q scikit-learn pandas numpy"),
            code("from pathlib import Path\nimport numpy as np, pandas as pd\nfrom sklearn.model_selection import GroupKFold\nfrom sklearn.impute import SimpleImputer\nfrom sklearn.preprocessing import StandardScaler\nfrom sklearn.pipeline import Pipeline\nfrom sklearn.linear_model import LogisticRegression\nfrom sklearn.metrics import roc_auc_score, average_precision_score, f1_score\n\n# Place your authorized oasis_longitudinal.csv locally / in Colab Drive (NEVER commit to Git!)\nCSV_PATH = Path('/content/oasis_longitudinal.csv')\nassert CSV_PATH.exists(), 'Obtain oasis_longitudinal.csv legitimately via approved OASIS-2 DUA.'\ndf = pd.read_csv(CSV_PATH)\n# Target: baseline-visit features predicting eventual conversion/dementia (Group != 'Nondemented')\nbase = df.sort_values(['Subject ID', 'Visit']).groupby('Subject ID').first().reset_index()\nbase['y_eventual_dementia'] = (base['Group'] != 'Nondemented').astype(int)\nfeats = ['Age', 'EDUC', 'SES', 'MMSE', 'eTIV', 'nWBV', 'ASF']\nX, y, groups = base[feats].values, base['y_eventual_dementia'].values, base['Subject ID'].values\nprint('Subjects:', len(base), 'Converted/Demented:', int(y.sum()))"),
            code("# Strict subject-grouped CV (no same-subject leakage across splits!)\ngkf = GroupKFold(n_splits=5)\noof = np.zeros(len(y))\nfor tr, te in gkf.split(X, y, groups):\n    pipe = Pipeline([('imp', SimpleImputer(strategy='median')), ('sc', StandardScaler()), ('clf', LogisticRegression(class_weight='balanced', max_iter=1000, random_state=42))])\n    pipe.fit(X[tr], y[tr])\n    oof[te] = pipe.predict_proba(X[te])[:, 1]\nprint('Baseline Longitudinal Subject-Grouped CV -> AUC:', round(roc_auc_score(y, oof), 4), 'PR-AUC:', round(average_precision_score(y, oof), 4), 'F1:', round(f1_score(y, oof>=0.5), 4))"),
            md("## Honest Interpretation\nWith only `14` `Nondemented → Demented` converters in `OASIS-2`, converter-only prediction carries wide uncertainty. "
               "For full multi-site progression modeling, apply legitimately for **OASIS-3** or **ADNI** via LONI IDA and never redistribute restricted patient data."),
        ],
        "CareIQ Track D Alzheimer's OASIS-2 Longitudinal",
    )


if __name__ == "__main__":
    main()
