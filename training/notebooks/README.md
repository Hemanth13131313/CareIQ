# CareIQ External Research Notebooks — **UNEXECUTED TEMPLATES**

> **IMPORTANT STATUS NOTICE:** All four Jupyter notebooks in this directory are **UNEXECUTED, reproducible external training templates** prepared for **Google Colab or Kaggle Notebooks**. **None of these four research models has been trained locally or integrated into the CareIQ runtime application.**

| Notebook | Research Track | Dataset & License | Status | Why Not Trained Locally |
|---|---|---|---|---|
| `01_track_b_ctgan_ablation_colab.ipynb` | Track B — CTGAN Tabular Augmentation | UCI Heart Disease `id=45` (`CC BY 4.0`) | **UNEXECUTED** | `torch` / `sdv` / `ctgan` exceed `2.08 GiB` free host RAM |
| `02_track_a_dna_promoter_kmer_cnn_colab.ipynb` | Track A — Regulatory DNA Promoters *(NOT pathogenic mutations)* | `genomic_benchmarks` `human_nontata_promoters` (`Apache-2.0`) | **UNEXECUTED** | `torch` & `genomic_benchmarks` not installed; research-only |
| `03_track_c_breast_histopathology_breakhis_colab.ipynb` | Track C — Breast Histopathology (PDF p. 38) | `BreaKHis v1.0` (patient-grouped split mandatory) | **UNEXECUTED** | Multi-GB imaging + PyTorch/GPU required (`CBIS-DDSM 163.6 GB` > free disk) |
| `04_track_d_alzheimers_oasis2_longitudinal_colab.ipynb` | Track D — Longitudinal Alzheimer's Conversion | `OASIS-2` (**DUA required** — `oasisbrains.org`) | **UNEXECUTED** | Individual signed DUA required; cannot redistribute data |

### Completed & Trained Locally (Separate From These Notebooks)
- **Active Runtime Heart `v2`:** `models/heart_disease_v2_multicohort.joblib` (`n=918` unique zero-cleaned UCI `id=45` records, `3,093 B`)
- **Active Runtime Bed `v2`:** `models/bed_forecast_v2_ridge365.joblib` (`365`-day synthetic ICU series, `663 B`)
- **Preserved Rollback / Comparison:** `heart_disease_best.joblib` (`v1`), `heart_disease_v3_calibrated.joblib` (`v3`), `bed_forecast_ridge.joblib` (`v1`)
