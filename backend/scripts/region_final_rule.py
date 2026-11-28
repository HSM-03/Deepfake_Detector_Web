"""
rPPG 개선 — τ 결정과 판정 기준선 재계산 (docs/rppg-region-preregistration.md 3·5절, 변경 기록 2026-11-27 "τ 정하는 방법"). 컨테이너에서 실행한다.

  python -m scripts.region_final_rule      (먼저 scripts.region_task3 전체 실행 → task3_result.json)

1. 쓰는 P_rppg: 작업 3 결과가 계속이면 새 특징 모델(out/rppg_region/p_rppg_region_model.json, ①만으로 학습),
   멈춤이면 ①로 다시 학습한 기존 특징 6개 모델(out/rppg_region/p_rppg_base6_model.json).
   (처음 등록은 '지금 서비스 모델'이었으나 ②에서 서비스 모델의 방향이 반대로 나와 바꿨다 — 사전 등록 변경 기록 2026-11-28)
2. τ = ② 진짜 영상(5단계 시험 쌍의 진짜, 제외 규칙 적용) 중 SQI ≥ 하한인 영상의 P_rppg 90번째 백분위수(30편 미만이면 ② 진짜 전체).
3. Celeb-DF 검증 197편(5-5, 평가 세트 밖)에서 작업 1 표를 τ를 넣어 다시 계산한다.
   비대칭 규칙: 메인 진짜 + SQI ≥ 하한 + P_rppg ≥ τ → 보류 / 메인 가짜 + SQI ≥ 하한 + |P_model − P_rppg| ≥ 상충 임계 → 보류.
   선택은 사전 등록 2절(진짜 오판율 ≤ 10%·보류 ≤ 20% 안에서 가짜 놓침률 최소, 없으면 대체 규칙). 주 결과는 t = 0.7, 다른 판정선은 참고.
- ③·④는 읽지 않는다. 결과: out/rppg_region/final_rule.json
"""
import json
from pathlib import Path

import numpy as np

from analysis import p_rppg as p_rppg_model
from analysis import settings
from rppg_region import compare, regions
from scripts.rederive_baseline import (B_THRESHOLDS, HOLD_CAP, REAL_MISJUDGE_CAP, main_verdict, metrics, name_of)
from scripts.region_task3 import excluded

OUT = Path('/app/out/rppg_region')
INDEX = OUT / 'index.jsonl'
TASK3 = OUT / 'task3_result.json'
NEW_MODEL = OUT / 'p_rppg_region_model.json'
BASE_MODEL = OUT / 'p_rppg_base6_model.json'
SPLIT = Path('/app/out/stage5/ffpp_split.json')
VAL = Path('/app/out/stage5/celebdf_val.jsonl')
RESULT = OUT / 'final_rule.json'
TAU_PERCENTILE, TAU_MIN_N = 90, 30
MAIN_T = 0.7  # 작업 1에서 채택한 판정선


def index_rows(source: str) -> dict:
    rows = {}
    for line in INDEX.read_text(encoding='utf-8').splitlines():
        if line.strip():
            r = json.loads(line)
            if r.get('source') == source:
                rows[(r.get('manipulation'), r['video_id'])] = r
    return rows


def features_of(row: dict, names: list[str]) -> dict:
    """특징 6개는 index에 저장된 값, 부위 간 비교 특징은 npz에서 계산"""
    values = dict(row['features'])
    if any(n in compare.FEATURE_KEYS for n in names):
        values.update(compare.compute(regions.load_npz(OUT / row['npz'])))
    return {n: (np.nan if values.get(n) is None else float(values[n])) for n in names}


def final_verdict(main: str, pm: float, pr: float, q: float, tau: float) -> str:
    if q >= settings.SQI_MIN:
        if main == 'real' and pr >= tau:
            return 'hold'
        if main == 'fake' and abs(pm - pr) >= settings.CONFLICT_GAP:
            return 'hold'
    return main


def main() -> int:
    task3 = json.loads(TASK3.read_text(encoding='utf-8'))
    cont = bool(task3['decision']['continue'])
    model = json.loads((NEW_MODEL if cont else BASE_MODEL).read_text(encoding='utf-8'))
    names = model['features']
    print(f'작업 3 결과: {"계속" if cont else "멈춤"} → P_rppg 모델: {"새 특징 모델 " + str(len(names)) + "개" if cont else "①로 다시 학습한 기존 특징 6개 모델"}')

    # 2. τ — ② 진짜 영상
    ffpp = index_rows('ffpp')
    split = json.loads(SPLIT.read_text(encoding='utf-8'))
    reals = sorted({p.split('_')[0] for p in split['test']})
    dev_rows = [ffpp[(None, v)] for v in reals if excluded(ffpp.get((None, v))) is None]
    pr_dev = p_rppg_model.predict(model, np.array([[features_of(r, names)[n] for n in names] for r in dev_rows]))
    q_dev = np.array([r['sqi']['value'] for r in dev_rows])
    use = q_dev >= settings.SQI_MIN
    basis = 'SQI ≥ 하한' if use.sum() >= TAU_MIN_N else f'② 진짜 전체(SQI ≥ 하한 {int(use.sum())}편 < {TAU_MIN_N})'
    pool = pr_dev[use] if use.sum() >= TAU_MIN_N else pr_dev
    tau = float(np.percentile(pool, TAU_PERCENTILE))
    print(f'② 진짜 {len(dev_rows)}편(제외 {len(reals) - len(dev_rows)}), SQI ≥ {settings.SQI_MIN} {int(use.sum())}편 → 기준: {basis}')
    print(f'τ = P_rppg {TAU_PERCENTILE}번째 백분위수 = {tau:.4f}\n')

    # 3. Celeb-DF 검증 197편
    val = [json.loads(line) for line in VAL.read_text(encoding='utf-8').splitlines() if line.strip()]
    failed = [r for r in val if 'failed' in r]
    val = [r for r in val if 'failed' not in r]
    cel = index_rows('celebdf')
    if cont:
        missing = [r['video'] for r in val if (None, r['video']) not in cel or 'npz' not in cel[(None, r['video'])]]
        if missing:
            raise SystemExit(f'Celeb-DF 검증 세트 부위별 신호 없음 {len(missing)}편: {missing[:3]} — extract_region_signals celebdf 먼저')
        X = np.array([[features_of(cel[(None, r['video'])], names)[n] for n in names] for r in val])
    else:
        X = np.array([[np.nan if r['features'].get(n) is None else r['features'][n] for n in names] for r in val])
    p_rppg = p_rppg_model.predict(model, X)
    labels = np.array([r['label'] for r in val])
    p_model = np.array([r['p_model'] for r in val])
    sqi = np.array([r['sqi']['value'] for r in val])
    print(f'Celeb-DF 검증: {len(val)}편(진짜 {(labels == "real").sum()}, 가짜 {(labels == "fake").sum()}, 얼굴 미검출 제외 {len(failed)}), '
          f'SQI ≥ {settings.SQI_MIN} {int((sqi >= settings.SQI_MIN).sum())}편')

    candidates = [('A', b) for b in ('real', 'fake', 'hold')] + [('B', t) for t in B_THRESHOLDS]
    table = []
    for c in candidates:
        mains = [main_verdict(pm, c) for pm in p_model]
        e = {'candidate': name_of(c)}
        e['main_only'] = metrics(np.array(mains), labels)
        e['with_rppg'] = metrics(np.array([final_verdict(m, pm, pr, q, tau) for m, pm, pr, q in zip(mains, p_model, p_rppg, sqi)]), labels)
        # 메인 진짜 → 보류로 올라간 것 중 가짜(새로 걸러낸 가짜)와 진짜(새로 생긴 진짜 오판)
        up = np.array([m == 'real' and q >= settings.SQI_MIN and pr >= tau for m, pr, q in zip(mains, p_rppg, sqi)])
        e['raised_to_hold'] = {'fake': int((up & (labels == 'fake')).sum()), 'real': int((up & (labels == 'real')).sum())}
        table.append(e)

    def fmt(m, k):
        x = m[k]
        return f'{x["k"]:>3}/{x["n"]:<3} {x["rate"]:6.1%} [{x["ci95"][0]:.1%}, {x["ci95"][1]:.1%}]'

    print(f'\n{"후보":<12} {"방식":<8} {"진짜 오판율":<26} {"가짜 놓침률":<26} {"보류 비율":<26} 진짜→보류(가짜/진짜)')
    for e in table:
        for key, label in (('main_only', '메인단독'), ('with_rppg', 'rPPG규칙')):
            m = e[key]
            extra = f'{e["raised_to_hold"]["fake"]}/{e["raised_to_hold"]["real"]}' if key == 'with_rppg' else ''
            print(f'{e["candidate"]:<12} {label:<8} {fmt(m, "real_misjudge"):<26} {fmt(m, "fake_miss"):<26} {fmt(m, "hold"):<26} {extra}')

    def r(e, k):
        return e['with_rppg'][k]['rate']

    allowed = [e for e in table if r(e, 'real_misjudge') <= REAL_MISJUDGE_CAP and r(e, 'hold') <= HOLD_CAP]
    if allowed:
        chosen, caps_met = min(allowed, key=lambda e: (r(e, 'fake_miss'), r(e, 'real_misjudge'), r(e, 'hold'))), True
    else:
        chosen, caps_met = min(table, key=lambda e: (r(e, 'real_misjudge'), r(e, 'fake_miss'), r(e, 'hold'))), False
    main_e = next(e for e in table if e['candidate'] == name_of(('B', MAIN_T)))
    print(f'\n상한 만족 후보: {[e["candidate"] for e in allowed] or "없음"} → 선택: {chosen["candidate"]}'
          + ('' if caps_met else ' (상한 미충족 — 대체 규칙)'))
    print(f't = {MAIN_T}(작업 1 채택) τ 적용: 진짜 오판율 {r(main_e, "real_misjudge"):.1%}, 가짜 놓침률 {r(main_e, "fake_miss"):.1%}, 보류 {r(main_e, "hold"):.1%}')

    RESULT.write_text(json.dumps({
        'rule': '사전 등록 3·5절 + 변경 기록 2026-11-27(τ 정하는 방법)',
        'task3_continue': cont, 'model_features': names,
        'tau': {'value': round(tau, 4), 'percentile': TAU_PERCENTILE, 'basis': basis,
                'dev_real_n': len(dev_rows), 'dev_real_sqi_ok': int(use.sum())},
        'val': {'n_analyzed': len(val), 'n_failed': len(failed), 'n_sqi_above_min': int((sqi >= settings.SQI_MIN).sum())},
        'settings': {'sqi_min': settings.SQI_MIN, 'conflict_gap': settings.CONFLICT_GAP, 'main_t': MAIN_T,
                     'real_misjudge_cap': REAL_MISJUDGE_CAP, 'hold_cap': HOLD_CAP},
        'candidates': table, 'allowed': [e['candidate'] for e in allowed], 'chosen': chosen['candidate'], 'caps_met': caps_met,
    }, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'저장: {RESULT}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
