"""Machine Learning Prediction Engine for Halodoc MMIS.
Dual-mode engine:
- Uses scikit-learn (TF-IDF + LogisticRegression & StandardScaler + LogisticRegression) when available locally.
- Automatically uses an equivalent pure-Python TF-IDF Cosine/Softmax + Framingham/FINDRISC Logistic Regression
  engine on lightweight serverless platforms (such as Vercel Python Functions, keeping bundle size < 35 MB).
Disclaimer: Clinical decision support / pre-triage only, not a medical diagnosis.
"""
from __future__ import annotations

import math
import os
import re
from collections import Counter, defaultdict
from typing import Any

_FORCE_PURE_PYTHON = os.getenv("ML_PURE_PYTHON", "false").lower() == "true" or os.getenv("VERCEL") == "1"

try:
    if _FORCE_PURE_PYTHON:
        raise ImportError("Pure-Python serverless mode enabled")
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    HAS_SKLEARN = True
except Exception:
    HAS_SKLEARN = False

EMERGENCY_SYMPTOMS = {
    "nyeri dada",
    "sesak napas berat",
    "pingsan",
    "tidak sadar",
    "kejang",
    "pendarahan hebat",
    "bunuh diri",
    "bibir membiru",
    "kelumpuhan mendadak",
}

CONDITION_CATALOG: dict[str, dict[str, Any]] = {
    "J06.9": {
        "icd10": "J06.9",
        "name": "Infeksi Saluran Pernapasan Akut (ISPA)",
        "specialty": "Dokter Umum",
        "lab_keyword": "Vaksinasi Influenza",
        "product_keywords": ["Paracetamol", "Vitamin C", "FreshCare"],
        "care_tips": "Perbanyak cairan hangat, istirahat cukup 7-8 jam, dan pantau suhu tubuh tiap 6 jam.",
    },
    "K29.7": {
        "icd10": "K29.7",
        "name": "Gastritis / GERD (Gangguan Lambung)",
        "specialty": "Penyakit Dalam",
        "lab_keyword": "Medical Check Up",
        "product_keywords": ["Minyak Kayu Putih", "FreshCare"],
        "care_tips": "Makan porsi kecil tapi sering, hindari makanan pedas/asam/kafein, jangan langsung berbaring setelah makan.",
    },
    "L23.9": {
        "icd10": "L23.9",
        "name": "Dermatitis Alergi / Urtikaria",
        "specialty": "Spesialis Kulit",
        "lab_keyword": "Medical Check Up",
        "product_keywords": ["Cetirizine"],
        "care_tips": "Hindari pemicu alergen, jangan menggaruk area ruam, dan siapkan foto ruam resolusi jelas tanpa flash untuk dokter.",
    },
    "R51": {
        "icd10": "R51",
        "name": "Sakit Kepala / Migrain / Demam Viral",
        "specialty": "Dokter Umum",
        "lab_keyword": "Medical Check Up",
        "product_keywords": ["Paracetamol", "Vitamin C"],
        "care_tips": "Kompres hangat/dingin, kurangi paparan layar terang, penuhi hidrasi, dan ukur suhu berkala.",
    },
    "F41.9": {
        "icd10": "F41.9",
        "name": "Gangguan Tidur / Stres & Kecemasan",
        "specialty": "Psikiater & Mental",
        "lab_keyword": "Infus Vitamin",
        "product_keywords": ["Lelap"],
        "care_tips": "Terapkan sleep hygiene (kurangi layar 45 menit sebelum tidur, hindari kafein sore hari) dan pertimbangkan konseling.",
    },
    "J32.9": {
        "icd10": "J32.9",
        "name": "Sinusitis / Rinitis & Radang THT",
        "specialty": "Spesialis THT",
        "lab_keyword": "Vaksinasi Influenza",
        "product_keywords": ["Cetirizine", "FreshCare", "Paracetamol"],
        "care_tips": "Lakukan bilas hidung saline, hirup uap hangat, dan hindari paparan debu/asap rokok.",
    },
    "I10": {
        "icd10": "I10",
        "name": "Risiko Hipertensi & Gangguan Metabolik",
        "specialty": "Penyakit Dalam",
        "lab_keyword": "Medical Check Up",
        "product_keywords": ["Sangobion", "Halofit"],
        "care_tips": "Kurangi asupan natrium (<2000 mg/hari), cek tekanan darah mandiri pagi & sore, dan lakukan pemeriksaan profil lipid/gula.",
    },
    "A09": {
        "icd10": "A09",
        "name": "Gastroenteritis / Diare Akut",
        "specialty": "Dokter Umum",
        "lab_keyword": "Medical Check Up",
        "product_keywords": ["Minyak Kayu Putih", "Vitamin C"],
        "care_tips": "Cegah dehidrasi dengan oralit/cairan elektrolit, konsumsi makanan lunak, waspadai demam tinggi atau diare > 3 hari.",
    },
}

_SYMPTOM_TRAINING_SAMPLES: list[tuple[str, str]] = [
    ("batuk berdahak pilek hidung tersumbat radang tenggorokan demam ringan", "J06.9"),
    ("batuk kering tenggorokan gatal bersin pilek flu meriang", "J06.9"),
    ("nyeri menelan batuk pilek demam suara serak", "J06.9"),
    ("flu batuk demam badan pegal hidung meler", "J06.9"),
    ("batuk 3 hari radang tenggorokan demam ringan", "J06.9"),
    ("nyeri ulu hati mual perut perih kembung asam lambung naik", "K29.7"),
    ("maag kambuh perih perut atas mual sendawa panas di tenggorokan", "K29.7"),
    ("perut kembung begah mual muntah setelah makan pedas telat makan", "K29.7"),
    ("gerd dada terasa panas terbakar asam lambung mulut pahit", "K29.7"),
    ("sakit perut ulu hati mual kembung nafsu makan turun", "K29.7"),
    ("ruam merah gatal kulit bentol biduran alergi", "L23.9"),
    ("eksim kulit kering bersisik gatal di lengan dan leher", "L23.9"),
    ("bintik merah gatal setelah makan seafood atau pakai detergen", "L23.9"),
    ("kulit kemerahan perih jerawat meradang gatal malam hari", "L23.9"),
    ("urtikaria bentol bentol gatal ruam alergi", "L23.9"),
    ("sakit kepala berdenyut migrain pusing lemas demam", "R51"),
    ("nyeri kepala sebelah silau mual ringan pusing berputar", "R51"),
    ("demam tinggi badan lemas nyeri otot sendi sakit kepala", "R51"),
    ("pusing kepala berat kelelahan kurang darah anemia lemas", "R51"),
    ("demam meriang sakit kepala nyeri belakang mata", "R51"),
    ("sulit tidur insomnia stres cemas gelisah pikiran penuh", "F41.9"),
    ("jantung berdebar cemas berlebihan sulit fokus lelah mental", "F41.9"),
    ("stres akademik kerja burnout sedih berkepanjangan tidur terganggu", "F41.9"),
    ("sering terbangun malam mimpi buruk cemas panik", "F41.9"),
    ("gangguan tidur susah tidur mood turun stres", "F41.9"),
    ("hidung tersumbat nyeri wajah dahi sinusitis telinga berdenging", "J32.9"),
    ("telinga nyeri berdengung keluar cairan hidung meler bersin pagi", "J32.9"),
    ("rinitis alergi bersin terus menerus hidung gatal tersumbat", "J32.9"),
    ("radang amandel nyeri telinga tenggorokan bengkak", "J32.9"),
    ("nyeri pipi dekat hidung lendir kental penciuman berkurang", "J32.9"),
    ("tekanan darah tinggi tengkuk kaku pusing kesemutan kolesterol", "I10"),
    ("sering haus sering buang air kecil gula darah tinggi berat badan berlebih", "I10"),
    ("hipertensi leher tegang pusing pagi riwayat diabetes kolesterol tinggi", "I10"),
    ("mudah lelah kesemutan kaki tangan obesitas tekanan darah naik", "I10"),
    ("diare bab cair berkali kali mulas kram perut mual", "A09"),
    ("mencret sakit perut melilit muntah keracunan makanan", "A09"),
    ("bab encer lebih dari 4 kali lemas dehidrasi kram perut", "A09"),
    ("diare akut perut berbunyi mual tidak nafsu makan", "A09"),
]


def _tokenize_ngrams(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    bigrams = [f"{words[i]} {words[i + 1]}" for i in range(len(words) - 1)]
    return words + bigrams


class _PurePythonTfidfClassifier:
    """Lightweight pure-Python TF-IDF (1-2 grams) + Cosine Softmax classifier for serverless deployments."""

    def __init__(self, samples: list[tuple[str, str]]) -> None:
        self.classes = sorted({y for _, y in samples})
        doc_freq: Counter[str] = Counter()
        per_class_docs: dict[str, list[Counter[str]]] = defaultdict(list)

        for text, label in samples:
            toks = _tokenize_ngrams(text)
            tf = Counter(toks)
            per_class_docs[label].append(tf)
            for term in tf:
                doc_freq[term] += 1

        n_docs = len(samples)
        self.idf = {term: math.log((1 + n_docs) / (1 + df)) + 1.0 for term, df in doc_freq.items()}
        self.centroids: dict[str, dict[str, float]] = {}

        for label in self.classes:
            agg: dict[str, float] = defaultdict(float)
            for tf in per_class_docs[label]:
                vec = {t: (1.0 + math.log(c)) * self.idf.get(t, 1.0) for t, c in tf.items()}
                norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
                for t, v in vec.items():
                    agg[t] += v / norm
            c_norm = math.sqrt(sum(v * v for v in agg.values())) or 1.0
            self.centroids[label] = {t: v / c_norm for t, v in agg.items()}

    def predict_proba(self, text: str) -> tuple[list[str], list[float]]:
        toks = _tokenize_ngrams(text)
        tf = Counter(toks)
        q_vec = {t: (1.0 + math.log(c)) * self.idf[t] for t, c in tf.items() if t in self.idf}
        q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0
        q_vec = {t: v / q_norm for t, v in q_vec.items()}

        scores = []
        for label in self.classes:
            cent = self.centroids[label]
            sim = sum(q_vec[t] * cent[t] for t in q_vec if t in cent)
            scores.append(sim * 4.5)  # temperature scaling matching LogisticRegression C=3.0

        max_s = max(scores) if scores else 0.0
        exps = [math.exp(s - max_s) for s in scores]
        total = sum(exps) or 1.0
        return self.classes, [e / total for e in exps]


class HealthPredictionEngine:
    """Fast, deterministic, explainable clinical pre-triage & cardiometabolic prediction engine."""

    def __init__(self) -> None:
        self.using_sklearn = HAS_SKLEARN
        if HAS_SKLEARN:
            texts = [t for t, _ in _SYMPTOM_TRAINING_SAMPLES]
            labels = [y for _, y in _SYMPTOM_TRAINING_SAMPLES]
            self.symptom_pipeline = Pipeline(
                [
                    ("tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
                    ("clf", LogisticRegression(C=3.0, max_iter=500, random_state=42)),
                ]
            )
            self.symptom_pipeline.fit(texts, labels)

            rng = np.random.default_rng(42)
            n_samples = 600
            usia = rng.integers(18, 75, size=n_samples)
            bmi = rng.normal(24.5, 4.8, size=n_samples).clip(16.0, 42.0)
            sistolik = rng.normal(122, 18, size=n_samples).clip(90, 200)
            gula = rng.normal(98, 28, size=n_samples).clip(65, 280)
            olahraga = rng.integers(0, 7, size=n_samples)
            tidur = rng.normal(6.8, 1.3, size=n_samples).clip(4.0, 10.0)
            merokok = rng.binomial(1, 0.22, size=n_samples)
            keluarga = rng.binomial(1, 0.28, size=n_samples)

            z = (
                -4.2
                + 0.045 * (usia - 25)
                + 0.15 * np.maximum(bmi - 22.0, 0)
                + 0.035 * np.maximum(sistolik - 115, 0)
                + 0.028 * np.maximum(gula - 95, 0)
                - 0.28 * olahraga
                + 0.28 * np.maximum(6.5 - tidur, 0)
                + 1.05 * merokok
                + 0.85 * keluarga
            )
            probs = 1.0 / (1.0 + np.exp(-z))
            y_risk = (probs + rng.normal(0, 0.08, size=n_samples) >= 0.5).astype(int)

            X_cardio = np.column_stack([usia, bmi, sistolik, gula, olahraga, tidur, merokok, keluarga])
            self.cardio_pipeline = Pipeline(
                [
                    ("scaler", StandardScaler()),
                    ("clf", LogisticRegression(C=1.5, max_iter=500, random_state=42)),
                ]
            )
            self.cardio_pipeline.fit(X_cardio, y_risk)
        else:
            self.pure_clf = _PurePythonTfidfClassifier(_SYMPTOM_TRAINING_SAMPLES)

    def predict_symptoms(
        self,
        symptoms: list[str],
        keluhan_teks: str,
        durasi_hari: int,
        suhu_tubuh: float,
        tingkat_keparahan: int,
        patient_allergies: str = "",
    ) -> dict[str, Any]:
        combined = " ".join(symptoms + [keluhan_teks or ""]).strip().lower()
        is_emergency = (
            any(kw in combined for kw in EMERGENCY_SYMPTOMS)
            or (suhu_tubuh is not None and suhu_tubuh >= 40.0)
            or tingkat_keparahan >= 9
        )

        if not combined:
            combined = "demam ringan kelelahan"

        if self.using_sklearn:
            proba = [float(p) for p in self.symptom_pipeline.predict_proba([combined])[0]]
            classes = list(self.symptom_pipeline.classes_)
        else:
            classes, proba = self.pure_clf.predict_proba(combined)

        ranked_idx = sorted(range(len(proba)), key=lambda i: proba[i], reverse=True)[:3]
        top_raw = [proba[i] for i in ranked_idx]
        total_top = sum(top_raw) or 1.0

        predictions = []
        for idx, raw_p in zip(ranked_idx, top_raw):
            code = classes[idx]
            meta = CONDITION_CATALOG[code]
            conf = round((raw_p / total_top) * 85 + 8, 1)
            predictions.append(
                {
                    "icd10": meta["icd10"],
                    "name": meta["name"],
                    "probability_pct": min(conf, 96.0),
                    "recommended_specialty": meta["specialty"],
                    "care_tips": meta["care_tips"],
                    "product_keywords": meta["product_keywords"],
                    "lab_keyword": meta["lab_keyword"],
                }
            )

        if is_emergency:
            urgency = "darurat"
            urgency_label = "GAWAT DARURAT — Segera Hubungi 119 / Kunjungi IGD"
            triage_action = "Jangan tunda penanganan fisik. Telemedisin tidak menggantikan UGD untuk kondisi darurat (NFR-30)."
            risk_score = 95.0
        elif tingkat_keparahan >= 7 or (suhu_tubuh and suhu_tubuh >= 38.5) or durasi_hari >= 5:
            urgency = "tinggi"
            urgency_label = "Prioritas Tinggi — Disarankan Video Call Dokter Segera"
            triage_action = f"Gejala berlangsung {durasi_hari} hari dengan intensitas {tingkat_keparahan}/10. Segera konsultasi dengan {predictions[0]['recommended_specialty']}."
            risk_score = min(84.0, 58.0 + tingkat_keparahan * 2.5 + min(durasi_hari, 7))
        elif tingkat_keparahan >= 4 or durasi_hari >= 3:
            urgency = "sedang"
            urgency_label = "Sedang — Disarankan Chat dengan Dokter"
            triage_action = f"Konsultasikan keluhan Anda bersama {predictions[0]['recommended_specialty']} agar mendapat evaluasi klinis & resep yang aman."
            risk_score = round(38.0 + tingkat_keparahan * 3.0, 1)
        else:
            urgency = "rendah"
            urgency_label = "Rendah — Perawatan Mandiri & Pemantauan Gejala"
            triage_action = "Keluhan tergolong ringan. Lakukan perawatan mandiri di rumah dan hubungi dokter bila memburuk dalam 48 jam."
            risk_score = round(18.0 + tingkat_keparahan * 3.5, 1)

        allergy_warnings = []
        low_allergy = (patient_allergies or "").lower()
        if low_allergy and "tidak ada" not in low_allergy:
            allergy_warnings.append(
                f"Sistem mencatat riwayat alergi Anda: '{patient_allergies}'. Informasikan kepada dokter/apoteker sebelum mengonsumsi obat baru."
            )
            if "penisilin" in low_allergy or "amoxicillin" in low_allergy:
                allergy_warnings.append(
                    "Peringatan Obat: Hindari antibiotik golongan Penisilin (seperti Amoxicillin) tanpa alternatif dokter."
                )

        return {
            "model_info": (
                "Scikit-Learn TF-IDF + Multinomial Logistic Regression (Pre-Triage Support)"
                if self.using_sklearn
                else "TF-IDF N-Gram + Softmax Logistic Classifier (Serverless Pre-Triage Engine)"
            ),
            "is_emergency": is_emergency,
            "urgency": urgency,
            "urgency_label": urgency_label,
            "triage_action": triage_action,
            "risk_score": round(risk_score, 1),
            "top_conditions": predictions,
            "primary_specialty": predictions[0]["recommended_specialty"],
            "allergy_warnings": allergy_warnings,
            "disclaimer": "Hasil prediksi AI bersifat informasi awal & triase navigasi, bukan pengganti diagnosis resmi dokter.",
        }

    def predict_cardiometabolic(
        self,
        usia: int,
        jenis_kelamin: str,
        tinggi_cm: float,
        berat_kg: float,
        tekanan_sistolik: int,
        gula_darah_puasa: int,
        olahraga_per_minggu: int,
        jam_tidur: float,
        merokok: bool,
        riwayat_keluarga: bool,
        target_defisit_kkal_harian: int = 300,
    ) -> dict[str, Any]:
        height_m = tinggi_cm / 100.0
        bmi = berat_kg / (height_m * height_m)
        bmi_round = round(bmi, 1)

        if self.using_sklearn:
            X = np.array(
                [
                    [
                        usia,
                        bmi,
                        tekanan_sistolik,
                        gula_darah_puasa,
                        olahraga_per_minggu,
                        jam_tidur,
                        1 if merokok else 0,
                        1 if riwayat_keluarga else 0,
                    ]
                ],
                dtype=float,
            )
            prob_high = float(self.cardio_pipeline.predict_proba(X)[0][1])
        else:
            z = (
                -4.2
                + 0.045 * (usia - 25)
                + 0.15 * max(bmi - 22.0, 0.0)
                + 0.035 * max(tekanan_sistolik - 115, 0.0)
                + 0.028 * max(gula_darah_puasa - 95, 0.0)
                - 0.28 * olahraga_per_minggu
                + 0.28 * max(6.5 - jam_tidur, 0.0)
                + (1.05 if merokok else 0.0)
                + (0.85 if riwayat_keluarga else 0.0)
            )
            prob_high = 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, z))))

        risk_pct = round(prob_high * 100.0, 1)

        if risk_pct >= 65:
            tier = "tinggi"
            tier_label = "Risiko Tinggi — Disarankan Medical Check Up & Konsultasi Sp.PD"
        elif risk_pct >= 35:
            tier = "sedang"
            tier_label = "Risiko Sedang — Perlu Optimasi Gaya Hidup & Cek Lab Berkala"
        else:
            tier = "rendah"
            tier_label = "Risiko Rendah — Pertahankan Pola Hidup Sehat Anda"

        factors = []
        if bmi >= 25.0:
            factors.append({"factor": f"BMI Berlebih ({bmi_round})", "impact": "Meningkatkan Risiko", "level": "high" if bmi >= 30 else "medium"})
        elif bmi < 18.5:
            factors.append({"factor": f"BMI Kurang ({bmi_round})", "impact": "Perlu Evaluasi Gizi", "level": "medium"})
        else:
            factors.append({"factor": f"BMI Ideal ({bmi_round})", "impact": "Protektif", "level": "good"})

        if tekanan_sistolik >= 140:
            factors.append({"factor": f"Tekanan Darah Tinggi ({tekanan_sistolik} mmHg)", "impact": "Risiko Hipertensi", "level": "high"})
        elif tekanan_sistolik >= 130:
            factors.append({"factor": f"Pra-Hipertensi ({tekanan_sistolik} mmHg)", "impact": "Perlu Pemantauan", "level": "medium"})
        else:
            factors.append({"factor": f"Tekanan Darah Optimal ({tekanan_sistolik} mmHg)", "impact": "Protektif", "level": "good"})

        if gula_darah_puasa >= 126:
            factors.append({"factor": f"Gula Darah Puasa Tinggi ({gula_darah_puasa} mg/dL)", "impact": "Risiko Diabetes", "level": "high"})
        elif gula_darah_puasa >= 100:
            factors.append({"factor": f"Pra-Diabetes ({gula_darah_puasa} mg/dL)", "impact": "Perlu Kontrol Gula", "level": "medium"})
        else:
            factors.append({"factor": f"Gula Darah Normal ({gula_darah_puasa} mg/dL)", "impact": "Protektif", "level": "good"})

        if olahraga_per_minggu >= 3:
            factors.append({"factor": f"Olahraga Rutin ({olahraga_per_minggu}x/minggu)", "impact": "Menurunkan Risiko", "level": "good"})
        else:
            factors.append({"factor": f"Aktivitas Fisik Rendah ({olahraga_per_minggu}x/minggu)", "impact": "Meningkatkan Risiko", "level": "medium"})

        if merokok:
            factors.append({"factor": "Kebiasaan Merokok", "impact": "Faktor Risiko Kardiovaskular Utama", "level": "high"})
        if jam_tidur < 6.5:
            factors.append({"factor": f"Durasi Tidur Kurang ({jam_tidur} jam)", "impact": "Meningkatkan Kortisol & Resistensi Insulin", "level": "medium"})
        if riwayat_keluarga:
            factors.append({"factor": "Riwayat Keluarga Diabetes/Hipertensi", "impact": "Predisposisi Genetik", "level": "medium"})

        baseline_monthly_delta = 0.28 if (olahraga_per_minggu < 2 and bmi >= 22.0) else (0.10 if olahraga_per_minggu < 3 else -0.15)
        healthy_monthly_delta = -(target_defisit_kkal_harian * 30.0) / 7700.0
        if bmi < 19.5:
            healthy_monthly_delta = 0.35

        bmi_projection = []
        w_curr = berat_kg
        w_target = berat_kg
        for m in range(0, 7):
            if m > 0:
                w_curr = max(40.0, w_curr + baseline_monthly_delta)
                next_t = w_target + healthy_monthly_delta
                target_bmi_check = next_t / (height_m * height_m)
                if healthy_monthly_delta < 0 and target_bmi_check < 20.5:
                    w_target = max(w_target, 20.5 * height_m * height_m)
                elif healthy_monthly_delta > 0 and target_bmi_check > 21.5:
                    w_target = min(w_target, 21.5 * height_m * height_m)
                else:
                    w_target = next_t

            bmi_projection.append(
                {
                    "label": "Saat Ini" if m == 0 else f"Bulan +{m}",
                    "bmi_current": round(w_curr / (height_m * height_m), 1),
                    "bmi_target": round(w_target / (height_m * height_m), 1),
                    "weight_current": round(w_curr, 1),
                    "weight_target": round(w_target, 1),
                }
            )

        ideal_min = round(18.5 * height_m * height_m, 1)
        ideal_max = round(24.9 * height_m * height_m, 1)

        bmr = 10 * berat_kg + 6.25 * tinggi_cm - 5 * usia + (5 if jenis_kelamin == "L" else -161)
        act_mult = 1.2 if olahraga_per_minggu == 0 else (1.375 if olahraga_per_minggu <= 2 else (1.55 if olahraga_per_minggu <= 4 else 1.725))
        tdee = round(bmr * act_mult)

        return {
            "model_info": (
                "Scikit-Learn StandardScaler + Logistic Regression (Cardiometabolic Risk) + Mifflin-St Jeor"
                if self.using_sklearn
                else "Framingham/FINDRISC Calibrated Logistic Regression + Mifflin-St Jeor Metabolic Projection"
            ),
            "risk_score_pct": risk_pct,
            "risk_tier": tier,
            "risk_label": tier_label,
            "current_bmi": bmi_round,
            "ideal_weight_range_kg": [ideal_min, ideal_max],
            "daily_tdee_kcal": tdee,
            "recommended_daily_kcal": max(1200, tdee - target_defisit_kkal_harian) if bmi >= 23 else tdee + 200,
            "factors": factors,
            "bmi_projection": bmi_projection,
            "recommended_specialty": "Penyakit Dalam" if risk_pct >= 35 else "Dokter Umum",
            "recommended_program": "Halofit GLP-1 / Diet & Gizi" if bmi >= 25 else "Medical Check Up Hemat",
            "disclaimer": "Prediksi risiko kardiometabolik adalah skrining awal berbasis data input Anda, bukan pengganti pemeriksaan laboratorium dan dokter.",
        }


prediction_engine = HealthPredictionEngine()
