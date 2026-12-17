"""Step 2 - Train and evaluate purchase-propensity models, write results back to SQL.

Reads  : db/shoppers.db  (view v_sessions_enriched)
Writes : db/shoppers.db  (tables model_scores, model_comparison, model_holdout_metrics,
                          feature_importance, gain_table, model_run_info;
                          view v_scored_sessions)

Method
------
1. Stratified 80/20 train/test split. The test set is touched ONCE, at the end.
2. Compare 3 model families with 5-fold CV on the training set, each with and without
   class weighting (the target is imbalanced: ~16% of sessions buy).
3. Pick the best UNWEIGHTED model by CV PR-AUC. Class weights barely change ranking
   quality but distort probabilities; keeping probabilities honest matters because the
   dashboard shows them as "purchase probability".
4. Handle the imbalance with a decision threshold chosen on out-of-fold training
   predictions (maximises F1), not on the test set.
5. Evaluate on the hold-out test set, with and without `page_value` (the strongest and
   most leakage-prone feature), plus a plain logistic-regression baseline.
6. Score every session with 5-fold out-of-fold probabilities, so no session is scored
   by a model that saw it in training. These feed the Power BI dashboard.
"""
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import warnings

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score, brier_score_loss, confusion_matrix,
    precision_recall_curve, roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict, cross_validate, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

warnings.filterwarnings("ignore", category=UserWarning)

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "db" / "shoppers.db"
SQL_DIR = ROOT / "sql"

RANDOM_STATE = 42
TEST_SIZE = 0.20
N_FOLDS = 5

# Feature groups ---------------------------------------------------------------------------
NUM_SKEWED = [  # counts / seconds / page value: right-skewed -> log1p for the linear model
    "administrative_pages", "administrative_seconds", "informational_pages",
    "informational_seconds", "product_pages", "product_seconds",
    "total_pages", "total_seconds", "seconds_per_page", "page_value",
]
NUM_RATIO = ["bounce_rate", "exit_rate", "special_day", "product_page_share"]
CATEGORICAL = ["month", "visitor_type", "traffic_type", "region", "browser",
               "operating_system", "is_weekend"]
ALL_FEATURES = NUM_SKEWED + NUM_RATIO + CATEGORICAL
MODEL_NAMES = ["logistic_regression", "random_forest", "gradient_boosting"]


# Pipeline construction ----------------------------------------------------------------------
def build_pipeline(model_name: str, weighted: bool = False, drop: tuple[str, ...] = ()) -> Pipeline:
    skew = [c for c in NUM_SKEWED if c not in drop]
    ratio = [c for c in NUM_RATIO if c not in drop]
    cat = [c for c in CATEGORICAL if c not in drop]

    if model_name == "logistic_regression":
        skew_step = Pipeline([("log", FunctionTransformer(np.log1p, feature_names_out="one-to-one")),
                              ("scale", StandardScaler())])
        ratio_step = StandardScaler()
        clf = LogisticRegression(max_iter=3000, class_weight="balanced" if weighted else None)
    elif model_name == "random_forest":
        skew_step = ratio_step = "passthrough"
        clf = RandomForestClassifier(
            n_estimators=300, min_samples_leaf=3, max_features="sqrt", n_jobs=-1,
            class_weight="balanced_subsample" if weighted else None, random_state=RANDOM_STATE)
    elif model_name == "gradient_boosting":
        skew_step = ratio_step = "passthrough"
        clf = HistGradientBoostingClassifier(
            learning_rate=0.05, max_iter=500, max_leaf_nodes=15, min_samples_leaf=40,
            l2_regularization=1.0, early_stopping=True, validation_fraction=0.15,
            n_iter_no_change=20, class_weight="balanced" if weighted else None,
            random_state=RANDOM_STATE)
    else:
        raise ValueError(model_name)

    pre = ColumnTransformer([
        ("skew", skew_step, skew),
        ("ratio", ratio_step, ratio),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat),
    ])
    return Pipeline([("pre", pre), ("clf", clf)])


# Metrics ---------------------------------------------------------------------------------------
def best_f1_threshold(y_true: np.ndarray, prob: np.ndarray) -> float:
    precision, recall, thresholds = precision_recall_curve(y_true, prob)
    f1 = 2 * precision * recall / np.clip(precision + recall, 1e-12, None)
    return float(thresholds[np.argmax(f1[:-1])])


def classification_metrics(y_true, prob, threshold) -> dict:
    pred = (prob >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, pred, labels=[0, 1]).ravel()
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn)
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return {
        "threshold": round(float(threshold), 4),
        "roc_auc": round(roc_auc_score(y_true, prob), 4),
        "pr_auc": round(average_precision_score(y_true, prob), 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "accuracy": round((tp + tn) / len(y_true), 4),
        "brier_score": round(brier_score_loss(y_true, prob), 4),
        "true_negatives": int(tn), "false_positives": int(fp),
        "false_negatives": int(fn), "true_positives": int(tp),
    }


def gain_by_decile(prob, y, base_rate, scenario) -> pd.DataFrame:
    """Cumulative gain / lift table. Decile 1 = the 10% of sessions scored most likely to buy."""
    rank = pd.Series(prob).rank(method="first", ascending=False)
    decile = pd.qcut(rank, 10, labels=range(1, 11)).astype(int)
    g = (pd.DataFrame({"score_decile": decile, "purchased": y})
         .groupby("score_decile").agg(sessions=("purchased", "size"), purchases=("purchased", "sum"))
         .reset_index())
    g["conversion_rate"] = (g["purchases"] / g["sessions"]).round(4)
    g["lift"] = (g["conversion_rate"] / base_rate).round(2)
    g["cum_sessions_pct"] = (g["sessions"].cumsum() / g["sessions"].sum()).round(4)
    g["cum_purchases_pct"] = (g["purchases"].cumsum() / g["purchases"].sum()).round(4)
    g["cum_lift"] = (g["cum_purchases_pct"] / g["cum_sessions_pct"]).round(2)
    g.insert(0, "scenario", scenario)
    return g


def evaluate_on_holdout(label, model_name, X_train, y_train, X_test, y_test, drop=()):
    """OOF-train -> pick threshold -> fit on all train -> score the untouched test set."""
    feats = [c for c in ALL_FEATURES if c not in drop]
    skf = StratifiedKFold(N_FOLDS, shuffle=True, random_state=RANDOM_STATE)
    pipe = build_pipeline(model_name, drop=drop)
    oof = cross_val_predict(pipe, X_train[feats], y_train, cv=skf, method="predict_proba")[:, 1]
    threshold = best_f1_threshold(y_train, oof)
    pipe.fit(X_train[feats], y_train)
    prob = pipe.predict_proba(X_test[feats])[:, 1]
    row = {"variant": label, "model": model_name, **classification_metrics(y_test, prob, threshold)}
    return row, pipe, prob


def main() -> None:
    con = sqlite3.connect(DB_PATH)
    df = pd.read_sql("SELECT * FROM v_sessions_enriched ORDER BY session_id", con)
    y = df["purchased"].to_numpy()
    X = df[ALL_FEATURES + ["session_id"]]
    base_rate = float(y.mean())
    print(f"Sessions: {len(df):,}   purchase rate: {base_rate:.2%}")

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=TEST_SIZE, stratify=y, random_state=RANDOM_STATE)
    print(f"Train: {len(X_train):,}   Test: {len(X_test):,}")

    # --- 2. Cross-validated model comparison (training data only) -----------------------------
    skf = StratifiedKFold(N_FOLDS, shuffle=True, random_state=RANDOM_STATE)
    scoring = {"roc_auc": "roc_auc", "pr_auc": "average_precision"}
    rows = []
    for name in MODEL_NAMES:
        for weighted in (False, True):
            cv = cross_validate(build_pipeline(name, weighted), X_train[ALL_FEATURES], y_train,
                                cv=skf, scoring=scoring)
            rows.append({
                "model": name, "class_weight": "balanced" if weighted else "none",
                "cv_roc_auc_mean": round(cv["test_roc_auc"].mean(), 4),
                "cv_roc_auc_std": round(cv["test_roc_auc"].std(), 4),
                "cv_pr_auc_mean": round(cv["test_pr_auc"].mean(), 4),
                "cv_pr_auc_std": round(cv["test_pr_auc"].std(), 4),
            })
            print(f"  CV {name:<20} weight={rows[-1]['class_weight']:<8} "
                  f"ROC-AUC {rows[-1]['cv_roc_auc_mean']:.4f}  PR-AUC {rows[-1]['cv_pr_auc_mean']:.4f}")
    comparison = pd.DataFrame(rows)

    # --- 3. Select final model: best unweighted model by CV PR-AUC ------------------------------
    candidates = comparison[comparison["class_weight"] == "none"]
    final_name = candidates.sort_values("cv_pr_auc_mean", ascending=False).iloc[0]["model"]
    print(f"\nSelected model: {final_name}")

    # --- 4/5. Hold-out evaluation --------------------------------------------------------------
    holdout_rows = []
    final_row, final_pipe, final_prob = evaluate_on_holdout(
        "final_all_features", final_name, X_train, y_train, X_test, y_test)
    holdout_rows.append(final_row)
    threshold = final_row["threshold"]

    row, nopv_pipe, _ = evaluate_on_holdout("final_without_page_value", final_name,
                                            X_train, y_train, X_test, y_test, drop=("page_value",))
    holdout_rows.append(row)
    if final_name != "logistic_regression":
        row, _, _ = evaluate_on_holdout("baseline_logistic_regression", "logistic_regression",
                                        X_train, y_train, X_test, y_test)
        holdout_rows.append(row)
    holdout = pd.DataFrame(holdout_rows)
    # Reference point: a model that never predicts a purchase
    print("\nHold-out test results")
    print(holdout[["variant", "threshold", "roc_auc", "pr_auc", "precision", "recall", "f1", "accuracy"]]
          .to_string(index=False))
    print(f"(always-predict-no-purchase accuracy = {1 - y_test.mean():.4f})")

    # --- Feature importance (permutation on the untouched test set) ----------------------------
    importance_parts = []
    for scenario, pipe_s, drop_s in [("with_page_value", final_pipe, ()),
                                     ("without_page_value", nopv_pipe, ("page_value",))]:
        feats_s = [c for c in ALL_FEATURES if c not in drop_s]
        perm = permutation_importance(pipe_s, X_test[feats_s], y_test, scoring="roc_auc",
                                      n_repeats=15, random_state=RANDOM_STATE, n_jobs=1)
        part = (pd.DataFrame({"scenario": scenario, "feature": feats_s,
                              "importance_mean": perm.importances_mean.round(5),
                              "importance_std": perm.importances_std.round(5)})
                .sort_values("importance_mean", ascending=False).reset_index(drop=True))
        part["rank"] = part.index + 1
        importance_parts.append(part)
        print(f"\nTop features, {scenario} (drop in test ROC-AUC when shuffled):")
        print(part.head(8).to_string(index=False))
    importance = pd.concat(importance_parts, ignore_index=True)

    # --- 6. Out-of-fold scores for every session (feeds the dashboard) -------------------------
    skf_all = StratifiedKFold(N_FOLDS, shuffle=True, random_state=RANDOM_STATE)
    oof_all = cross_val_predict(build_pipeline(final_name), X[ALL_FEATURES], y,
                                cv=skf_all, method="predict_proba")[:, 1]
    scores = pd.DataFrame({"session_id": df["session_id"], "purchase_probability": oof_all.round(5)})
    scores["predicted_purchase"] = (oof_all >= threshold).astype(int)
    rank = scores["purchase_probability"].rank(method="first", ascending=False)
    scores["score_decile"] = pd.qcut(rank, 10, labels=range(1, 11)).astype(int)  # 1 = most likely to buy
    scores["propensity_band"] = np.select(
        [oof_all >= threshold, oof_all >= base_rate], ["High", "Medium"], default="Low")

    # Gain / lift by decile (out-of-fold, all sessions) for both scenarios
    oof_nopv = cross_val_predict(build_pipeline(final_name, drop=("page_value",)), X[ALL_FEATURES], y,
                                 cv=skf_all, method="predict_proba")[:, 1]
    g = pd.concat([gain_by_decile(oof_all, y, base_rate, "with_page_value"),
                   gain_by_decile(oof_nopv, y, base_rate, "without_page_value")], ignore_index=True)
    print("\nGain table, top 3 deciles (out-of-fold, all sessions):")
    print(g[g["score_decile"] <= 3].to_string(index=False))

    oof_metrics = classification_metrics(y, oof_all, threshold)
    print(f"\nOut-of-fold, all sessions @ threshold {threshold}: "
          f"precision {oof_metrics['precision']:.3f}, recall {oof_metrics['recall']:.3f}, "
          f"ROC-AUC {oof_metrics['roc_auc']:.3f}, Brier {oof_metrics['brier_score']:.3f}")

    run_info = pd.DataFrame([{
        "run_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
        "final_model": final_name, "decision_threshold": threshold,
        "base_conversion_rate": round(base_rate, 4), "sessions": len(df),
        "train_sessions": len(X_train), "test_sessions": len(X_test),
        "cv_folds": N_FOLDS, "random_state": RANDOM_STATE,
    }])

    # --- Write everything back to SQL ----------------------------------------------------------
    for name, frame in [("model_scores", scores), ("model_comparison", comparison),
                        ("model_holdout_metrics", holdout), ("feature_importance", importance),
                        ("gain_table", g), ("model_run_info", run_info)]:
        frame.to_sql(name, con, if_exists="replace", index=False)
    con.execute("CREATE UNIQUE INDEX idx_model_scores_session ON model_scores (session_id)")
    con.executescript((SQL_DIR / "03_scored_views.sql").read_text())
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM v_scored_sessions").fetchone()[0]
    assert n == len(df), "scored view lost rows in the join"
    con.close()
    print(f"\nWrote model tables and v_scored_sessions ({n:,} rows) to {DB_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
