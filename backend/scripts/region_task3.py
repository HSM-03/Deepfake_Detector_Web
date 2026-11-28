"""
rPPG 개선 작업 3 — 부위 간 비교 특징 평가와 계속 여부 결정 (docs/rppg-region-preregistration.md 7·8절). 컨테이너에서 실행한다.

  python -m scripts.region_task3            ① 학습 → ② 개발 검증 평가 → 계속 여부 판정 (결과: /app/out/rppg_region/task3_result.json)
  python -m scripts.region_task3 --train-only   ① 학습 쌍 교차검증까지만(② 결과를 보지 않고 코드·데이터 확인)

- 데이터: index.jsonl(작업 2)의 FF++ c0. ① = 5단계 학습 쌍 × Deepfakes·FaceSwap, ② = 5단계 시험 쌍 × Deepfakes·FaceShifter·Face2Face·NeuralTextures.
  한 쌍 = 진짜 a + 조작 방식별 가짜 a_b. 제외 규칙(5단계와 같음): 둘 중 하나라도 열 수 없거나 10초 미만이거나 추적률 70% 미만이면 뺀다.
- 특징: 기존 6개(서비스와 같은 값) / 새 2개(rppg_region.compare: 안쪽–바깥쪽 위상 차이·신호 일치도, 목 제외) / 합친 8개.
- 모델: 로지스틱 회귀(5단계와 같음: 중앙값 채우기 → 표준화 → C는 학습 쌍 5겹 교차검증(묶음 단위, 시드 0)으로 선택).
  새 특징 모델은 "새 2개"와 "합친 8개" 중 **학습 쌍 교차검증 AUC가 높은 하나를 ②를 보기 전에** 고른다.
- 평가: ②의 조작 방식별 AUC(가짜 확률이 진짜보다 클 확률), 쌍 단위 부트스트랩 2,000회(시드 0)로 95% 신뢰구간,
  같은 재표본으로 "새 특징 모델 − 기존 6개 모델" AUC 차이의 신뢰구간.
- 계속 여부(8절, ②의 FaceShifter): (a) 새 특징 모델 AUC 하한 > 0.6 그리고 (b) 차이 하한 > 0. Face2Face·NeuralTextures·Deepfakes는 참고로만.
- ③·④는 읽지 않는다. 결과를 본 뒤 설정을 바꿔 다시 판정하지 않는다.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from analysis import rppg_features, settings
from rppg_region import compare, regions

OUT = Path('/app/out/rppg_region')
INDEX = OUT / 'index.jsonl'
CACHE = OUT / 'compare_features.jsonl'
SPLIT = Path('/app/out/stage5/ffpp_split.json')
RESULT = OUT / 'task3_result.json'
MODEL_OUT = OUT / 'p_rppg_region_model.json'  # ①만으로 학습한 새 특징 모델(analysis/p_rppg_model.json과 같은 형식)
BASE_MODEL_OUT = OUT / 'p_rppg_base6_model.json'  # ①만으로 학습한 기존 특징 6개 모델 — 멈춤일 때 최종 버전(변경 기록 2026-11-28)
BASE = list(rppg_features.FEATURE_KEYS)
NEW = list(compare.FEATURE_KEYS)
SETS = {'base6': BASE, 'new2': NEW, 'comb8': BASE + NEW}
TRAIN_M = ('Deepfakes', 'FaceSwap')
DEV_M = ('Deepfakes', 'FaceShifter', 'Face2Face', 'NeuralTextures')
C_GRID = (0.01, 0.03, 0.1, 0.3, 1, 3, 10)
SEED, FOLDS, BOOT = 0, 5, 2000


def load_rows() -> dict[tuple, dict]:
    rows = {}
    for line in INDEX.read_text(encoding='utf-8').splitlines():
        if line.strip():
            r = json.loads(line)
            if r.get('source') == 'ffpp':
                rows[(r.get('manipulation'), r['video_id'])] = r
    return rows


def compare_features(rows: dict) -> dict[tuple, dict]:
    cache = {}
    if CACHE.exists():
        for line in CACHE.read_text(encoding='utf-8').splitlines():
            r = json.loads(line)
            cache[(r['manipulation'], r['video_id'])] = r['values']
    for key, r in rows.items():
        if key in cache or 'npz' not in r:
            continue
        values = compare.compute(regions.load_npz(OUT / r['npz']))
        values = {k: (None if v is None or (isinstance(v, float) and np.isnan(v)) else float(v)) for k, v in values.items()}
        cache[key] = values
        with CACHE.open('a', encoding='utf-8') as f:
            f.write(json.dumps({'manipulation': key[0], 'video_id': key[1], 'values': values}, ensure_ascii=False) + '\n')
    return cache


def excluded(r: dict | None) -> str | None:
    if r is None:
        return '기록 없음'
    if 'error' in r:
        return r['error']
    if r['duration_sec'] < settings.MIN_DURATION_SEC:
        return '10초 미만'
    if r['tracked_rate'] < 0.7:
        return '추적률 70% 미만'
    return None


def build(pairs, manipulations, rows, cmp):
    """→ {조작 방식: (X(dict 특징 이름→배열), y, 묶음, 뺀 쌍)}. 쌍마다 진짜·가짜 순서로 넣는다"""
    out = {}
    for m in manipulations:
        feats, y, groups, dropped = [], [], [], []
        for p in pairs:
            real, fake = rows.get((None, p.split('_')[0])), rows.get((m, p))
            reason = excluded(real) or excluded(fake)
            if reason:
                dropped.append((p, reason)); continue
            for r, label, key in ((real, 0, (None, p.split('_')[0])), (fake, 1, (m, p))):
                v = {k: r['features'].get(k) for k in BASE}
                v.update({k: cmp[key].get(k) for k in NEW})
                feats.append([np.nan if v[k] is None else v[k] for k in BASE + NEW])
                y.append(label); groups.append('_'.join(sorted(p.split('_'))))
        out[m] = (np.array(feats, float), np.array(y), np.array(groups), dropped)
    return out


def cols(names):
    return [(BASE + NEW).index(n) for n in names]


def pipe(c):
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return make_pipeline(SimpleImputer(strategy='median'), StandardScaler(), LogisticRegression(C=c, max_iter=5000))


def cv_auc(X, y, g, c):
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import StratifiedGroupKFold
    s = []
    for tr, va in StratifiedGroupKFold(n_splits=FOLDS, shuffle=True, random_state=SEED).split(X, y, g):
        s.append(roc_auc_score(y[va], pipe(c).fit(X[tr], y[tr]).predict_proba(X[va])[:, 1]))
    return float(np.mean(s))


def auc(real, fake):
    d = fake[:, None] - real[None, :]
    return float(((d > 0) + 0.5 * (d == 0)).mean())


def export(model, names: list[str], c: float, cv: float, n_pairs: dict) -> dict:
    """학습된 파이프라인(중앙값 채우기 → 표준화 → 로지스틱 회귀)을 analysis/p_rppg.py가 읽는 숫자로 바꾼다"""
    imputer, scaler, lr = (model.named_steps[k] for k in ('simpleimputer', 'standardscaler', 'logisticregression'))
    return {
        'kind': 'logistic_regression', 'features': names,
        'impute_median': [float(v) for v in imputer.statistics_],
        'scale_mean': [float(v) for v in scaler.mean_], 'scale_std': [float(v) for v in scaler.scale_],
        'coef': [float(v) for v in lr.coef_[0]], 'intercept': float(lr.intercept_[0]),
        'C': c, 'cv_auc': cv, 'trained_pairs': n_pairs,
        'data': 'FaceForensics++ raw(c0) ① 학습 쌍(docs/stage5/ffpp_split.json train_old25 + train_new) × Deepfakes·FaceSwap, 사전 등록 7절',
        'note': '특징 이름 중 inner_outer_*는 rppg_region.compare(부위별 신호)에서 계산한다',
    }


def main() -> int:
    import sys
    train_only = '--train-only' in sys.argv
    split = json.loads(SPLIT.read_text(encoding='utf-8'))
    rows = load_rows()
    cmp = compare_features(rows)
    train = build(split['train_old25'] + split['train_new'], TRAIN_M, rows, cmp)
    dev = None if train_only else build(split['test'], DEV_M, rows, cmp)

    Xtr = np.vstack([train[m][0] for m in TRAIN_M]); ytr = np.concatenate([train[m][1] for m in TRAIN_M])
    gtr = np.concatenate([train[m][2] for m in TRAIN_M])
    print('① 학습: ' + ', '.join(f'{m} {len(train[m][1]) // 2}쌍(제외 {len(train[m][3])})' for m in TRAIN_M))
    if dev:
        print('② 개발 검증: ' + ', '.join(f'{m} {len(dev[m][1]) // 2}쌍(제외 {len(dev[m][3])})' for m in DEV_M))

    models, cvs = {}, {}
    print('\n학습 쌍 교차검증 AUC (C 선택)')
    for name, names in SETS.items():
        X = Xtr[:, cols(names)]
        scores = {c: cv_auc(X, ytr, gtr, c) for c in C_GRID}
        c = max(C_GRID, key=lambda k: (scores[k], -k))
        cvs[name] = {'C': c, 'cv_auc': round(scores[c], 4)}
        models[name] = pipe(c).fit(X, ytr)
        print(f'  {name:<6} C={c:<5} 교차검증 AUC {scores[c]:.3f}')
    chosen = max(('new2', 'comb8'), key=lambda n: cvs[n]['cv_auc'])
    print(f'→ 새 특징 모델: {chosen} (학습 쌍 교차검증으로 선택, ②를 보기 전)')
    n_pairs = {m: len(train[m][1]) // 2 for m in TRAIN_M}
    MODEL_OUT.write_text(json.dumps(export(models[chosen], SETS[chosen], cvs[chosen]['C'], cvs[chosen]['cv_auc'], n_pairs),
                                    ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'저장: {MODEL_OUT}')
    BASE_MODEL_OUT.write_text(json.dumps(export(models['base6'], SETS['base6'], cvs['base6']['C'], cvs['base6']['cv_auc'], n_pairs),
                                         ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'저장: {BASE_MODEL_OUT}')
    if train_only:
        return 0

    rng = np.random.default_rng(SEED)
    result = {'chosen_new_model': chosen, 'train_cv': cvs, 'dev': {},
              'excluded': {'train': {m: train[m][3] for m in TRAIN_M}, 'dev': {m: dev[m][3] for m in DEV_M}}}
    print(f'\n② 개발 검증 AUC [95% 신뢰구간] (쌍 단위 부트스트랩 {BOOT}회)')
    print(f'  {"조작 방식":<15} {"쌍":>4} {"기존 6개":>22} {"새 2개":>22} {"합친 8개":>22} {"차이(" + chosen + "−기존)":>24}')
    for m in DEV_M:
        X, y, _g, _d = dev[m]
        p = {n: models[n].predict_proba(X[:, cols(SETS[n])])[:, 1] for n in SETS}
        real_idx, fake_idx = np.where(y == 0)[0], np.where(y == 1)[0]  # 같은 위치가 같은 쌍
        n = len(real_idx)
        point = {k: auc(v[real_idx], v[fake_idx]) for k, v in p.items()}
        boots = {k: [] for k in SETS}; diffs = []
        for _ in range(BOOT):
            i = rng.integers(0, n, n)
            b = {k: auc(v[real_idx[i]], v[fake_idx[i]]) for k, v in p.items()}
            for k in SETS:
                boots[k].append(b[k])
            diffs.append(b[chosen] - b['base6'])
        ci = {k: [round(float(x), 4) for x in np.percentile(boots[k], [2.5, 97.5])] for k in SETS}
        dci = [round(float(x), 4) for x in np.percentile(diffs, [2.5, 97.5])]
        result['dev'][m] = {'pairs': n, 'auc': {k: round(v, 4) for k, v in point.items()}, 'ci95': ci,
                            'diff_chosen_minus_base': round(point[chosen] - point['base6'], 4), 'diff_ci95': dci}
        fmt = lambda k: f'{point[k]:.3f} [{ci[k][0]:.3f}, {ci[k][1]:.3f}]'
        print(f'  {m:<15} {n:>4} {fmt("base6"):>22} {fmt("new2"):>22} {fmt("comb8"):>22} '
              f'{point[chosen] - point["base6"]:+.3f} [{dci[0]:+.3f}, {dci[1]:+.3f}]')

    fs = result['dev']['FaceShifter']
    a = fs['ci95'][chosen][0] > 0.6
    b = fs['diff_ci95'][0] > 0
    result['decision'] = {'a_auc_lower_gt_0_6': a, 'b_diff_lower_gt_0': b, 'continue': bool(a and b),
                          'rule': '사전 등록 8절: ②의 FaceShifter에서 (a) 새 특징 모델 AUC 하한 > 0.6 그리고 (b) 기존 대비 차이 하한 > 0'}
    result['evaluated_at'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
    RESULT.write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'\n계속 여부 (FaceShifter): (a) AUC 하한 {fs["ci95"][chosen][0]:.3f} > 0.6 → {a}, '
          f'(b) 차이 하한 {fs["diff_ci95"][0]:+.3f} > 0 → {b} ⇒ {"계속" if a and b else "멈춤(분석 정리)"}')
    print(f'저장: {RESULT}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
