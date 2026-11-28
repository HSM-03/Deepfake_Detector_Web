"""
rPPG 개선 — ③ rPPG 최종 시험 (docs/rppg-region-preregistration.md 4·7·8절). 최종 버전 고정 뒤 **1번만** 실행한다. 컨테이너에서:

  python -m scripts.region_final_test --open

- 데이터: 봉인 기록(out/rppg_region/sealed/index_final.jsonl)의 FF++ c0 ③ 100쌍 × FaceShifter·Face2Face·NeuralTextures
  (쌍 목록은 out/rppg_region/batches/final_*.json = docs/rppg-region/final_test_pairs.json). 제외 규칙은 ①②와 같다.
- 모델(모두 ①만으로 학습, ③으로 아무것도 고르지 않는다)
  - 기존 6개 / 새 2개 / 합친 8개: 작업 3(scripts.region_task3)과 같은 코드·시드로 다시 학습(같은 모델이 나온다).
  - 최종 서비스 모델: 고정된 analysis/p_rppg_model.json(2026-11-28: 멈춤 → ①로 다시 학습한 특징 6개 모델이라 기존 6개 열과 같다).
- 보고: 조작 방식별 AUC와 쌍 단위 부트스트랩 2,000회(시드 0) 95% 신뢰구간, "작업 3에서 고른 새 특징 모델 − 기존 6개" 차이의 신뢰구간,
  SQI ≥ 하한인 쌍만 본 AUC(참고). ②에서 정한 결정을 ③으로 바꾸지 않는다 — ③은 결정이 일반화되는지 확인하는 기록이다.
- 결과: out/rppg_region/final_test_result.json. 다시 실행하면 같은 값이 나오지만, 결과를 본 뒤 설정을 바꿔 다시 돌리지 않는다.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from analysis import p_rppg as p_rppg_model
from analysis import settings
from rppg_region import compare, regions
from scripts.region_task3 import (BASE, BOOT, C_GRID, NEW, SEED, SETS, SPLIT, TRAIN_M, auc, build, cols, compare_features,
                                  cv_auc, load_rows, pipe)

OUT = Path('/app/out/rppg_region')
SEALED = OUT / 'sealed' / 'index_final.jsonl'
SEALED_CACHE = OUT / 'sealed' / 'compare_features.jsonl'
BATCHES = OUT / 'batches'
TASK3 = OUT / 'task3_result.json'
FINAL_RULE = OUT / 'final_rule.json'
RESULT = OUT / 'final_test_result.json'
FINAL_M = ('FaceShifter', 'Face2Face', 'NeuralTextures')


def sealed_rows() -> dict[tuple, dict]:
    rows = {}
    for line in SEALED.read_text(encoding='utf-8').splitlines():
        if line.strip():
            r = json.loads(line)
            if r.get('source') == 'ffpp':
                rows[(r.get('manipulation'), r['video_id'])] = r
    return rows


def sealed_compare(rows: dict) -> dict[tuple, dict]:
    """봉인 기록의 부위 간 비교 특징(작업 3 캐시와 섞이지 않게 따로 저장)"""
    cache = {}
    if SEALED_CACHE.exists():
        for line in SEALED_CACHE.read_text(encoding='utf-8').splitlines():
            r = json.loads(line)
            cache[(r['manipulation'], r['video_id'])] = r['values']
    for key, r in rows.items():
        if key in cache or 'npz' not in r:
            continue
        values = compare.compute(regions.load_npz(OUT / r['npz']))
        values = {k: (None if v is None or (isinstance(v, float) and np.isnan(v)) else float(v)) for k, v in values.items()}
        cache[key] = values
        with SEALED_CACHE.open('a', encoding='utf-8') as f:
            f.write(json.dumps({'manipulation': key[0], 'video_id': key[1], 'values': values}, ensure_ascii=False) + '\n')
    return cache


def final_pairs() -> list[str]:
    pairs = []
    for path in sorted(BATCHES.glob('final_*.json')):
        b = json.loads(path.read_text(encoding='utf-8'))
        assert b.get('role') == '③' and tuple(b['manipulations']) == FINAL_M, path.name
        pairs += b['pairs']
    assert len(pairs) == len(set(pairs)) == 100, f'③ 쌍 수가 100이 아님: {len(pairs)}'
    return pairs


def sqi_ok(rows: dict, pair: str, m: str) -> bool:
    real, fake = rows[(None, pair.split('_')[0])], rows[(m, pair)]
    return all(((r.get('sqi') or {}).get('value') or 0) >= settings.SQI_MIN for r in (real, fake))


def main() -> int:
    if '--open' not in sys.argv:
        print('③은 최종 버전 고정 뒤 1번만 연다. 실행하려면 --open을 붙인다.')
        return 1
    if not FINAL_RULE.exists() or not TASK3.exists():
        print('task3_result.json·final_rule.json이 없다 — 작업 3과 τ 결정(최종 버전 고정)을 먼저 끝낸다.')
        return 1
    task3 = json.loads(TASK3.read_text(encoding='utf-8'))
    chosen = task3['chosen_new_model']
    service = p_rppg_model.load_model()

    # ① 학습 — 작업 3과 같은 코드·시드
    split = json.loads(SPLIT.read_text(encoding='utf-8'))
    train_rows = load_rows()
    train = build(split['train_old25'] + split['train_new'], TRAIN_M, train_rows, compare_features(train_rows))
    Xtr = np.vstack([train[m][0] for m in TRAIN_M]); ytr = np.concatenate([train[m][1] for m in TRAIN_M])
    gtr = np.concatenate([train[m][2] for m in TRAIN_M])
    models = {}
    for name, names in SETS.items():
        X = Xtr[:, cols(names)]
        scores = {c: cv_auc(X, ytr, gtr, c) for c in C_GRID}
        c = max(C_GRID, key=lambda k: (scores[k], -k))
        assert c == task3['train_cv'][name]['C'], f'{name}: 작업 3과 다른 C({c}) — 학습 데이터가 바뀌었는지 확인'
        models[name] = pipe(c).fit(X, ytr)

    # ③ 봉인 기록
    rows = sealed_rows()
    pairs = final_pairs()
    test = build(pairs, FINAL_M, rows, sealed_compare(rows))
    print('③ 최종 시험: ' + ', '.join(f'{m} {len(test[m][1]) // 2}쌍(제외 {len(test[m][3])})' for m in FINAL_M))

    rng = np.random.default_rng(SEED)
    keys = list(SETS) + ['service']
    result = {'chosen_new_model': chosen, 'service_model_features': service['features'],
              'decision_from_dev': task3['decision'], 'final': {},
              'excluded': {m: test[m][3] for m in FINAL_M}}
    print(f'\n③ AUC [95% 신뢰구간] (쌍 단위 부트스트랩 {BOOT}회)')
    print(f'  {"조작 방식":<15} {"쌍":>4} {"기존 6개":>22} {"새 2개":>22} {"합친 8개":>22} {"최종 서비스":>22} {"차이(" + chosen + "−기존)":>24}')
    for m in FINAL_M:
        X, y, _g, _d = test[m]
        p = {n: models[n].predict_proba(X[:, cols(SETS[n])])[:, 1] for n in SETS}
        p['service'] = p_rppg_model.predict(service, X[:, cols(service['features'])])
        real_idx, fake_idx = np.where(y == 0)[0], np.where(y == 1)[0]  # 같은 위치가 같은 쌍
        n = len(real_idx)
        point = {k: auc(v[real_idx], v[fake_idx]) for k, v in p.items()}
        boots = {k: [] for k in keys}; diffs = []
        for _ in range(BOOT):
            i = rng.integers(0, n, n)
            b = {k: auc(v[real_idx[i]], v[fake_idx[i]]) for k, v in p.items()}
            for k in keys:
                boots[k].append(b[k])
            diffs.append(b[chosen] - b['base6'])
        ci = {k: [round(float(x), 4) for x in np.percentile(boots[k], [2.5, 97.5])] for k in keys}
        dci = [round(float(x), 4) for x in np.percentile(diffs, [2.5, 97.5])]
        kept = [pp for pp in pairs if pp not in {d[0] for d in test[m][3]}]
        ok = np.array([sqi_ok(rows, pp, m) for pp in kept])
        sqi_auc = {k: (round(auc(v[real_idx][ok], v[fake_idx][ok]), 4) if ok.sum() >= 10 else None) for k, v in p.items()}
        result['final'][m] = {'pairs': n, 'auc': {k: round(v, 4) for k, v in point.items()}, 'ci95': ci,
                              'diff_chosen_minus_base': round(point[chosen] - point['base6'], 4), 'diff_ci95': dci,
                              'sqi_ok_pairs': int(ok.sum()), 'auc_sqi_ok': sqi_auc}
        fmt = lambda k: f'{point[k]:.3f} [{ci[k][0]:.3f}, {ci[k][1]:.3f}]'
        print(f'  {m:<15} {n:>4} {fmt("base6"):>22} {fmt("new2"):>22} {fmt("comb8"):>22} {fmt("service"):>22} '
              f'{point[chosen] - point["base6"]:+.3f} [{dci[0]:+.3f}, {dci[1]:+.3f}]')
        print(f'  {"":<15} SQI ≥ {settings.SQI_MIN} 쌍 {int(ok.sum())}개 AUC(참고): '
              + ', '.join(f'{k} {v:.3f}' for k, v in sqi_auc.items() if v is not None))
    result['opened_at'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
    RESULT.write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'\n저장: {RESULT}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
